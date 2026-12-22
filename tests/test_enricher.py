"""Step 5 tests: optional Antigravity enricher, safety overrides, audit log & error isolation."""

from __future__ import annotations

import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from jobs.common import iso_datetime, stable_id, utc_now
from jobs.enricher import append_audit_jsonl, enrich_candidates, validate_and_apply_overrides


def _candidate(snippet: str = "English-speaking personal trainer in 1010 Vienna.") -> dict:
    url = "https://example.com/pt-vienna"
    ts = iso_datetime(utc_now())
    return {
        "schema_version": 1,
        "item_id": stable_id(url),
        "dedupe_fingerprint": stable_id("club|pt|1010"),
        "source_id": "test_src",
        "source_channel": "club_direct",
        "source_record_id": "1",
        "title": "Personal Trainer",
        "employer": "Test Club",
        "location_city": "Vienna",
        "vienna_district": "1010",
        "work_mode": "on_site",
        "employment_type": "unknown",
        "language_detected": "en",
        "language_confidence": 0.8,
        "german_requirement": "unknown",
        "role_category": "personal_training",
        "tags": ["english_primary"],
        "compensation_raw": None,
        "posted_date": "2026-12-20",
        "posted_date_precision": "day",
        "posted_date_raw": "2026-12-20",
        "first_seen_at": ts,
        "last_seen_at": ts,
        "expires_at": None,
        "source_url": url,
        "alternate_urls": [],
        "content_access_basis": "public_career_page_metadata",
        "snippet": snippet,
        "summary": None,
        "verification_signals": {
            "english_gate": "pass",
            "vienna_gate": "pass",
            "domain_gate": "pass",
            "german_clause_check": "unclear",
            "http_status": 200,
        },
        "review_state": "candidate",
        "run_id": "r1",
        "last_updated": ts,
    }


def _model_reply(**overrides) -> dict:
    base = {
        "english_only_eligible": True,
        "german_requirement": "none",
        "fitness_domain_confirmed": True,
        "role_category": "personal_training",
        "employment_type": "rent_a_spot",
        "vienna_district": "1010",
        "certifications": ["EREPs"],
        "compensation_note": None,
        "summary": "International club in 1010 Vienna seeking an English-speaking personal trainer.",
        "confidence": 0.9,
        "risk_flags": [],
        "editorial_status": "verified",
        "editorial_reasons": [],
    }
    base.update(overrides)
    return base


class TestEnricher(unittest.TestCase):
    def test_skipped_when_unconfigured(self) -> None:
        c = _candidate()
        out, audit, stats = enrich_candidates([c], api_key="", run_id="r1")
        self.assertEqual(stats["status"], "skipped_unconfigured")
        self.assertEqual(len(out), 1)
        self.assertEqual(audit, [])

    def test_valid_verified_and_text_free_audit(self) -> None:
        c = _candidate("Secret source snippet body that must not appear in audit.")

        async def mock_caller(cand, text, key, model):
            return _model_reply(summary="English PT role in 1010 Vienna. Contact test@example.com")

        out, audit, stats = enrich_candidates([c], api_key="k", run_id="r1", caller=mock_caller)
        self.assertEqual(stats["status"], "success")
        self.assertEqual(out[0]["review_state"], "verified")
        self.assertEqual(out[0]["employment_type"], "rent_a_spot")
        self.assertNotIn("test@example.com", out[0]["summary"])
        self.assertNotIn("Secret source snippet", json.dumps(audit))

        with TemporaryDirectory() as tmp:
            audit_path = Path(tmp) / "audit.jsonl"
            append_audit_jsonl(audit_path, audit)
            self.assertTrue(audit_path.exists())

    def test_overrides_force_reject_and_needs_review(self) -> None:
        # Hidden German required overrides model claiming verified
        r1 = validate_and_apply_overrides(_model_reply(german_requirement="required", editorial_status="verified"))
        self.assertEqual(r1["editorial_status"], "rejected")

        # MLM flag overrides model claiming verified
        r2 = validate_and_apply_overrides(_model_reply(risk_flags=["mlm_or_commission_scam"], editorial_status="verified"))
        self.assertEqual(r2["editorial_status"], "rejected")

        # Low confidence downgrades verified to needs_review
        r3 = validate_and_apply_overrides(_model_reply(confidence=0.55, editorial_status="verified"))
        self.assertEqual(r3["editorial_status"], "needs_review")

    def test_provider_failure_keeps_candidate_safe(self) -> None:
        c = _candidate()

        async def boom(cand, text, key, model):
            raise RuntimeError("provider exploded with secret_token_xyz")

        out, audit, stats = enrich_candidates([c], api_key="k", run_id="r1", caller=boom)
        self.assertEqual(stats["status"], "partial")
        self.assertEqual(stats["failed"], 1)
        self.assertEqual(out[0]["review_state"], "candidate")
        self.assertNotIn("secret_token_xyz", json.dumps(audit))

    def test_needs_review_is_not_reenriched_repeatedly(self) -> None:
        c = _candidate()
        calls = 0

        async def unclear_caller(cand, text, key, model):
            nonlocal calls
            calls += 1
            return _model_reply(
                german_requirement="unclear",
                confidence=0.65,
                risk_flags=["insufficient_text"],
                editorial_status="needs_review",
                editorial_reasons=["Unclear German clause"],
            )

        out1, _, _ = enrich_candidates([c], api_key="k", run_id="r1", caller=unclear_caller)
        out2, _, stats2 = enrich_candidates(out1, api_key="k", run_id="r2", caller=unclear_caller)
        self.assertEqual(calls, 1)
        self.assertEqual(out2[0]["review_state"], "needs_review")
        self.assertEqual(stats2["processed"], 0)
