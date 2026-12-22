"""Channel 4 collector: budgeted general search engine discovery & URL verification."""

from __future__ import annotations

import json
import os
import urllib.parse
from datetime import datetime
from pathlib import Path
from typing import Any, Mapping, Sequence

from jobs.common import (
    ROOT,
    CollectionError,
    Fetcher,
    RateLimiter,
    RobotsCache,
    build_raw_listing,
    canonicalize_url,
    extract_html_meta,
    extract_jsonld_job_postings,
    fetch_bytes,
    format_jsonld_location,
    format_jsonld_salary,
    parse_iso_date,
    redact_secrets,
    utc_now,
)
from jobs.schema_utils import validate_against_schema

DEFAULT_SEARCH_SOURCES = ROOT / "jobs" / "sources_search.json"
DEFAULT_MAX_VERIFICATIONS_PER_SOURCE = 30


def _select_queries(queries: list[str], max_queries: int, now: datetime) -> list[str]:
    if not queries:
        return []
    cap = max(1, min(max_queries, len(queries)))
    offset = now.timetuple().tm_yday % len(queries)
    return [queries[(offset + idx) % len(queries)] for idx in range(cap)]


def _employer_from_url(url: str) -> str:
    host = (urllib.parse.urlsplit(url).hostname or "").lower().removeprefix("www.")
    if not host:
        return "Web Discovery"
    stem = host.split(".")[0].replace("-", " ").replace("_", " ").strip()
    return stem.title() or host


def verify_discovered_url(
    url: str,
    *,
    fetcher: Fetcher = fetch_bytes,
    robots: RobotsCache | None = None,
    blocked_domains: Sequence[str] = (),
) -> dict[str, Any]:
    """Check HTTPS validity, robots.txt, HTTP status, and extract page metadata."""
    canon = canonicalize_url(url, blocked_domains=blocked_domains)
    robots_cache = robots or RobotsCache(fetcher)
    if not robots_cache.allowed(canon):
        return {"url": canon, "http_status": 403, "skip": True, "reason": "robots_disallow"}
    try:
        raw = fetcher(canon, timeout=10, attempts=2)
    except CollectionError as error:
        return {
            "url": canon,
            "http_status": error.status_code,
            "skip": True,
            "reason": f"fetch_error:{error.status_code}",
        }
    html_text = raw.decode("utf-8", errors="replace")
    postings = extract_jsonld_job_postings(html_text)
    if postings:
        p = postings[0]
        org = p.get("hiringOrganization") or {}
        employer = org.get("name") if isinstance(org, dict) else str(org or "")
        return {
            "url": canon,
            "http_status": 200,
            "skip": False,
            "access_basis": "public_jsonld_metadata",
            "title": str(p.get("title") or ""),
            "employer": str(employer or _employer_from_url(canon)),
            "body_text": str(p.get("description") or ""),
            "location_hint": format_jsonld_location(p.get("jobLocation")),
            "compensation_raw": format_jsonld_salary(p.get("baseSalary")),
            "posted_date_raw": p.get("datePosted"),
            "expires_at": parse_iso_date(p.get("validThrough")),
        }
    title, desc, body = extract_html_meta(html_text)
    return {
        "url": canon,
        "http_status": 200,
        "skip": False,
        "access_basis": "public_search_api_metadata",
        "title": title,
        "employer": _employer_from_url(canon),
        "body_text": f"{desc} {body}".strip(),
        "location_hint": "",
        "compensation_raw": None,
        "posted_date_raw": None,
        "expires_at": None,
    }


def _fetch_provider_hits(
    source: dict[str, Any],
    queries: list[str],
    *,
    env: Mapping[str, str],
    fetcher: Fetcher,
    rate_limiter: RateLimiter | None = None,
) -> list[dict[str, str]]:
    adapter = source["adapter_type"]
    hits: list[dict[str, str]] = []
    seen: set[str] = set()

    if adapter == "brave_search":
        key = env.get("BRAVE_SEARCH_API_KEY", "").strip()
        if not key:
            raise KeyError("BRAVE_SEARCH_API_KEY")
        for query in queries:
            if rate_limiter is not None:
                rate_limiter.wait(source["source_id"], source.get("rate_limit_rpm"))
            params = urllib.parse.urlencode(
                {"q": query, "country": "AT", "search_lang": "en", "freshness": "pm", "count": 10}
            )
            raw = fetcher(
                f"{source['endpoint_url']}?{params}",
                headers={"X-Subscription-Token": key, "Accept": "application/json"},
                redact_tokens=(key,),
            )
            payload = json.loads(raw.decode("utf-8"))
            for item in (payload.get("web") or {}).get("results", []):
                u = str(item.get("url") or "")
                if u and u not in seen:
                    seen.add(u)
                    hits.append(
                        {
                            "url": u,
                            "title": str(item.get("title") or ""),
                            "snippet": str(item.get("description") or ""),
                        }
                    )
    elif adapter == "google_cse":
        key = env.get("GOOGLE_CSE_API_KEY", "").strip()
        cx = env.get("GOOGLE_CSE_ID", "").strip()
        if not key or not cx:
            raise KeyError("GOOGLE_CSE_API_KEY/GOOGLE_CSE_ID")
        for query in queries:
            if rate_limiter is not None:
                rate_limiter.wait(source["source_id"], source.get("rate_limit_rpm"))
            params = urllib.parse.urlencode({"key": key, "cx": cx, "q": query, "num": 10})
            raw = fetcher(f"{source['endpoint_url']}?{params}", redact_tokens=(key, cx))
            payload = json.loads(raw.decode("utf-8"))
            for item in payload.get("items", []):
                u = str(item.get("link") or "")
                if u and u not in seen:
                    seen.add(u)
                    hits.append(
                        {
                            "url": u,
                            "title": str(item.get("title") or ""),
                            "snippet": str(item.get("snippet") or ""),
                        }
                    )
    elif adapter == "tavily_search":
        key = env.get("TAVILY_API_KEY", "").strip()
        if not key:
            raise KeyError("TAVILY_API_KEY")
        for query in queries:
            if rate_limiter is not None:
                rate_limiter.wait(source["source_id"], source.get("rate_limit_rpm"))
            body = json.dumps(
                {"api_key": key, "query": query, "search_depth": "basic", "max_results": 10}
            ).encode("utf-8")
            raw = fetcher(
                source["endpoint_url"],
                data=body,
                method="POST",
                headers={"Content-Type": "application/json"},
                redact_tokens=(key,),
            )
            payload = json.loads(raw.decode("utf-8"))
            for item in payload.get("results", []):
                u = str(item.get("url") or "")
                if u and u not in seen:
                    seen.add(u)
                    hits.append(
                        {
                            "url": u,
                            "title": str(item.get("title") or ""),
                            "snippet": str(item.get("content") or ""),
                        }
                    )
    elif adapter == "serpapi_web":
        key = env.get("SERPAPI_API_KEY", "").strip()
        if not key:
            raise KeyError("SERPAPI_API_KEY")
        for query in queries:
            if rate_limiter is not None:
                rate_limiter.wait(source["source_id"], source.get("rate_limit_rpm"))
            params = urllib.parse.urlencode(
                {"engine": "google", "q": query, "gl": "at", "hl": "en", "num": 10, "api_key": key}
            )
            raw = fetcher(f"{source['endpoint_url']}?{params}", redact_tokens=(key,))
            payload = json.loads(raw.decode("utf-8"))
            for item in payload.get("organic_results", []):
                u = str(item.get("link") or "")
                if u and u not in seen:
                    seen.add(u)
                    hits.append(
                        {
                            "url": u,
                            "title": str(item.get("title") or ""),
                            "snippet": str(item.get("snippet") or ""),
                        }
                    )
    else:
        raise CollectionError(f"unsupported search adapter: {adapter}")
    return hits


def collect_search_discovery(
    sources_path: Path = DEFAULT_SEARCH_SOURCES,
    *,
    now: datetime | None = None,
    env: Mapping[str, str] | None = None,
    fetcher: Fetcher = fetch_bytes,
    robots: RobotsCache | None = None,
    verify_pages: bool = True,
    max_verifications_per_source: int = DEFAULT_MAX_VERIFICATIONS_PER_SOURCE,
    rate_limiter: RateLimiter | None = None,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    registry = json.loads(sources_path.read_text(encoding="utf-8"))
    validate_against_schema(registry, "jobs/schemas/source-registry.schema.json")
    runtime_env = os.environ if env is None else env
    run_time = now or utc_now()
    robots_cache = robots or RobotsCache(fetcher)
    limiter = (
        rate_limiter
        if rate_limiter is not None
        else (RateLimiter(max_wait_seconds=1.5) if fetcher is fetch_bytes else None)
    )
    query_packs = registry.get("query_packs", [])
    blocked_domains = tuple(registry.get("blocklist_domains", []))
    global_cap = registry.get("max_queries_per_run", 8)

    all_listings: list[dict[str, Any]] = []
    source_results: list[dict[str, Any]] = []

    for source in registry["sources"]:
        if not source.get("enabled"):
            continue
        sid = source["source_id"]
        cap = min(source.get("max_queries_per_run", global_cap), global_cap)
        queries = _select_queries(source.get("queries") or query_packs, cap, run_time)
        try:
            hits = _fetch_provider_hits(
                source, queries, env=runtime_env, fetcher=fetcher, rate_limiter=limiter
            )
            rows: list[dict[str, Any]] = []
            verified_count = 0
            for hit in hits:
                try:
                    canon = canonicalize_url(hit["url"], blocked_domains=blocked_domains)
                except CollectionError:
                    continue
                if verify_pages:
                    if verified_count >= max_verifications_per_source:
                        break
                    verified_count += 1
                    meta = verify_discovered_url(
                        canon, fetcher=fetcher, robots=robots_cache, blocked_domains=blocked_domains
                    )
                    if meta.get("skip"):
                        continue
                    rows.append(
                        build_raw_listing(
                            source_id=sid,
                            source_channel="search_engine",
                            source_record_id=canon,
                            title=meta.get("title") or hit["title"],
                            employer=meta.get("employer") or _employer_from_url(canon),
                            source_url=canon,
                            content_access_basis=meta.get("access_basis", "public_search_api_metadata"),
                            body_text=f"{hit['snippet']} {meta.get('body_text') or ''}".strip(),
                            location_hint=meta.get("location_hint") or "",
                            compensation_raw=meta.get("compensation_raw"),
                            posted_date_raw=meta.get("posted_date_raw"),
                            expires_at=meta.get("expires_at"),
                            http_status=meta.get("http_status"),
                        )
                    )
                else:
                    rows.append(
                        build_raw_listing(
                            source_id=sid,
                            source_channel="search_engine",
                            source_record_id=canon,
                            title=hit["title"],
                            employer=_employer_from_url(canon),
                            source_url=canon,
                            content_access_basis="public_search_api_metadata",
                            body_text=hit["snippet"],
                            http_status=None,
                        )
                    )
            all_listings.extend(rows)
            source_results.append(
                {
                    "source_id": sid,
                    "channel": "search_engine",
                    "status": "success",
                    "fetched": len(rows),
                }
            )
        except KeyError:
            source_results.append(
                {
                    "source_id": sid,
                    "channel": "search_engine",
                    "status": "skipped_unconfigured",
                }
            )
        except (CollectionError, json.JSONDecodeError, UnicodeDecodeError) as error:
            secrets = [runtime_env.get(k, "") for k in source.get("secret_env_vars", [])]
            source_results.append(
                {
                    "source_id": sid,
                    "channel": "search_engine",
                    "status": "failed",
                    "error": redact_secrets(str(error), secrets)[:200],
                }
            )
    return all_listings, source_results
