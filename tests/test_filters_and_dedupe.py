"""Step 4 tests: language/location/domain gates, deduplication, expiry, and search discovery."""

from __future__ import annotations

import json
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from tempfile import TemporaryDirectory

from jobs.collectors.search_discovery import collect_search_discovery
from jobs.common import CollectionError, RateLimiter, RobotsCache, iso_datetime, stable_id
from jobs.dedupe import compute_dedupe_fingerprint, merge_and_expire
from jobs.filters.domain import evaluate_domain
from jobs.filters.language import evaluate_language
from jobs.filters.location import evaluate_location

NOW = datetime(2026, 12, 21, 12, 0, tzinfo=timezone.utc)


def _cand(url: str, employer: str, title: str, channel: str, *, days_ago: int = 0, district: str | None = "1010", http_status: int = 200) -> dict:
    ts = iso_datetime(NOW - timedelta(days=days_ago))
    return {
        "schema_version": 1,
        "item_id": stable_id(url),
        "dedupe_fingerprint": compute_dedupe_fingerprint(employer, title, district),
        "source_id": f"src_{channel}",
        "source_channel": channel,
        "source_record_id": url,
        "title": title,
        "employer": employer,
        "location_city": "Vienna",
        "vienna_district": district,
        "work_mode": "on_site",
        "employment_type": "unknown",
        "language_detected": "en",
        "language_confidence": 0.9,
        "german_requirement": "none",
        "role_category": "personal_training",
        "tags": ["english_primary"],
        "compensation_raw": None,
        "posted_date": (NOW - timedelta(days=days_ago)).date().isoformat(),
        "posted_date_precision": "day",
        "posted_date_raw": "recent",
        "first_seen_at": ts,
        "last_seen_at": ts,
        "expires_at": None,
        "source_url": url,
        "alternate_urls": [],
        "content_access_basis": "public_api_metadata",
        "snippet": "English trainer role in Vienna.",
        "summary": None,
        "verification_signals": {
            "english_gate": "pass",
            "vienna_gate": "pass",
            "domain_gate": "pass",
            "german_clause_check": "pass",
            "http_status": http_status,
        },
        "review_state": "candidate",
        "run_id": "test",
        "last_updated": ts,
    }


class TestFiltersAndDedupe(unittest.TestCase):
    def test_language_gate_catches_english_title_with_german_body(self) -> None:
        # Strict English-only mode rejects German body; two-tier mode accepts with language_detected='de' if no mandatory German clause.
        strict = evaluate_language(
            "WE ARE HIRING: PILATES MAT AND FITNESS TRAINER",
            "Du bist Pilates Matte oder Fitness Trainer/in, suchst nach einer neuen Herausforderung in einem hilfsbereiten Team? Voraussetzungen: 1 Jahr Studioerfahrung, verlässlich, pünktlich.",
            allow_german_without_requirement=False,
        )
        self.assertFalse(strict.eligible)
        self.assertEqual(strict.german_requirement, "required")

        two_tier = evaluate_language(
            "WE ARE HIRING: PILATES MAT AND FITNESS TRAINER",
            "Du bist Pilates Matte oder Fitness Trainer/in, suchst nach einer neuen Herausforderung in einem hilfsbereiten Team? Voraussetzungen: 1 Jahr Studioerfahrung, verlässlich, pünktlich.",
            allow_german_without_requirement=True,
        )
        self.assertTrue(two_tier.eligible)
        self.assertEqual(two_tier.language_detected, "de")
        self.assertEqual(two_tier.german_requirement, "unknown")

        # Mandatory German in a German ad is STILL hard-rejected even in two-tier mode!
        mandatory_de = evaluate_language(
            "Personal Trainer",
            "Virgin Active kommt nach Wien! Anforderungen: Sehr gute Deutschkenntnisse, gute Englischkenntnisse.",
            allow_german_without_requirement=True,
        )
        self.assertFalse(mandatory_de.eligible)
        self.assertEqual(mandatory_de.german_requirement, "required")

    def test_language_gate_blocks_hidden_mandatory_german(self) -> None:
        for body in (
            "Join our international team in Vienna. Fluent German is required for member onboarding.",
            "We need a personal trainer in 1010 Vienna. Sehr gute Deutschkenntnisse erforderlich.",
            "Fitness coach role with great benefits. Deutsch C1 mandatory.",
            "German language required for client consultations in Vienna.",
            "Good German skills and English required for Vienna gym.",
            "Fluency in German is mandatory for club floor staff.",
        ):
            res = evaluate_language("Personal Trainer — Vienna", body)
            self.assertFalse(res.eligible, body)

    def test_language_gate_accepts_short_personal_trainer_title(self) -> None:
        res = evaluate_language("Personal Trainer", "")
        self.assertTrue(res.eligible)
        self.assertEqual(res.german_requirement, "unknown")
        self.assertEqual(res.german_clause_check, "unclear")
        # German gendered short title must still be rejected.
        self.assertFalse(evaluate_language("Personal Trainer/in gesucht", "").eligible)

    def test_language_gate_accepts_english_only_and_german_optional(self) -> None:
        r1 = evaluate_language("Reformer Pilates Instructor", "All classes are taught in English in our 1060 Vienna studio. No German required.")
        self.assertTrue(r1.eligible)
        self.assertEqual(r1.german_requirement, "none")

        r1b = evaluate_language("Personal Trainer", "German is not required for this Vienna club role.")
        self.assertTrue(r1b.eligible)
        self.assertEqual(r1b.german_requirement, "none")

        r1c = evaluate_language("Personal Trainer", "No German required for classes, however fluent German is required for front desk.")
        self.assertFalse(r1c.eligible)
        self.assertEqual(r1c.german_requirement, "required")

        r2 = evaluate_language("CrossFit Coach", "Join our coaching team in Vienna. Basic German is a plus but English is our working language.")
        self.assertTrue(r2.eligible)
        self.assertEqual(r2.german_requirement, "optional")

    def test_location_gate_disambiguates_vienna(self) -> None:
        self.assertFalse(evaluate_location("Personal Trainer — Vienna, VA", "Fairfax County gym").eligible)
        self.assertFalse(evaluate_location("Fitness Coach", "", location_hint="Graz, Austria").eligible)
        graz_wien = evaluate_location("Personal Trainer", "Locations: Graz & 1010 Vienna")
        self.assertTrue(graz_wien.eligible)
        self.assertEqual(graz_wien.vienna_district, "1010")
        named = evaluate_location("Yoga Teacher", "Boutique studio in Neubau, Wien")
        self.assertTrue(named.eligible)
        self.assertEqual(named.vienna_district, "1070")

        # Salaries/metrics between 1010 and 1230 must not masquerade as Vienna districts.
        self.assertFalse(
            evaluate_location("Personal Trainer in Berlin", "Pay is EUR 1200 monthly for part-time fitness coach.").eligible
        )
        self.assertFalse(
            evaluate_location("HIIT Coach Salzburg", "Burn 1100 kcal per class in Salzburg.").eligible
        )
        vienna_salary = evaluate_location("Personal Trainer in Vienna", "Salary EUR 1200 per month at our central gym.")
        self.assertTrue(vienna_salary.eligible)
        self.assertIsNone(vienna_salary.vienna_district)

    def test_domain_gate_blocks_false_positives_and_classifies_all_6_roles(self) -> None:
        for bad in (
            "Business English Trainer",
            "IT / SAP Trainer Vienna",
            "AI Trainer (RLHF) English",
            "Dog Trainer Vienna",
            "Agile Coach & Scrum Master",
            "Sales Trainer Austria",
        ):
            self.assertFalse(evaluate_domain(bad, "English-speaking role in Vienna").eligible, bad)

        self.assertEqual(evaluate_domain("Personal Trainer", "Rent-a-spot EUR 70/hour").role_category, "personal_training")
        self.assertEqual(evaluate_domain("Personal Trainer", "Rent-a-spot available").employment_type, "rent_a_spot")
        self.assertEqual(evaluate_domain("Group Fitness / HIIT Instructor").role_category, "group_studio")
        self.assertEqual(evaluate_domain("Reformer Pilates Teacher", "Subbing cover needed").role_category, "pilates_yoga")
        self.assertEqual(evaluate_domain("Reformer Pilates Teacher", "Subbing cover needed").employment_type, "subbing")
        self.assertEqual(evaluate_domain("CrossFit L1 / Hyrox Coach").role_category, "crossfit_functional")
        self.assertEqual(evaluate_domain("Studio Host — Boutique Pilates Club").role_category, "club_wellness")
        self.assertEqual(evaluate_domain("Swimming Coach / Youth Athletics").role_category, "sports_coaching")

    def test_dedupe_priority_expiry_and_takedown(self) -> None:
        c_search = _cand("https://search.example/pt", "Holmes Place", "Personal Trainer (m/w/d)", "search_engine")
        c_board = _cand("https://board.example/pt", "Holmes Place", "Personal Trainer Vienna", "job_board")
        c_club = _cand("https://club.example/pt", "Holmes Place", "Personal Trainer", "club_direct")
        c_stale = _cand("https://old.example/yoga", "Old Studio", "Yoga Teacher", "club_direct", days_ago=35)
        c_404 = _cand("https://gone.example/hiit", "Gone Studio", "HIIT Coach", "club_direct", http_status=404)
        c_takedown = _cand("https://drop.example/pt", "Drop Studio", "Personal Trainer", "club_direct")

        merged = merge_and_expire(
            [c_search, c_stale, c_404, c_takedown],
            [c_board, c_club],
            now=NOW,
            takedown_ids={c_takedown["item_id"]},
        )
        by_url = {m["source_url"]: m for m in merged}
        self.assertIn("https://club.example/pt", by_url)
        self.assertEqual(len(by_url["https://club.example/pt"]["alternate_urls"]), 2)
        self.assertEqual(by_url["https://old.example/yoga"]["review_state"], "expired")
        self.assertEqual(by_url["https://gone.example/hiit"]["review_state"], "expired")
        self.assertNotIn("https://drop.example/pt", by_url)

    def test_dedupe_updates_same_channel_and_reactivates_reposted_expired(self) -> None:
        expired_old = _cand("https://club.example/pt", "Club A", "Personal Trainer", "club_direct", days_ago=40)
        expired_old["review_state"] = "expired"
        expired_old["snippet"] = "Old snippet"
        reposted = _cand("https://club.example/pt", "Club A", "Personal Trainer", "club_direct", days_ago=0)
        reposted["snippet"] = "Updated fresh snippet"
        reposted["compensation_raw"] = "EUR 65/hr"

        merged = merge_and_expire([expired_old], [reposted], now=NOW)
        self.assertEqual(len(merged), 1)
        self.assertEqual(merged[0]["review_state"], "candidate")
        self.assertEqual(merged[0]["snippet"], "Updated fresh snippet")
        self.assertEqual(merged[0]["compensation_raw"], "EUR 65/hr")

        # Rejected items must stay rejected even when re-seen.
        rejected_old = dict(expired_old, review_state="rejected")
        merged_rej = merge_and_expire([rejected_old], [reposted], now=NOW)
        self.assertEqual(merged_rej[0]["review_state"], "rejected")

    def test_rate_limiter_enforces_rpm_interval(self) -> None:
        now = [100.0]
        sleeps = []

        def fake_clock() -> float:
            return now[0]

        def fake_sleep(sec: float) -> None:
            sleeps.append(sec)
            now[0] += sec

        limiter = RateLimiter(clock=fake_clock, sleep_fn=fake_sleep)
        limiter.wait("src_a", 30)  # 2.0s interval
        limiter.wait("src_a", 30)
        self.assertEqual(len(sleeps), 1)
        self.assertAlmostEqual(sleeps[0], 2.0, places=3)

    def test_search_discovery_budget_blocklist_and_404_skip(self) -> None:
        with TemporaryDirectory() as tmp:
            reg = Path(tmp) / "search.json"
            reg.write_text(
                json.dumps(
                    {
                        "registry_version": 1,
                        "max_queries_per_run": 1,
                        "query_packs": ["q1", "q2", "q3"],
                        "blocklist_domains": ["spam.example"],
                        "sources": [
                            {
                                "source_id": "brave_search_vienna",
                                "name": "Brave",
                                "publisher": "Brave",
                                "channel": "search_engine",
                                "adapter_type": "brave_search",
                                "endpoint_url": "https://api.search.brave.com/res/v1/web/search",
                                "allowed_domains": [],
                                "rate_limit_rpm": 10,
                                "robots_checked_date": "2026-12-21",
                                "terms_url": "https://brave.com/search/api/",
                                "terms_notes": "Official API.",
                                "requires_secret": True,
                                "secret_env_vars": ["BRAVE_SEARCH_API_KEY"],
                                "enabled": True,
                                "last_checked_date": "2026-12-21",
                                "max_queries_per_run": 3,
                            }
                        ],
                    }
                ),
                encoding="utf-8",
            )
            calls = []

            def fake_fetch(url: str, **kw) -> bytes:
                if "api.search.brave.com" in url:
                    calls.append(url)
                    return json.dumps(
                        {
                            "web": {
                                "results": [
                                    {"url": "https://spam.example/x", "title": "Spam", "description": ""},
                                    {"url": "https://dead.example/job", "title": "Dead", "description": ""},
                                    {"url": "https://broken.example/job", "title": "Broken", "description": ""},
                                    {"url": "https://live.example/job", "title": "PT Vienna", "description": "English PT"},
                                    {"url": "https://extra.example/job", "title": "Extra PT", "description": "English PT"},
                                ]
                            }
                        }
                    ).encode()
                if url.endswith("/robots.txt"):
                    return b"User-agent: *\nAllow: /\n"
                if "dead.example" in url:
                    raise CollectionError("HTTP 404", status_code=404)
                if "broken.example" in url:
                    raise CollectionError("HTTP 500", status_code=500)
                return b"<html><title>Personal Trainer Vienna</title><meta name='description' content='English PT in 1010 Vienna'></html>"

            rows, res = collect_search_discovery(
                reg,
                now=NOW,
                env={"BRAVE_SEARCH_API_KEY": "bk"},
                fetcher=fake_fetch,
                robots=RobotsCache(fake_fetch),
                max_verifications_per_source=3,
            )
            self.assertEqual(len(calls), 1)
            self.assertEqual(len(rows), 1)
            self.assertEqual(rows[0]["source_url"], "https://live.example/job")
            self.assertEqual(res[0]["status"], "success")
