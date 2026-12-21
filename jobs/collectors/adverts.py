"""Channel 3 collector: small adverts, community boards, and direct studio submissions."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from jobs.collectors.job_boards import fetch_rss_atom
from jobs.common import (
    ROOT,
    CollectionError,
    Fetcher,
    build_raw_listing,
    fetch_bytes,
    sanitize_text,
    strip_pii,
)
from jobs.schema_utils import validate_against_schema

DEFAULT_ADVERTS_SOURCES = ROOT / "jobs" / "sources_adverts.json"

HIRING_INTENT_RE = re.compile(
    r"\b(hiring|we(?:'re| are) looking for|seeking (?:a |an )?(?:trainer|coach|instructor|teacher)|"
    r"join our team|sub(?:bing)? needed|cover needed|cover teacher|rent[- ]a[- ]spot available|"
    r"studio space available|space for rent|trainer wanted|coach wanted|instructor wanted|"
    r"open position|apply now|now hiring)\b",
    re.IGNORECASE,
)

SEEKER_OR_PROMO_RE = re.compile(
    r"\b(i am a (?:certified |personal )?trainer|i offer personal training|"
    r"book a (?:free |trial )?session|my rates|dm (?:me )?for coaching|"
    r"looking for clients|available for hire|seeking a (?:job|position|role)|"
    r"i(?:'m| am) looking for a (?:job|position|studio)|hire me|my coaching packages)\b",
    re.IGNORECASE,
)


def is_hiring_intent(title: str, text: str = "") -> tuple[bool, str]:
    """Distinguish genuine hiring/subbing/space-rental offers from seeker/promo ads."""
    combined = f"{title} {text}".strip()
    if SEEKER_OR_PROMO_RE.search(combined):
        return False, "seeker_or_promo_advert"
    if HIRING_INTENT_RE.search(combined):
        return True, "hiring_intent_confirmed"
    return False, "no_clear_hiring_intent"


def load_community_submissions(submissions_dir: Path) -> list[dict[str, Any]]:
    if not submissions_dir.exists():
        return []
    listings: list[dict[str, Any]] = []
    for path in sorted(submissions_dir.glob("*.json")):
        if path.name.lower() == "template.json":
            continue
        try:
            payload = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as error:
            raise CollectionError(f"invalid submission {path.name}: {error}") from error
        listings.append(
            build_raw_listing(
                source_id="community_submissions",
                source_channel="community_submission",
                source_record_id=path.stem,
                title=strip_pii(str(payload.get("title") or "")),
                employer=strip_pii(str(payload.get("employer") or "Community Studio")),
                source_url=str(payload.get("source_url") or ""),
                content_access_basis="community_submission",
                body_text=strip_pii(str(payload.get("snippet") or "")),
                location_hint=f"Vienna {payload.get('vienna_district') or ''}".strip(),
                compensation_raw=strip_pii(str(payload.get("compensation_raw") or "")) or None,
                posted_date_raw=payload.get("posted_date"),
                expires_at=payload.get("expires_at"),
                declared_language="en",
                employment_hint=str(payload.get("employment_type") or ""),
                default_city="Vienna",
                default_district=payload.get("vienna_district"),
                http_status=None,
            )
        )
    return listings


def parse_json_advert_feed(source: dict[str, Any], payload: bytes) -> list[dict[str, Any]]:
    try:
        data = json.loads(payload.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as error:
        raise CollectionError(f"invalid advert JSON feed: {error}") from error
    rows = data if isinstance(data, list) else data.get("items") or []
    listings: list[dict[str, Any]] = []
    for row in rows:
        if not isinstance(row, dict):
            continue
        title = strip_pii(sanitize_text(str(row.get("title") or "")))
        body = strip_pii(sanitize_text(str(row.get("description") or row.get("snippet") or "")))
        link = str(row.get("url") or row.get("link") or "")
        if not title or not link:
            continue
        ok, _ = is_hiring_intent(title, body)
        if not ok:
            continue
        listings.append(
            build_raw_listing(
                source_id=source["source_id"],
                source_channel="small_advert",
                source_record_id=str(row.get("id") or link),
                title=title,
                employer=strip_pii(str(row.get("employer") or f"Independent (via {source['publisher']})")),
                source_url=link,
                content_access_basis="public_api_metadata",
                body_text=body,
                location_hint=str(row.get("location") or ""),
                posted_date_raw=row.get("date") or row.get("published_at"),
                default_city=source.get("default_city"),
                http_status=200,
            )
        )
    return listings


def collect_adverts(
    sources_path: Path = DEFAULT_ADVERTS_SOURCES,
    *,
    fetcher: Fetcher = fetch_bytes,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    registry = json.loads(sources_path.read_text(encoding="utf-8"))
    validate_against_schema(registry, "jobs/schemas/source-registry.schema.json")
    all_listings: list[dict[str, Any]] = []
    source_results: list[dict[str, Any]] = []

    for source in registry["sources"]:
        if not source.get("enabled"):
            continue
        sid = source["source_id"]
        adapter = source["adapter_type"]
        channel = source["channel"]
        try:
            if adapter == "community_submission":
                sub_dir = ROOT / source.get("submissions_dir", "jobs/submissions")
                rows = load_community_submissions(sub_dir)
            elif adapter == "rss_atom":
                raw_rows = fetch_rss_atom(source, fetcher=fetcher, channel="small_advert")
                rows = []
                for item in raw_rows:
                    item["title"] = strip_pii(item["title"])
                    item["body_text"] = strip_pii(item["body_text"])
                    ok, _ = is_hiring_intent(item["title"], item["body_text"])
                    if ok:
                        rows.append(item)
            elif adapter == "json_feed":
                payload = fetcher(source["endpoint_url"])
                rows = parse_json_advert_feed(source, payload)
            else:
                raise CollectionError(f"unsupported advert adapter: {adapter}")
            all_listings.extend(rows)
            source_results.append(
                {
                    "source_id": sid,
                    "channel": channel,
                    "status": "success",
                    "fetched": len(rows),
                }
            )
        except CollectionError as error:
            source_results.append(
                {
                    "source_id": sid,
                    "channel": channel,
                    "status": "failed",
                    "error": str(error)[:200],
                }
            )
    return all_listings, source_results
