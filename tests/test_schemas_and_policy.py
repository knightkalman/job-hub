"""Step 1 tests: JSON schemas, policy, registries, and club directory."""

from __future__ import annotations

import json
import unittest
from pathlib import Path

from jobs.common import ROOT, iso_datetime, stable_id, utc_now
from jobs.schema_utils import SchemaValidationError, validate_against_schema
from jobs.validate_submissions import validate_all


def make_valid_job_item() -> dict:
    url = "https://www.holmesplace.at/en/career/personal-trainer-1010"
    now_iso = iso_datetime(utc_now())
    return {
        "schema_version": 1,
        "item_id": stable_id(url),
        "dedupe_fingerprint": stable_id("holmes place|personal trainer|1010"),
        "source_id": "holmes_place_vienna_en",
        "source_channel": "club_direct",
        "source_record_id": "pt-1010",
        "title": "Personal Trainer (English-speaking)",
        "employer": "Holmes Place Vienna",
        "location_city": "Vienna",
        "vienna_district": "1010",
        "work_mode": "on_site",
        "employment_type": "rent_a_spot",
        "language_detected": "en",
        "language_confidence": 0.95,
        "german_requirement": "none",
        "role_category": "personal_training",
        "tags": ["english_primary", "personal_training", "rent_a_spot"],
        "compensation_raw": "EUR 60/session",
        "posted_date": "2026-12-20",
        "posted_date_precision": "day",
        "posted_date_raw": "2026-12-20",
        "first_seen_at": now_iso,
        "last_seen_at": now_iso,
        "expires_at": None,
        "source_url": url,
        "alternate_urls": [],
        "content_access_basis": "public_career_page_metadata",
        "snippet": "Join our international club in 1010 Vienna. No German required.",
        "summary": None,
        "verification_signals": {
            "english_gate": "pass",
            "vienna_gate": "pass",
            "domain_gate": "pass",
            "german_clause_check": "pass",
            "http_status": 200,
        },
        "review_state": "candidate",
        "run_id": "test-run",
        "last_updated": now_iso,
    }


class TestSchemasAndPolicy(unittest.TestCase):
    def test_valid_job_item_passes(self) -> None:
        validate_against_schema(make_valid_job_item(), "jobs/schemas/job-item.schema.json")

    def test_german_required_rejected_by_schema(self) -> None:
        item = make_valid_job_item()
        item["german_requirement"] = "required"
        with self.assertRaises(SchemaValidationError):
            validate_against_schema(item, "jobs/schemas/job-item.schema.json")

    def test_non_vienna_city_rejected_by_schema(self) -> None:
        item = make_valid_job_item()
        item["location_city"] = "Graz"
        with self.assertRaises(SchemaValidationError):
            validate_against_schema(item, "jobs/schemas/job-item.schema.json")

    def test_invalid_district_rejected_by_schema(self) -> None:
        item = make_valid_job_item()
        item["vienna_district"] = "8010"
        with self.assertRaises(SchemaValidationError):
            validate_against_schema(item, "jobs/schemas/job-item.schema.json")

    def test_extra_property_rejected_by_schema(self) -> None:
        item = make_valid_job_item()
        item["personal_phone"] = "+436601234567"
        with self.assertRaises(SchemaValidationError):
            validate_against_schema(item, "jobs/schemas/job-item.schema.json")

    def test_all_registries_clubs_and_template_valid(self) -> None:
        self.assertEqual(validate_all(ROOT), [])

    def test_policy_documents_core_sections(self) -> None:
        text = (ROOT / "jobs" / "policy.md").read_text(encoding="utf-8")
        for needle in ("personal_training", "rent_a_spot", "GDPR", "robots.txt", "pending_secret"):
            self.assertIn(needle, text)

    def test_permitted_content_and_enriched_schemas_load(self) -> None:
        sample = {
            "schema_version": 1,
            "items": [
                {
                    "item_id": "a" * 64,
                    "source_url": "https://example.com/job",
                    "processing_authorized": True,
                    "authorization_basis": "public_api_snippet",
                    "text": "Hiring an English-speaking personal trainer in Vienna 1010.",
                }
            ],
        }
        validate_against_schema(sample, "jobs/schemas/permitted-content.schema.json")
        self.assertTrue((ROOT / "jobs/schemas/enriched-job.schema.json").is_file())
        data = json.loads((ROOT / "public/clubs/clubs.json").read_text(encoding="utf-8"))
        self.assertGreaterEqual(len(data["items"]), 20)

    def test_datetime_and_uri_formats_enforced(self) -> None:
        bad_dt = make_valid_job_item()
        bad_dt["first_seen_at"] = "not-a-datetime"
        with self.assertRaises(SchemaValidationError):
            validate_against_schema(bad_dt, "jobs/schemas/job-item.schema.json")

        bad_uri = make_valid_job_item()
        bad_uri["source_url"] = "https://example.com/has spaces"
        with self.assertRaises(SchemaValidationError):
            validate_against_schema(bad_uri, "jobs/schemas/job-item.schema.json")
