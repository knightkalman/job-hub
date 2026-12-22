"""Step 6 & 7 tests: atomic publisher, total-failure guard, and end-to-end pipeline."""

from __future__ import annotations

import json
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from tempfile import TemporaryDirectory

from jobs.common import CollectionError, build_raw_listing, stable_id
from jobs.pipeline import run_pipeline
from jobs.publish_metadata import publish
from jobs.schema_utils import validate_against_schema

NOW = datetime(2026, 12, 21, 12, 0, tzinfo=timezone.utc)


class TestPublisherAndPipeline(unittest.TestCase):
    def test_end_to_end_pipeline_filters_dedupes_and_publishes(self) -> None:
        raw_items = [
            build_raw_listing(
                source_id="holmes_place_vienna_en",
                source_channel="club_direct",
                source_record_id="hp-1",
                title="Personal Trainer (English-speaking)",
                employer="Holmes Place Vienna",
                source_url="https://www.holmesplace.at/en/career/pt-1?utm_source=test",
                content_access_basis="public_career_page_metadata",
                body_text="International health club in 1010 Vienna seeking a certified personal trainer. No German required. EUR 60/session.",
                posted_date_raw="2026-12-20",
            ),
            # Duplicate of Holmes Place from job board (should merge under club_direct)
            build_raw_listing(
                source_id="adzuna_at",
                source_channel="job_board",
                source_record_id="adz-1",
                title="Personal Trainer — Vienna",
                employer="Holmes Place Vienna",
                source_url="https://www.adzuna.at/jobs/pt-1",
                content_access_basis="public_api_metadata",
                body_text="Join Holmes Place in 1010 Vienna. English working language.",
                posted_date_raw="2026-12-20",
            ),
            # Non-fitness false positive
            build_raw_listing(
                source_id="adzuna_at",
                source_channel="job_board",
                source_record_id="adz-2",
                title="Business English Trainer",
                employer="Language School",
                source_url="https://www.adzuna.at/jobs/esl-2",
                content_access_basis="public_api_metadata",
                body_text="Teach corporate English in 1010 Vienna.",
            ),
            # English title, German body (without mandatory German clause -> accepted as language_detected='de' in default mode)
            build_raw_listing(
                source_id="ryse_movement_wp",
                source_channel="club_direct",
                source_record_id="ryse-1",
                title="WE ARE HIRING: PILATES MAT AND FITNESS TRAINER",
                employer="RYSE Movement",
                source_url="https://www.ryse-movement.com/hiring-de",
                content_access_basis="public_career_page_metadata",
                body_text="Du bist Pilates Matte Trainer/in in 1010 Wien und suchst eine neue Herausforderung? Voraussetzungen: 1 Jahr Studioerfahrung und verlässlich.",
            ),
            # Mandatory German clause (always rejected)
            build_raw_listing(
                source_id="adzuna_at",
                source_channel="job_board",
                source_record_id="adz-de-req",
                title="Personal Trainer Wien",
                employer="Strict Gym",
                source_url="https://www.adzuna.at/jobs/de-req",
                content_access_basis="public_api_metadata",
                body_text="Wir suchen einen Personal Trainer in Wien. Sehr gute Deutschkenntnisse erforderlich.",
            ),
            # US Vienna false positive
            build_raw_listing(
                source_id="adzuna_at",
                source_channel="job_board",
                source_record_id="adz-3",
                title="Personal Trainer Vienna, VA",
                employer="Fairfax Gym",
                source_url="https://www.adzuna.com/jobs/va-1",
                content_access_basis="public_api_metadata",
                body_text="English-speaking personal trainer in Vienna, Virginia.",
            ),
        ]

        with TemporaryDirectory() as tmp:
            tpath = Path(tmp)
            state_path = tpath / "candidates.json"
            out_path = tpath / "jobs.json"
            takedown = tpath / "takedown.json"
            takedown.write_text(json.dumps({"schema_version": 1, "blocked_item_ids": [], "blocked_urls": []}))

            state, feed = run_pipeline(
                mode="core",
                state_path=state_path,
                output_path=out_path,
                takedown_path=takedown,
                run_id="test-e2e",
                do_publish=True,
                now=NOW,
                collectors={
                    "mock": lambda: (
                        raw_items,
                        [
                            {"source_id": "holmes_place_vienna_en", "channel": "club_direct", "status": "success", "fetched": 2},
                            {"source_id": "adzuna_at", "channel": "job_board", "status": "success", "fetched": 3},
                        ],
                    )
                },
            )
            assert feed is not None
            validate_against_schema(feed, "jobs/schemas/public-feed.schema.json")
            self.assertEqual(len(feed["items"]), 2)
            by_url = {it["source_url"]: it for it in feed["items"]}
            item = by_url["https://www.holmesplace.at/en/career/pt-1"]
            self.assertEqual(item["source_channel"], "club_direct")
            self.assertEqual(item["language_detected"], "en")
            self.assertEqual(len(item["alternate_urls"]), 1)
            self.assertEqual(by_url["https://www.ryse-movement.com/hiring-de"]["language_detected"], "de")
            self.assertEqual(feed["channel_counts"]["club_direct"], 2)

            # Strict english_only=True excludes German-body RYSE ad
            _, strict_feed = run_pipeline(
                mode="core",
                state_path=tpath / "strict_state.json",
                output_path=tpath / "strict_jobs.json",
                takedown_path=takedown,
                run_id="test-strict",
                do_publish=True,
                english_only=True,
                now=NOW,
                collectors={
                    "mock": lambda: (
                        raw_items,
                        [
                            {"source_id": "holmes_place_vienna_en", "channel": "club_direct", "status": "success", "fetched": 2},
                            {"source_id": "adzuna_at", "channel": "job_board", "status": "success", "fetched": 4},
                        ],
                    )
                },
            )
            assert strict_feed is not None
            self.assertEqual(len(strict_feed["items"]), 1)

            # Verify takedown removes item on re-publish
            takedown.write_text(json.dumps({"schema_version": 1, "blocked_item_ids": [stable_id(item["source_url"])], "blocked_urls": []}))
            feed2 = publish(state_path=state_path, output_path=out_path, takedown_path=takedown, generated_at=NOW)
            self.assertEqual(len(feed2["items"]), 1)
            self.assertNotIn(item["source_url"], [x["source_url"] for x in feed2["items"]])

    def test_total_failure_refuses_to_overwrite_public_feed(self) -> None:
        with TemporaryDirectory() as tmp:
            tpath = Path(tmp)
            state_path = tpath / "state.json"
            out_path = tpath / "jobs.json"
            out_path.write_text('{"keep":"me"}', encoding="utf-8")
            state_path.write_text(
                json.dumps(
                    {
                        "state_version": 1,
                        "latest_run": {
                            "run_id": "fail-1",
                            "started_at": "2026-12-21T12:00:00Z",
                            "status": "failed",
                            "sources_succeeded": 0,
                            "sources_total": 2,
                            "source_results": [],
                        },
                        "items": [],
                    }
                ),
                encoding="utf-8",
            )
            with self.assertRaises(CollectionError):
                publish(state_path=state_path, output_path=out_path, generated_at=NOW)
            self.assertEqual(out_path.read_text(encoding="utf-8"), '{"keep":"me"}')

    def test_heartbeat_skips_unchanged_rewrite_and_merges_source_results(self) -> None:
        with TemporaryDirectory() as tmp:
            tpath = Path(tmp)
            state_path = tpath / "candidates.json"
            out_path = tpath / "jobs.json"
            takedown = tpath / "takedown.json"
            takedown.write_text(json.dumps({"schema_version": 1, "blocked_item_ids": [], "blocked_urls": []}))

            # Initial core run writes public feed.
            run_pipeline(
                mode="core",
                state_path=state_path,
                output_path=out_path,
                takedown_path=takedown,
                run_id="core-1",
                do_publish=True,
                heartbeat_hours=72,
                now=NOW,
                collectors={
                    "core": lambda: (
                        [],
                        [{"source_id": "holmes_place_vienna_en", "channel": "club_direct", "status": "success", "fetched": 0}],
                    )
                },
            )
            first_bytes = out_path.read_text(encoding="utf-8")

            # Identical run 12 hours later (< 72h heartbeat) must leave jobs.json byte-identical.
            run_pipeline(
                mode="core",
                state_path=state_path,
                output_path=out_path,
                takedown_path=takedown,
                run_id="core-2",
                do_publish=True,
                heartbeat_hours=72,
                now=NOW + timedelta(hours=12),
                collectors={
                    "core": lambda: (
                        [],
                        [{"source_id": "holmes_place_vienna_en", "channel": "club_direct", "status": "success", "fetched": 0}],
                    )
                },
            )
            self.assertEqual(out_path.read_text(encoding="utf-8"), first_bytes)

            # After 73 hours (> 72h heartbeat), timestamp refreshes cleanly.
            run_pipeline(
                mode="core",
                state_path=state_path,
                output_path=out_path,
                takedown_path=takedown,
                run_id="core-3",
                do_publish=True,
                heartbeat_hours=72,
                now=NOW + timedelta(hours=73),
                collectors={
                    "core": lambda: (
                        [],
                        [{"source_id": "holmes_place_vienna_en", "channel": "club_direct", "status": "success", "fetched": 0}],
                    )
                },
            )
            self.assertNotEqual(out_path.read_text(encoding="utf-8"), first_bytes)

            # Subsequent search-mode run must preserve core source_results instead of wiping them.
            _, search_feed = run_pipeline(
                mode="search",
                state_path=state_path,
                output_path=out_path,
                takedown_path=takedown,
                run_id="search-1",
                do_publish=True,
                now=NOW + timedelta(hours=74),
                collectors={
                    "search": lambda: (
                        [],
                        [{"source_id": "brave_search_vienna", "channel": "search_engine", "status": "success", "fetched": 0}],
                    )
                },
            )
            assert search_feed is not None
            sids = {s["source_id"] for s in search_feed["source_results"]}
            self.assertIn("holmes_place_vienna_en", sids)
            self.assertIn("brave_search_vienna", sids)

            # Next core run replaces core sources (dropping disabled ones) while keeping search sources.
            _, core_after = run_pipeline(
                mode="core",
                state_path=state_path,
                output_path=out_path,
                takedown_path=takedown,
                run_id="core-4",
                do_publish=True,
                now=NOW + timedelta(hours=75),
                collectors={
                    "core": lambda: (
                        [],
                        [{"source_id": "aware_pilates", "channel": "club_direct", "status": "success", "fetched": 0}],
                    )
                },
            )
            assert core_after is not None
            sids_after = {s["source_id"] for s in core_after["source_results"]}
            self.assertEqual(sids_after, {"aware_pilates", "brave_search_vienna"})

    def test_remote_outage_fails_even_when_local_community_succeeds(self) -> None:
        with TemporaryDirectory() as tmp:
            tpath = Path(tmp)
            state_path = tpath / "candidates.json"
            out_path = tpath / "jobs.json"
            out_path.write_text('{"keep":"me"}', encoding="utf-8")
            takedown = tpath / "takedown.json"
            takedown.write_text(json.dumps({"schema_version": 1, "blocked_item_ids": [], "blocked_urls": []}))

            state, feed = run_pipeline(
                mode="core",
                state_path=state_path,
                output_path=out_path,
                takedown_path=takedown,
                run_id="outage-1",
                do_publish=True,
                now=NOW,
                collectors={
                    "mock": lambda: (
                        [],
                        [
                            {"source_id": "arbeitnow_public", "channel": "job_board", "status": "failed", "error": "DNS"},
                            {"source_id": "community_submissions", "channel": "community_submission", "status": "success", "fetched": 0},
                        ],
                    )
                },
            )
            self.assertEqual(state["latest_run"]["status"], "failed")
            self.assertIsNone(feed)
            self.assertEqual(out_path.read_text(encoding="utf-8"), '{"keep":"me"}')
