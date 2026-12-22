"""Step 3 tests: club ATS/JSON-LD/HTML/WP adapters, adverts hiring-intent, PII stripping, submissions."""

from __future__ import annotations

import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from jobs.collectors.adverts import is_hiring_intent
from jobs.collectors.clubs import (
    collect_clubs,
    parse_career_page,
    parse_greenhouse_json,
    parse_html_career_links,
    parse_jsonld_page,
    parse_lever_json,
    parse_personio_xml,
    parse_recruitee_json,
    parse_wordpress_json,
    parse_workable_json,
)
from jobs.common import (
    CollectionError,
    RobotsCache,
    _decompress_payload,
    contains_pii,
    extract_html_meta,
    stable_id,
    strip_pii,
)
from jobs.validate_submissions import validate_submission_file


class TestClubsAndAdverts(unittest.TestCase):
    def test_personio_greenhouse_lever_workable_recruitee(self) -> None:
        base_src = {
            "source_id": "club_x",
            "publisher": "Club X",
            "endpoint_url": "https://clubx.jobs.personio.de/xml",
            "allowed_domains": ["clubx.jobs.personio.de"],
            "default_city": "Vienna",
            "default_district": "1010",
        }
        p_xml = b"""<workzag-jobs><position>
          <id>42</id><name>Personal Trainer</name><office>Vienna</office>
          <schedule>part-time</schedule><language>en</language>
          <createdAt>2026-12-19T10:00:00+01:00</createdAt>
          <jobDescriptions><jobDescription><name>Role</name><value>Coach English clients in Vienna.</value></jobDescription></jobDescriptions>
        </position></workzag-jobs>"""
        self.assertEqual(len(parse_personio_xml(base_src, p_xml)), 1)

        gh = json.dumps({"jobs": [{"id": 1, "title": "Fitness Coach", "absolute_url": "https://boards.greenhouse.io/x/1", "location": {"name": "Vienna"}, "content": "English role."}]}).encode()
        self.assertEqual(len(parse_greenhouse_json(base_src, gh)), 1)

        lv = json.dumps([{"id": "a", "text": "Yoga Teacher", "hostedUrl": "https://jobs.lever.co/x/a", "categories": {"location": "Vienna"}, "descriptionPlain": "Teach English yoga."}]).encode()
        self.assertEqual(len(parse_lever_json(base_src, lv)), 1)

        wk = json.dumps({"jobs": [{"shortcode": "w1", "title": "Pilates Instructor", "url": "https://apply.workable.com/x/j/w1", "location": {"city": "Vienna"}, "description": "Reformer classes."}]}).encode()
        self.assertEqual(len(parse_workable_json(base_src, wk)), 1)

        rc = json.dumps({"offers": [{"id": 7, "title": "CrossFit Coach", "careers_url": "https://x.recruitee.com/o/7", "city": "Vienna", "country": "Austria", "description": "English box."}]}).encode()
        self.assertEqual(len(parse_recruitee_json(base_src, rc)), 1)

    def test_jsonld_single_and_graph_and_wordpress(self) -> None:
        html_doc = b"""<html><head><script type="application/ld+json">
        {"@context":"https://schema.org","@graph":[
          {"@type":"Organization","name":"Studio A"},
          {"@type":"JobPosting","title":"Reformer Pilates Instructor","url":"https://example.com/jobs/1",
           "hiringOrganization":{"@type":"Organization","name":"Studio A"},
           "jobLocation":{"@type":"Place","address":{"postalCode":"1060","addressLocality":"Vienna","addressCountry":"AT"}},
           "baseSalary":{"currency":"EUR","value":{"minValue":50,"maxValue":65,"unitText":"HOUR"}},
           "description":"Teach English classes in 1060 Vienna.","datePosted":"2026-12-20"}
        ]}</script></head></html>"""
        src = {"source_id": "studio_a", "publisher": "Studio A", "endpoint_url": "https://example.com/careers", "allowed_domains": ["example.com"]}
        rows = parse_jsonld_page(src, html_doc)
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["compensation_raw"], "EUR 50-65/hour")

        wp = json.dumps(
            [
                {"id": 1, "title": {"rendered": "WE HIRE: STUDIO HOST"}, "link": "https://example.com/we-hire", "content": {"rendered": "Join our team in Vienna!"}, "date": "2026-12-01"},
                {"id": 2, "title": {"rendered": "Summer Promo 9 EUR"}, "link": "https://example.com/promo", "content": {"rendered": "Come train with us!"}, "date": "2026-12-02"},
            ]
        ).encode()
        wp_rows = parse_wordpress_json(src, wp)
        self.assertEqual(len(wp_rows), 1)
        self.assertEqual(wp_rows[0]["title"], "WE HIRE: STUDIO HOST")

    def test_robots_disallow_isolated_failure(self) -> None:
        with TemporaryDirectory() as tmp:
            reg = Path(tmp) / "clubs.json"
            reg.write_text(
                json.dumps(
                    {
                        "registry_version": 1,
                        "sources": [
                            {
                                "source_id": "blocked_club",
                                "name": "Blocked Club",
                                "publisher": "Blocked",
                                "channel": "club_direct",
                                "adapter_type": "html_links",
                                "endpoint_url": "https://blocked.example/careers",
                                "allowed_domains": ["blocked.example"],
                                "rate_limit_rpm": 5,
                                "robots_checked_date": "2026-12-21",
                                "terms_url": "https://blocked.example/",
                                "terms_notes": "Disallowed in test.",
                                "requires_secret": False,
                                "enabled": True,
                                "last_checked_date": "2026-12-21",
                            },
                            {
                                "source_id": "open_club",
                                "name": "Open Club",
                                "publisher": "Open",
                                "channel": "club_direct",
                                "adapter_type": "html_links",
                                "endpoint_url": "https://open.example/careers",
                                "allowed_domains": ["open.example"],
                                "rate_limit_rpm": 5,
                                "robots_checked_date": "2026-12-21",
                                "terms_url": "https://open.example/",
                                "terms_notes": "Allowed in test.",
                                "requires_secret": False,
                                "enabled": True,
                                "last_checked_date": "2026-12-21",
                            },
                        ],
                    }
                ),
                encoding="utf-8",
            )

            def fake_fetch(url: str, **kw) -> bytes:
                if url == "https://blocked.example/robots.txt":
                    return b"User-agent: *\nDisallow: /careers\n"
                if url == "https://open.example/robots.txt":
                    return b"User-agent: *\nAllow: /\n"
                return b'<a href="https://open.example/jobs/trainer-1">English Fitness Trainer Vienna</a>'

            rows, results = collect_clubs(reg, fetcher=fake_fetch, robots=RobotsCache(fake_fetch))
            self.assertEqual(len(rows), 1)
            statuses = {r["source_id"]: r["status"] for r in results}
            self.assertEqual(statuses["blocked_club"], "failed")
            self.assertEqual(statuses["open_club"], "success")

    def test_hiring_intent_and_pii_stripping(self) -> None:
        self.assertTrue(is_hiring_intent("Hiring: Reformer Pilates Coach", "Cover needed on Tuesdays.")[0])
        self.assertTrue(is_hiring_intent("Rent-a-spot available for PT", "Premium studio in 1010 Vienna.")[0])
        self.assertFalse(is_hiring_intent("Certified personal trainer", "Book a session! My rates start at 80 EUR.")[0])
        self.assertFalse(is_hiring_intent("Coach seeking a job in Vienna", "Available for hire immediately.")[0])

        cleaned = strip_pii("Apply to coach@studio.at or call +43 664 1234567 or 0660-9876543, 01 512 34 56, wa.me/43664123, Stiege 2 Top 4")
        self.assertNotIn("coach@studio.at", cleaned)
        self.assertNotIn("664 1234567", cleaned)
        self.assertNotIn("0660-9876543", cleaned)
        self.assertNotIn("512 34 56", cleaned)
        self.assertNotIn("wa.me", cleaned)
        self.assertNotIn("Stiege 2", cleaned)
        self.assertTrue(contains_pii("Studio at Stiege 2 Top 4"))

        # Dates starting with 01 must NOT be falsely flagged or redacted as Vienna phone numbers.
        for date_text in ("Start date: 01.02.2026", "Start date: 01/03/2026", "Start date: 01-05-2026"):
            self.assertFalse(contains_pii(date_text), date_text)
            self.assertEqual(strip_pii(date_text), date_text)

    def test_robots_404_allows_and_403_or_500_fails_closed(self) -> None:
        def fetch_404(url: str, **kw) -> bytes:
            raise CollectionError("HTTP 404", status_code=404)

        def fetch_403(url: str, **kw) -> bytes:
            raise CollectionError("HTTP 403", status_code=403)

        def fetch_500(url: str, **kw) -> bytes:
            raise CollectionError("HTTP 500", status_code=500)

        self.assertTrue(RobotsCache(fetch_404).allowed("https://a.example/careers"))
        self.assertFalse(RobotsCache(fetch_403).allowed("https://b.example/careers"))
        self.assertFalse(RobotsCache(fetch_500).allowed("https://c.example/careers"))

    def test_html_links_skips_generic_nav_and_fetches_detail_page(self) -> None:
        src = {
            "source_id": "studio_b",
            "publisher": "Studio B",
            "endpoint_url": "https://studiob.example/careers",
            "allowed_domains": ["studiob.example"],
            "default_city": "Vienna",
        }
        index_html = (
            b'<a href="https://studiob.example/karriere">Karriere</a>'
            b'<a href="https://studiob.example/jobs/pt-1">Personal Trainer</a>'
        )

        def fake_fetch(url: str, **kw) -> bytes:
            if url.endswith("/robots.txt"):
                return b"User-agent: *\nAllow: /\n"
            return (
                b'<html><head><script type="application/ld+json">'
                b'{"@type":"JobPosting","title":"Personal Trainer","description":"English PT role in 1010 Vienna. No German required.","validThrough":"open-ended"}'
                b"</script></head></html>"
            )

        rows = parse_html_career_links(src, index_html, fetcher=fake_fetch, robots=RobotsCache(fake_fetch))
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["title"], "Personal Trainer")
        self.assertIn("No German required", rows[0]["body_text"])
        self.assertIsNone(rows[0]["expires_at"])

    def test_career_page_adapter_detects_active_hiring_and_no_open_positions(self) -> None:
        src = {
            "source_id": "aware_pilates",
            "name": "Aware Pilates Careers",
            "publisher": "Aware Pilates",
            "endpoint_url": "https://www.awarepilates.at/en/careers/",
            "allowed_domains": ["awarepilates.at"],
            "default_city": "Vienna",
            "default_district": "1060",
        }
        active_html = (
            b"<html><head><title>Pilates Instructor Jobs in Vienna | Aware Pilates</title>"
            b"<meta name='description' content='Become a Reformer Pilates instructor in 1060 Vienna.'>"
            b"</head><body><nav>Deutsch Skip to content</nav><main>"
            b"<h1>Reformer Pilates instructor jobs in Vienna</h1>"
            b"<p>We are looking for passionate Reformer Pilates instructors to join our team in 1060 and 1190 Vienna. Classes in English and German.</p>"
            b"</main></body></html>"
        )
        rows = parse_career_page(src, active_html)
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["title"], "Pilates Instructor Jobs in Vienna")
        self.assertIn("Reformer Pilates instructors", rows[0]["body_text"])
        self.assertNotIn("Skip to content", rows[0]["body_text"])

        empty_html = (
            b"<html><head><title>Work with us | Studio</title></head>"
            b"<body><main><h1>Work with us</h1><p>NO OPEN POSITIONS</p></main></body></html>"
        )
        self.assertEqual(parse_career_page(src, empty_html), [])

    def test_gzip_decompression_and_main_html_extraction(self) -> None:
        import gzip
        import zlib

        raw = b"<html><body><nav>Deutsch Impressum Datenschutz</nav><main>" + b"English fitness coaching in Vienna. " * 6 + b"</main></body></html>"
        self.assertEqual(_decompress_payload(gzip.compress(raw), "gzip"), raw)
        self.assertEqual(_decompress_payload(gzip.compress(raw), ""), raw)
        self.assertEqual(_decompress_payload(zlib.compress(raw), "deflate"), raw)

        _, _, body = extract_html_meta(raw.decode("utf-8"))
        self.assertIn("English fitness coaching in Vienna", body)
        self.assertNotIn("Impressum", body)

    def test_submission_validator_rejects_pii_german_and_takedown_ids(self) -> None:
        with TemporaryDirectory() as tmp:
            tpath = Path(tmp)
            bad = tpath / "bad.json"
            url = "https://example.com/bad"
            takedown = tpath / "takedown.json"
            takedown.write_text(
                json.dumps({"schema_version": 1, "blocked_item_ids": [stable_id(url)], "blocked_urls": []}),
                encoding="utf-8",
            )
            bad.write_text(
                json.dumps(
                    {
                        "title": "Personal Trainer",
                        "employer": "Test Gym hr@example.com",
                        "role_category": "personal_training",
                        "german_requirement": "required",
                        "vienna_district": "9999",
                        "source_url": url,
                        "snippet": "Sehr gute Deutschkenntnisse erforderlich. Contact hr@example.com",
                    }
                ),
                encoding="utf-8",
            )
            errs = validate_submission_file(bad, takedown_path=takedown)
            self.assertTrue(any("GDPR" in e for e in errs))
            self.assertTrue(any("English-only" in e for e in errs))
            self.assertTrue(any("takedown blocklist" in e for e in errs))
            self.assertTrue(any("german_requirement" in e for e in errs))
            self.assertTrue(any("vienna_district" in e for e in errs))
