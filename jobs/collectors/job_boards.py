"""Channel 1 collector: job websites, aggregator APIs, and expat boards."""

from __future__ import annotations

import json
import os
import re
import urllib.parse
import xml.etree.ElementTree as ET
from datetime import datetime
from pathlib import Path
from typing import Any, Mapping

from jobs.common import (
    ROOT,
    CollectionError,
    Fetcher,
    RobotsCache,
    build_raw_listing,
    canonicalize_url,
    extract_jsonld_job_postings,
    fetch_bytes,
    format_jsonld_location,
    format_jsonld_salary,
    redact_secrets,
    sanitize_text,
    utc_now,
)
from jobs.schema_utils import validate_against_schema

DEFAULT_BOARDS_SOURCES = ROOT / "jobs" / "sources_boards.json"

FITNESS_LINK_KEYWORDS = re.compile(
    r"(trainer|fitness|coach|pilates|yoga|crossfit|hyrox|gym|wellness|studio|sport|cycling|barre|instructor|swim|boxing)",
    re.IGNORECASE,
)


def _local_name(tag: str) -> str:
    return tag.rsplit("}", 1)[-1].lower()


def _select_queries(
    queries: list[str], max_queries: int, now: datetime
) -> list[str]:
    if not queries:
        return []
    cap = max(1, min(max_queries, len(queries)))
    offset = now.timetuple().tm_yday % len(queries)
    return [queries[(offset + idx) % len(queries)] for idx in range(cap)]


def fetch_adzuna(
    source: dict[str, Any],
    *,
    env: Mapping[str, str],
    fetcher: Fetcher,
    now: datetime,
) -> list[dict[str, Any]]:
    app_id = env.get("ADZUNA_APP_ID", "").strip()
    app_key = env.get("ADZUNA_APP_KEY", "").strip()
    if not app_id or not app_key:
        raise KeyError("ADZUNA_APP_ID/ADZUNA_APP_KEY")

    base = (source["endpoint_url"] or "https://api.adzuna.com/v1/api/jobs/at/search/1").rstrip("/")
    queries = _select_queries(
        source.get("queries", ["personal trainer"]),
        source.get("max_queries_per_run", 6),
        now,
    )
    listings: list[dict[str, Any]] = []
    seen_ids: set[str] = set()
    secrets = (app_id, app_key)
    for query in queries:
        params = urllib.parse.urlencode(
            {
                "app_id": app_id,
                "app_key": app_key,
                "what": query,
                "where": "Vienna",
                "results_per_page": 50,
                "max_days_old": 30,
                "sort_by": "date",
            }
        )
        raw = fetcher(f"{base}?{params}", redact_tokens=secrets)
        try:
            payload = json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as error:
            raise CollectionError(
                redact_secrets(f"invalid Adzuna JSON: {error}", secrets)
            ) from error
        for row in payload.get("results", []):
            if not isinstance(row, dict):
                continue
            url = str(row.get("redirect_url") or "")
            rec_id = str(row.get("id") or url)
            if not url or rec_id in seen_ids:
                continue
            seen_ids.add(rec_id)
            company = row.get("company") or {}
            loc = row.get("location") or {}
            salary = None
            s_min, s_max = row.get("salary_min"), row.get("salary_max")
            if s_min or s_max:
                salary = f"EUR {int(s_min):,}-{int(s_max):,}" if s_min and s_max else f"EUR {int(s_min or s_max):,}"
            listings.append(
                build_raw_listing(
                    source_id=source["source_id"],
                    source_channel="job_board",
                    source_record_id=rec_id,
                    title=str(row.get("title") or ""),
                    employer=str(company.get("display_name") or source["name"]),
                    source_url=url,
                    content_access_basis="public_api_metadata",
                    body_text=str(row.get("description") or ""),
                    location_hint=str(loc.get("display_name") or ""),
                    compensation_raw=salary,
                    posted_date_raw=row.get("created"),
                    employment_hint=str(row.get("contract_time") or row.get("contract_type") or ""),
                    http_status=200,
                )
            )
    return listings


def fetch_jooble(
    source: dict[str, Any],
    *,
    env: Mapping[str, str],
    fetcher: Fetcher,
    now: datetime,
) -> list[dict[str, Any]]:
    api_key = env.get("JOOBLE_API_KEY", "").strip()
    if not api_key:
        raise KeyError("JOOBLE_API_KEY")

    base = (source["endpoint_url"] or "https://jooble.org/api").rstrip("/")
    endpoint = f"{base}/{api_key}"
    queries = _select_queries(
        source.get("queries", ["personal trainer"]),
        source.get("max_queries_per_run", 6),
        now,
    )
    listings: list[dict[str, Any]] = []
    seen_urls: set[str] = set()
    for query in queries:
        body = json.dumps({"keywords": query, "location": "Vienna", "page": 1}).encode("utf-8")
        raw = fetcher(
            endpoint,
            data=body,
            method="POST",
            headers={"Content-Type": "application/json"},
            redact_tokens=(api_key,),
        )
        try:
            payload = json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as error:
            raise CollectionError(
                redact_secrets(f"invalid Jooble JSON: {error}", (api_key,))
            ) from error
        for row in payload.get("jobs", []):
            if not isinstance(row, dict):
                continue
            link = str(row.get("link") or "")
            if not link or link in seen_urls:
                continue
            seen_urls.add(link)
            listings.append(
                build_raw_listing(
                    source_id=source["source_id"],
                    source_channel="job_board",
                    source_record_id=str(row.get("id") or link),
                    title=str(row.get("title") or ""),
                    employer=str(row.get("company") or source["name"]),
                    source_url=link,
                    content_access_basis="public_api_metadata",
                    body_text=str(row.get("snippet") or ""),
                    location_hint=str(row.get("location") or "Vienna"),
                    compensation_raw=str(row.get("salary") or "") or None,
                    posted_date_raw=row.get("updated"),
                    employment_hint=str(row.get("type") or ""),
                    http_status=200,
                )
            )
    return listings


def fetch_serpapi_google_jobs(
    source: dict[str, Any],
    *,
    env: Mapping[str, str],
    fetcher: Fetcher,
    now: datetime,
) -> list[dict[str, Any]]:
    api_key = env.get("SERPAPI_API_KEY", "").strip()
    if not api_key:
        raise KeyError("SERPAPI_API_KEY")

    base = source["endpoint_url"] or "https://serpapi.com/search.json"
    queries = _select_queries(
        source.get("queries", ["personal trainer"]),
        source.get("max_queries_per_run", 6),
        now,
    )
    listings: list[dict[str, Any]] = []
    seen_ids: set[str] = set()
    for query in queries:
        params = urllib.parse.urlencode(
            {
                "engine": "google_jobs",
                "q": query,
                "location": "Vienna, Austria",
                "hl": "en",
                "gl": "at",
                "api_key": api_key,
            }
        )
        raw = fetcher(f"{base}?{params}", redact_tokens=(api_key,))
        try:
            payload = json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as error:
            raise CollectionError(
                redact_secrets(f"invalid SerpApi JSON: {error}", (api_key,))
            ) from error
        for row in payload.get("jobs_results", []):
            if not isinstance(row, dict):
                continue
            apply_options = row.get("apply_options") or []
            share_link = ""
            if isinstance(apply_options, list) and apply_options:
                share_link = str(apply_options[0].get("link") or "")
            if not share_link:
                share_link = str(row.get("share_link") or row.get("link") or "")
            rec_id = str(row.get("job_id") or share_link)
            if not share_link or rec_id in seen_ids:
                continue
            seen_ids.add(rec_id)
            exts = row.get("detected_extensions") or {}
            listings.append(
                build_raw_listing(
                    source_id=source["source_id"],
                    source_channel="job_board",
                    source_record_id=rec_id,
                    title=str(row.get("title") or ""),
                    employer=str(row.get("company_name") or source["name"]),
                    source_url=share_link,
                    content_access_basis="public_api_metadata",
                    body_text=str(row.get("description") or ""),
                    location_hint=str(row.get("location") or ""),
                    compensation_raw=str(exts.get("salary") or "") or None,
                    posted_date_raw=exts.get("posted_at"),
                    employment_hint=str(exts.get("schedule_type") or ""),
                    http_status=200,
                )
            )
    return listings


def fetch_arbeitnow(
    source: dict[str, Any], *, fetcher: Fetcher
) -> list[dict[str, Any]]:
    url = source["endpoint_url"] or "https://www.arbeitnow.com/api/job-board-api"
    raw = fetcher(url)
    try:
        payload = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as error:
        raise CollectionError(f"invalid Arbeitnow JSON: {error}") from error
    listings: list[dict[str, Any]] = []
    for row in payload.get("data", []):
        if not isinstance(row, dict):
            continue
        link = str(row.get("url") or "")
        if not link:
            continue
        tags = row.get("tags") or []
        job_types = row.get("job_types") or []
        listings.append(
            build_raw_listing(
                source_id=source["source_id"],
                source_channel="job_board",
                source_record_id=str(row.get("slug") or link),
                title=str(row.get("title") or ""),
                employer=str(row.get("company_name") or source["name"]),
                source_url=link,
                content_access_basis="public_api_metadata",
                body_text=f"{row.get('description') or ''} {' '.join(map(str, tags))}",
                location_hint=str(row.get("location") or ""),
                posted_date_raw=row.get("created_at"),
                employment_hint=" ".join(map(str, job_types)),
                http_status=200,
            )
        )
    return listings


def fetch_rss_atom(
    source: dict[str, Any], *, fetcher: Fetcher, channel: str = "job_board"
) -> list[dict[str, Any]]:
    raw = fetcher(source["endpoint_url"])
    try:
        root = ET.fromstring(raw)
    except ET.ParseError as error:
        raise CollectionError(f"invalid RSS/Atom XML: {error}") from error
    entries = [el for el in root.iter() if _local_name(el.tag) in {"item", "entry"}]
    listings: list[dict[str, Any]] = []
    for entry in entries:
        fields = {_local_name(child.tag): child for child in entry}
        title = sanitize_text("".join(fields["title"].itertext())) if "title" in fields else ""
        link_el = fields.get("link")
        link = sanitize_text("".join(link_el.itertext())) if link_el is not None else ""
        if not link and link_el is not None:
            link = link_el.attrib.get("href", "")
        if not title or not link:
            continue
        desc_el = next((fields[k] for k in ("description", "summary", "content") if k in fields), None)
        desc = sanitize_text("".join(desc_el.itertext())) if desc_el is not None else ""
        pub_el = next((fields[k] for k in ("pubdate", "published", "updated", "date") if k in fields), None)
        pub_raw = sanitize_text("".join(pub_el.itertext())) if pub_el is not None else None
        author_el = next((fields[k] for k in ("author", "creator") if k in fields), None)
        employer = sanitize_text("".join(author_el.itertext())) if author_el is not None else source["publisher"]
        listings.append(
            build_raw_listing(
                source_id=source["source_id"],
                source_channel=channel,
                source_record_id=link,
                title=title,
                employer=employer or source["publisher"],
                source_url=link,
                content_access_basis="public_rss_feed",
                body_text=desc,
                posted_date_raw=pub_raw,
                default_city=source.get("default_city"),
                default_district=source.get("default_district"),
                http_status=200,
            )
        )
    return listings


def fetch_board_page(
    source: dict[str, Any], *, fetcher: Fetcher, robots: RobotsCache
) -> list[dict[str, Any]]:
    url = source["endpoint_url"]
    if not robots.allowed(url):
        raise CollectionError("blocked by robots.txt", status_code=403)
    raw = fetcher(url)
    html_text = raw.decode("utf-8", errors="replace")
    listings: list[dict[str, Any]] = []

    for idx, posting in enumerate(extract_jsonld_job_postings(html_text)):
        org = posting.get("hiringOrganization") or {}
        employer = org.get("name") if isinstance(org, dict) else str(org or source["publisher"])
        post_url = str(posting.get("url") or url)
        listings.append(
            build_raw_listing(
                source_id=source["source_id"],
                source_channel="job_board",
                source_record_id=str(posting.get("identifier") or f"{url}#ld-{idx}"),
                title=str(posting.get("title") or ""),
                employer=str(employer or source["publisher"]),
                source_url=post_url,
                content_access_basis="public_jsonld_metadata",
                body_text=str(posting.get("description") or ""),
                location_hint=format_jsonld_location(posting.get("jobLocation")),
                compensation_raw=format_jsonld_salary(posting.get("baseSalary")),
                posted_date_raw=posting.get("datePosted"),
                expires_at=str(posting.get("validThrough") or "")[:10] or None,
                employment_hint=str(posting.get("employmentType") or ""),
                default_city=source.get("default_city"),
                http_status=200,
            )
        )

    if listings:
        return listings

    link_re = re.compile(source["link_pattern"], re.IGNORECASE) if source.get("link_pattern") else None
    seen_hrefs: set[str] = set()
    cap = source.get("max_items_per_page", 40)
    for href, label_html in re.findall(
        r'<a[^>]+href=["\']([^"\']+)["\'][^>]*>(.*?)</a>',
        html_text,
        re.DOTALL | re.IGNORECASE,
    ):
        label = sanitize_text(label_html)
        if len(label) < 6 or len(label) > 200:
            continue
        if not FITNESS_LINK_KEYWORDS.search(f"{href} {label}"):
            continue
        abs_url = urllib.parse.urljoin(url, href)
        if link_re and not link_re.search(abs_url):
            continue
        try:
            canon = canonicalize_url(abs_url, allowed_domains=source["allowed_domains"])
        except CollectionError:
            continue
        if canon in seen_hrefs or canon == canonicalize_url(url):
            continue
        seen_hrefs.add(canon)
        listings.append(
            build_raw_listing(
                source_id=source["source_id"],
                source_channel="job_board",
                source_record_id=canon,
                title=label,
                employer=source["publisher"],
                source_url=canon,
                content_access_basis="public_career_page_metadata",
                body_text=label,
                default_city=source.get("default_city"),
                http_status=200,
            )
        )
        if len(listings) >= cap:
            break
    return listings


def collect_job_boards(
    sources_path: Path = DEFAULT_BOARDS_SOURCES,
    *,
    now: datetime | None = None,
    env: Mapping[str, str] | None = None,
    fetcher: Fetcher = fetch_bytes,
    robots: RobotsCache | None = None,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    registry = json.loads(sources_path.read_text(encoding="utf-8"))
    validate_against_schema(registry, "jobs/schemas/source-registry.schema.json")
    runtime_env = os.environ if env is None else env
    run_time = now or utc_now()
    robots_cache = robots or RobotsCache(fetcher)

    all_listings: list[dict[str, Any]] = []
    source_results: list[dict[str, Any]] = []
    for source in registry["sources"]:
        if not source.get("enabled"):
            continue
        adapter = source["adapter_type"]
        sid = source["source_id"]
        try:
            if adapter == "adzuna_at":
                rows = fetch_adzuna(source, env=runtime_env, fetcher=fetcher, now=run_time)
            elif adapter == "jooble_at":
                rows = fetch_jooble(source, env=runtime_env, fetcher=fetcher, now=run_time)
            elif adapter == "serpapi_google_jobs":
                rows = fetch_serpapi_google_jobs(source, env=runtime_env, fetcher=fetcher, now=run_time)
            elif adapter == "arbeitnow_api":
                rows = fetch_arbeitnow(source, fetcher=fetcher)
            elif adapter == "rss_atom":
                rows = fetch_rss_atom(source, fetcher=fetcher, channel="job_board")
            elif adapter in {"html_links", "jsonld_page"}:
                rows = fetch_board_page(source, fetcher=fetcher, robots=robots_cache)
            else:
                raise CollectionError(f"unsupported job board adapter: {adapter}")
            all_listings.extend(rows)
            source_results.append(
                {
                    "source_id": sid,
                    "channel": "job_board",
                    "status": "success",
                    "fetched": len(rows),
                }
            )
        except KeyError:
            source_results.append(
                {
                    "source_id": sid,
                    "channel": "job_board",
                    "status": "skipped_unconfigured",
                }
            )
        except CollectionError as error:
            source_results.append(
                {
                    "source_id": sid,
                    "channel": "job_board",
                    "status": "failed",
                    "error": redact_secrets(
                        str(error),
                        [runtime_env.get(k, "") for k in source.get("secret_env_vars", [])],
                    )[:200],
                }
            )
    return all_listings, source_results
