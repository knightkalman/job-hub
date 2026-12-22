"""Step 2 tests: job boards collector, API key redaction, missing keys, and Arbeitnow/RSS."""

from __future__ import annotations

import json
import unittest
from datetime import datetime, timezone
from pathlib import Path
from tempfile import TemporaryDirectory

from jobs.collectors.job_boards import (
    collect_job_boards,
    fetch_adzuna,
    fetch_arbeitnow,
    fetch_englishjobsearch_at,
    fetch_jooble,
    fetch_rss_atom,
    fetch_serpapi_google_jobs,
    fetch_sitemap_jobs,
)
from jobs.common import CollectionError, RobotsCache, redact_secrets

NOW = datetime(2026, 12, 21, 10, 0, tzinfo=timezone.utc)


class TestJobBoardsCollector(unittest.TestCase):
    def test_adzuna_parses_results(self) -> None:
        payload = json.dumps(
            {
                "results": [
                    {
                        "id": "adz-1",
                        "title": "Personal Trainer",
                        "company": {"display_name": "Holmes Place"},
                        "location": {"display_name": "Vienna"},
                        "redirect_url": "https://www.adzuna.at/land/ad/123?utm_source=test",
                        "description": "English-speaking PT needed in 1010 Vienna.",
                        "salary_min": 32000,
                        "salary_max": 45000,
                        "created": "2026-12-20T09:00:00Z",
                        "contract_time": "full_time",
                    }
                ]
            }
        ).encode("utf-8")
        source = {
            "source_id": "adzuna_at",
            "name": "Adzuna AT",
            "endpoint_url": "https://api.adzuna.com/v1/api/jobs/at/search/1",
            "queries": ["personal trainer"],
            "max_queries_per_run": 1,
        }
        rows = fetch_adzuna(
            source,
            env={"ADZUNA_APP_ID": "id123", "ADZUNA_APP_KEY": "secretkey"},
            fetcher=lambda url, **kw: payload,
            now=NOW,
        )
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["source_channel"], "job_board")
        self.assertIn("32,000-45,000", rows[0]["compensation_raw"])

    def test_jooble_redacts_api_key_on_error(self) -> None:
        secret = "SUPER_SECRET_JOOBLE_KEY_999"

        def failing_fetcher(url: str, **kw) -> bytes:
            self.assertIn(secret, kw.get("redact_tokens", ()))
            raise CollectionError(redact_secrets(f"boom {url}", kw.get("redact_tokens", ())))

        source = {
            "source_id": "jooble_at",
            "name": "Jooble AT",
            "endpoint_url": "https://jooble.org/api",
            "queries": ["pilates"],
            "max_queries_per_run": 1,
        }
        with self.assertRaises(CollectionError) as ctx:
            fetch_jooble(source, env={"JOOBLE_API_KEY": secret}, fetcher=failing_fetcher, now=NOW)
        self.assertNotIn(secret, str(ctx.exception))

    def test_serpapi_respects_query_budget(self) -> None:
        calls = []

        def fake_fetch(url: str, **kw) -> bytes:
            calls.append(url)
            return json.dumps(
                {
                    "jobs_results": [
                        {
                            "job_id": f"sj-{len(calls)}",
                            "title": "Yoga Teacher Vienna",
                            "company_name": "Flow Studio",
                            "location": "Vienna, Austria",
                            "description": "Teach English yoga classes in 1070 Vienna.",
                            "apply_options": [{"link": f"https://example.com/job/{len(calls)}"}],
                            "detected_extensions": {"posted_at": "2 days ago", "schedule_type": "Part-time"},
                        }
                    ]
                }
            ).encode("utf-8")

        source = {
            "source_id": "serpapi_google_jobs_vienna",
            "name": "SerpApi",
            "endpoint_url": "https://serpapi.com/search.json",
            "queries": ["q1", "q2", "q3", "q4", "q5"],
            "max_queries_per_run": 2,
        }
        rows = fetch_serpapi_google_jobs(source, env={"SERPAPI_API_KEY": "tok"}, fetcher=fake_fetch, now=NOW)
        self.assertEqual(len(calls), 2)
        self.assertEqual(len(rows), 2)

    def test_arbeitnow_and_rss_atom(self) -> None:
        arbeit_bytes = json.dumps(
            {
                "data": [
                    {
                        "slug": "pt-vienna",
                        "title": "Personal Trainer Vienna",
                        "company_name": "FitLab",
                        "url": "https://www.arbeitnow.com/jobs/pt-vienna",
                        "description": "Join our English-speaking fitness club.",
                        "location": "Vienna",
                        "tags": ["fitness"],
                        "job_types": ["full_time"],
                        "created_at": 1766000000,
                    }
                ]
            }
        ).encode("utf-8")
        rows = fetch_arbeitnow(
            {"source_id": "arbeitnow_public", "name": "Arbeitnow", "endpoint_url": "https://www.arbeitnow.com/api/job-board-api"},
            fetcher=lambda url, **kw: arbeit_bytes,
        )
        self.assertEqual(len(rows), 1)

        rss_xml = b"""<rss version="2.0"><channel><item>
            <title>CrossFit Coach Vienna</title>
            <link>https://example.com/cf</link>
            <description>English-speaking CrossFit Level 1 coach needed in 1020 Vienna.</description>
            <pubDate>Mon, 21 Dec 2026 08:00:00 GMT</pubDate>
        </item></channel></rss>"""
        rss_rows = fetch_rss_atom(
            {"source_id": "rss_test", "publisher": "Board", "endpoint_url": "https://example.com/feed.xml"},
            fetcher=lambda url, **kw: rss_xml,
        )
        self.assertEqual(len(rss_rows), 1)
        self.assertEqual(rss_rows[0]["title"], "CrossFit Coach Vienna")

    def test_missing_keys_skip_cleanly(self) -> None:
        with TemporaryDirectory() as tmp:
            reg_path = Path(tmp) / "boards.json"
            reg_path.write_text(
                json.dumps(
                    {
                        "registry_version": 1,
                        "sources": [
                            {
                                "source_id": "adzuna_at",
                                "name": "Adzuna AT",
                                "publisher": "Adzuna",
                                "channel": "job_board",
                                "adapter_type": "adzuna_at",
                                "endpoint_url": "https://api.adzuna.com/v1/api/jobs/at/search/1",
                                "allowed_domains": ["adzuna.at"],
                                "rate_limit_rpm": 10,
                                "robots_checked_date": "2026-12-21",
                                "terms_url": "https://developer.adzuna.com/",
                                "terms_notes": "Official API.",
                                "requires_secret": True,
                                "secret_env_vars": ["ADZUNA_APP_ID", "ADZUNA_APP_KEY"],
                                "enabled": True,
                                "last_checked_date": "2026-12-21",
                            }
                        ],
                    }
                ),
                encoding="utf-8",
            )
            listings, results = collect_job_boards(reg_path, env={}, now=NOW)
            self.assertEqual(listings, [])
            self.assertEqual(results[0]["status"], "skipped_unconfigured")

    def test_sitemap_xml_sweeps_fitness_urls_and_skips_non_fitness_slugs(self) -> None:
        sitemap = b"""<?xml version="1.0" encoding="UTF-8"?>
        <urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">
          <url><loc>https://board.example/job/personalverrechner-1</loc><lastmod>2026-12-20</lastmod></url>
          <url><loc>https://board.example/job/reformer-pilates-instructor-vienna-2</loc><lastmod>2026-12-21</lastmod></url>
        </urlset>"""

        def fake_fetch(url: str, **kw) -> bytes:
            if url.endswith("/robots.txt"):
                return b"User-agent: *\nAllow: /\n"
            if url.endswith("sitemap.xml"):
                return sitemap
            return (
                b"<html><head><title>Reformer Pilates Instructor | Board</title></head>"
                b"<body><main>Join our studio in 1060 Vienna teaching English Reformer Pilates classes. No German required.</main></body></html>"
            )

        src = {
            "source_id": "board_sitemap",
            "publisher": "Board",
            "endpoint_url": "https://board.example/sitemap.xml",
            "allowed_domains": ["board.example"],
            "link_pattern": "/job/",
            "default_city": "Vienna",
            "max_items_per_page": 10,
        }
        rows = fetch_sitemap_jobs(src, fetcher=fake_fetch, robots=RobotsCache(fake_fetch))
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["title"], "Reformer Pilates Instructor")
        self.assertEqual(rows[0]["posted_date_raw"], "2026-12-21")

    def test_englishjobsearch_at_extracts_fitness_clickouts(self) -> None:
        html = (
            b'<a href="/clickout/abc123">Senior Software Engineer</a>'
            b'<a href="/clickout/fit999">Reformer Pilates Instructor</a>'
        )

        def fake_fetch(url: str, **kw) -> bytes:
            if url.endswith("/robots.txt"):
                return b"User-agent: *\nAllow: /\n"
            return html

        src = {
            "source_id": "englishjobsearch_at",
            "publisher": "English JobSearch Austria",
            "endpoint_url": "https://englishjobsearch.at/search",
            "allowed_domains": ["englishjobsearch.at"],
            "queries": ["pilates in Vienna"],
            "max_queries_per_run": 1,
        }
        rows = fetch_englishjobsearch_at(src, now=NOW, fetcher=fake_fetch, robots=RobotsCache(fake_fetch))
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["title"], "Reformer Pilates Instructor")
        self.assertEqual(rows[0]["declared_language"], "en")
