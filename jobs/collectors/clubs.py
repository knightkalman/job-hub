"""Channel 2 collector: direct Vienna clubs, boutique studios, ATS feeds, and sports unions."""

from __future__ import annotations

import json
import re
import urllib.parse
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Any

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
    sanitize_text,
)
from jobs.schema_utils import validate_against_schema

DEFAULT_CLUBS_SOURCES = ROOT / "jobs" / "sources_clubs.json"

HIRING_KEYWORD_RE = re.compile(
    r"(hiring|we hire|we're hiring|join our team|career|karriere|job|trainer|coach|instructor|studio host|pilates|yoga|crossfit|wellness|fitness|boulder|kletter|kursleiter|stelle|rezeption|front office|betreuer)",
    re.IGNORECASE,
)
GENERIC_NAV_LABEL_RE = re.compile(
    r"^(?:jobs?|careers?|karriere|jobs?\s*[&+/]\s*karriere|open\s+positions?|stellen(?:angebote)?|"
    r"offene\s+stellen|apply(?:\s+now)?|jetzt\s+bewerben|read\s+more|more\s+info|mehr\s+erfahren|"
    r"view\s+all|impressum|datenschutz|privacy(?:\s+policy)?|contact|kontakt|home|startseite|"
    r"english|deutsch|german|en|de|en\s*/\s*de|de\s*/\s*en|work\s+with\s+us)$",
    re.IGNORECASE,
)
NO_VACANCY_RE = re.compile(
    r"\b(no\s+open\s+positions?|no\s+items\s+found|currently\s+no\s+(?:open\s+)?(?:jobs|positions|vacancies)|"
    r"no\s+jobs\s+to\s+display|no\s+current\s+openings|keine\s+offenen\s+stellen|"
    r"derzeit\s+(?:sind\s+.*?)?(?:keine\s+offenen\s+stellen|alle\s+stellen\s+besetzt))\b",
    re.IGNORECASE,
)
ACTIVE_HIRING_PAGE_RE = re.compile(
    r"\b(we\s+are\s+looking\s+for|we(?:'re|\s+are)\s+hiring|now\s+hiring|"
    r"join\s+our\s+team|seeking\s+(?:a\s+|an\s+)?(?:passionate\s+|certified\s+)?(?:trainer|coach|instructor|teacher)|"
    r"instructor\s+jobs?|trainer\s+jobs?|coach\s+jobs?|apply\s+now|open\s+positions?)\b",
    re.IGNORECASE,
)


def _local(tag: str) -> str:
    return tag.rsplit("}", 1)[-1].lower()


def parse_personio_xml(source: dict[str, Any], payload: bytes) -> list[dict[str, Any]]:
    try:
        root = ET.fromstring(payload)
    except ET.ParseError as error:
        raise CollectionError(f"invalid Personio XML: {error}") from error
    base_url = source["endpoint_url"] or "https://jobs.personio.de/"
    listings: list[dict[str, Any]] = []
    for pos in root.iter():
        if _local(pos.tag) != "position":
            continue
        fields = {_local(c.tag): c for c in pos}
        pid = sanitize_text("".join(fields["id"].itertext())) if "id" in fields else ""
        title = sanitize_text("".join(fields["name"].itertext())) if "name" in fields else ""
        office = sanitize_text("".join(fields["office"].itertext())) if "office" in fields else ""
        schedule = sanitize_text("".join(fields["schedule"].itertext())) if "schedule" in fields else ""
        created = sanitize_text("".join(fields["createdat"].itertext())) if "createdat" in fields else None
        desc_parts = []
        if "jobdescriptions" in fields:
            for dnode in fields["jobdescriptions"].iter():
                if _local(dnode.tag) in {"name", "value"}:
                    desc_parts.append(sanitize_text("".join(dnode.itertext())))
        lang = sanitize_text("".join(fields["language"].itertext())) if "language" in fields else None
        link = urllib.parse.urljoin(base_url, f"/job/{pid}") if pid else base_url
        if not title:
            continue
        listings.append(
            build_raw_listing(
                source_id=source["source_id"],
                source_channel="club_direct",
                source_record_id=pid or link,
                title=title,
                employer=source["publisher"],
                source_url=link,
                content_access_basis="public_ats_feed",
                body_text=" ".join(desc_parts),
                location_hint=office,
                posted_date_raw=created,
                declared_language=lang or None,
                employment_hint=schedule,
                default_city=source.get("default_city"),
                default_district=source.get("default_district"),
                http_status=200,
            )
        )
    return listings


def parse_greenhouse_json(source: dict[str, Any], payload: bytes) -> list[dict[str, Any]]:
    try:
        data = json.loads(payload.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as error:
        raise CollectionError(f"invalid Greenhouse JSON: {error}") from error
    listings: list[dict[str, Any]] = []
    for job in data.get("jobs", []):
        if not isinstance(job, dict):
            continue
        loc = (job.get("location") or {}).get("name") or ""
        link = str(job.get("absolute_url") or "")
        if not link:
            continue
        listings.append(
            build_raw_listing(
                source_id=source["source_id"],
                source_channel="club_direct",
                source_record_id=str(job.get("id") or link),
                title=str(job.get("title") or ""),
                employer=source["publisher"],
                source_url=link,
                content_access_basis="public_ats_feed",
                body_text=str(job.get("content") or ""),
                location_hint=str(loc),
                posted_date_raw=job.get("updated_at"),
                default_city=source.get("default_city"),
                default_district=source.get("default_district"),
                http_status=200,
            )
        )
    return listings


def parse_lever_json(source: dict[str, Any], payload: bytes) -> list[dict[str, Any]]:
    try:
        data = json.loads(payload.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as error:
        raise CollectionError(f"invalid Lever JSON: {error}") from error
    if not isinstance(data, list):
        raise CollectionError("Lever payload must be a JSON array")
    listings: list[dict[str, Any]] = []
    for job in data:
        if not isinstance(job, dict):
            continue
        cats = job.get("categories") or {}
        link = str(job.get("hostedUrl") or "")
        if not link:
            continue
        listings.append(
            build_raw_listing(
                source_id=source["source_id"],
                source_channel="club_direct",
                source_record_id=str(job.get("id") or link),
                title=str(job.get("text") or ""),
                employer=source["publisher"],
                source_url=link,
                content_access_basis="public_ats_feed",
                body_text=str(job.get("descriptionPlain") or job.get("description") or ""),
                location_hint=str(cats.get("location") or ""),
                posted_date_raw=job.get("createdAt"),
                employment_hint=str(cats.get("commitment") or ""),
                default_city=source.get("default_city"),
                default_district=source.get("default_district"),
                http_status=200,
            )
        )
    return listings


def parse_workable_json(source: dict[str, Any], payload: bytes) -> list[dict[str, Any]]:
    try:
        data = json.loads(payload.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as error:
        raise CollectionError(f"invalid Workable JSON: {error}") from error
    listings: list[dict[str, Any]] = []
    for job in data.get("jobs", data.get("results", [])):
        if not isinstance(job, dict):
            continue
        link = str(job.get("url") or job.get("application_url") or "")
        if not link:
            continue
        loc = job.get("location")
        if isinstance(loc, dict):
            loc = " ".join(str(loc.get(k) or "") for k in ("city", "region", "country"))
        listings.append(
            build_raw_listing(
                source_id=source["source_id"],
                source_channel="club_direct",
                source_record_id=str(job.get("shortcode") or job.get("id") or link),
                title=str(job.get("title") or ""),
                employer=source["publisher"],
                source_url=link,
                content_access_basis="public_ats_feed",
                body_text=str(job.get("description") or ""),
                location_hint=str(loc or ""),
                posted_date_raw=job.get("published_on") or job.get("created_at"),
                employment_hint=str(job.get("employment_type") or ""),
                default_city=source.get("default_city"),
                default_district=source.get("default_district"),
                http_status=200,
            )
        )
    return listings


def parse_recruitee_json(source: dict[str, Any], payload: bytes) -> list[dict[str, Any]]:
    try:
        data = json.loads(payload.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as error:
        raise CollectionError(f"invalid Recruitee JSON: {error}") from error
    listings: list[dict[str, Any]] = []
    for job in data.get("offers", []):
        if not isinstance(job, dict):
            continue
        link = str(job.get("careers_url") or "")
        if not link:
            continue
        listings.append(
            build_raw_listing(
                source_id=source["source_id"],
                source_channel="club_direct",
                source_record_id=str(job.get("id") or link),
                title=str(job.get("title") or ""),
                employer=source["publisher"],
                source_url=link,
                content_access_basis="public_ats_feed",
                body_text=f"{job.get('description') or ''} {job.get('requirements') or ''}",
                location_hint=f"{job.get('city') or ''} {job.get('country') or ''}",
                posted_date_raw=job.get("published_at") or job.get("created_at"),
                employment_hint=str(job.get("employment_type_code") or ""),
                default_city=source.get("default_city"),
                default_district=source.get("default_district"),
                http_status=200,
            )
        )
    return listings


def parse_join_or_onlyfy_json(source: dict[str, Any], payload: bytes) -> list[dict[str, Any]]:
    try:
        data = json.loads(payload.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as error:
        raise CollectionError(f"invalid ATS JSON: {error}") from error
    items = data if isinstance(data, list) else data.get("jobs") or data.get("items") or []
    listings: list[dict[str, Any]] = []
    for job in items:
        if not isinstance(job, dict):
            continue
        link = str(job.get("url") or job.get("applyUrl") or job.get("link") or "")
        if not link:
            continue
        listings.append(
            build_raw_listing(
                source_id=source["source_id"],
                source_channel="club_direct",
                source_record_id=str(job.get("id") or link),
                title=str(job.get("title") or job.get("name") or ""),
                employer=source["publisher"],
                source_url=link,
                content_access_basis="public_ats_feed",
                body_text=str(job.get("description") or ""),
                location_hint=str(job.get("location") or job.get("city") or ""),
                posted_date_raw=job.get("publishedAt") or job.get("createdAt"),
                employment_hint=str(job.get("employmentType") or ""),
                default_city=source.get("default_city"),
                default_district=source.get("default_district"),
                http_status=200,
            )
        )
    return listings


def parse_wordpress_json(source: dict[str, Any], payload: bytes) -> list[dict[str, Any]]:
    try:
        posts = json.loads(payload.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as error:
        raise CollectionError(f"invalid WordPress JSON: {error}") from error
    if not isinstance(posts, list):
        raise CollectionError("WordPress posts response must be a JSON array")
    listings: list[dict[str, Any]] = []
    hiring_title_re = re.compile(
        r"(we\s+(?:are\s+)?hir(?:e|ing)|job|career|karriere|trainer\s+gesucht|wanted|join\s+our\s+team|wir\s+suchen|open\s+position)",
        re.IGNORECASE,
    )
    for post in posts:
        if not isinstance(post, dict):
            continue
        title = sanitize_text((post.get("title") or {}).get("rendered") or "")
        link = str(post.get("link") or "")
        content = sanitize_text((post.get("content") or {}).get("rendered") or "")
        if not title or not link:
            continue
        if not hiring_title_re.search(title):
            continue
        listings.append(
            build_raw_listing(
                source_id=source["source_id"],
                source_channel="club_direct",
                source_record_id=str(post.get("id") or link),
                title=title,
                employer=source["publisher"],
                source_url=link,
                content_access_basis="public_career_page_metadata",
                body_text=content,
                posted_date_raw=post.get("date"),
                default_city=source.get("default_city"),
                default_district=source.get("default_district"),
                http_status=200,
            )
        )
    return listings


def parse_jsonld_page(source: dict[str, Any], payload: bytes) -> list[dict[str, Any]]:
    html_text = payload.decode("utf-8", errors="replace")
    page_url = source["endpoint_url"]
    listings: list[dict[str, Any]] = []
    for idx, posting in enumerate(extract_jsonld_job_postings(html_text)):
        org = posting.get("hiringOrganization") or {}
        employer = org.get("name") if isinstance(org, dict) else str(org or source["publisher"])
        listings.append(
            build_raw_listing(
                source_id=source["source_id"],
                source_channel="club_direct",
                source_record_id=str(posting.get("identifier") or f"{page_url}#ld-{idx}"),
                title=str(posting.get("title") or ""),
                employer=str(employer or source["publisher"]),
                source_url=str(posting.get("url") or page_url),
                content_access_basis="public_jsonld_metadata",
                body_text=str(posting.get("description") or ""),
                location_hint=format_jsonld_location(posting.get("jobLocation")),
                compensation_raw=format_jsonld_salary(posting.get("baseSalary")),
                posted_date_raw=posting.get("datePosted"),
                expires_at=parse_iso_date(posting.get("validThrough")),
                employment_hint=str(posting.get("employmentType") or ""),
                default_city=source.get("default_city"),
                default_district=source.get("default_district"),
                http_status=200,
            )
        )
    return listings


def parse_html_career_links(
    source: dict[str, Any],
    payload: bytes,
    *,
    fetcher: Fetcher | None = None,
    robots: RobotsCache | None = None,
    rate_limiter: RateLimiter | None = None,
    max_detail_fetches: int = 10,
) -> list[dict[str, Any]]:
    listings = parse_jsonld_page(source, payload)
    if listings:
        return listings

    html_text = payload.decode("utf-8", errors="replace")
    base_url = source["endpoint_url"]
    base_canon = canonicalize_url(base_url, allowed_domains=source["allowed_domains"])
    link_re = re.compile(source["link_pattern"], re.IGNORECASE) if source.get("link_pattern") else None
    cap = source.get("max_items_per_page", 40)
    detail_budget = min(cap, max_detail_fetches)
    detail_fetched = 0
    seen: set[str] = set()

    for href, label_html in re.findall(
        r'<a[^>]+href=["\']([^"\']+)["\'][^>]*>(.*?)</a>',
        html_text,
        re.DOTALL | re.IGNORECASE,
    ):
        label = sanitize_text(label_html)
        if len(label) < 6 or len(label) > 200 or GENERIC_NAV_LABEL_RE.match(label):
            continue
        if not HIRING_KEYWORD_RE.search(f"{href} {label}"):
            continue
        abs_url = urllib.parse.urljoin(base_url, href)
        if link_re and not link_re.search(abs_url):
            continue
        try:
            canon = canonicalize_url(abs_url, allowed_domains=source["allowed_domains"])
        except CollectionError:
            continue
        if canon in seen or canon == base_canon:
            continue
        seen.add(canon)

        heading_match = re.search(r"<h[1-4][^>]*>(.*?)</h[1-4]>", label_html, re.DOTALL | re.IGNORECASE)
        clean_label = sanitize_text(heading_match.group(1)) if heading_match else label
        title = clean_label or label
        employer = source["publisher"]
        body_text = label
        location_hint = label if heading_match else ""
        compensation_raw = None
        date_match = re.search(r"\b(\d{2}\.\d{2}\.\d{4})\b", label)
        posted_date_raw = date_match.group(1) if date_match else None
        expires_at = None
        employment_hint = label if heading_match else None
        access_basis = "public_career_page_metadata"

        if fetcher is not None and detail_fetched < detail_budget and (robots is None or robots.allowed(canon)):
            detail_fetched += 1
            if rate_limiter is not None:
                rate_limiter.wait(source["source_id"], source.get("rate_limit_rpm"))
            try:
                detail_raw = fetcher(canon, timeout=10, attempts=2)
            except CollectionError as error:
                if error.status_code in {404, 410}:
                    continue
                detail_raw = None
            if detail_raw:
                detail_html = detail_raw.decode("utf-8", errors="replace")
                detail_postings = extract_jsonld_job_postings(detail_html)
                if detail_postings:
                    posting = detail_postings[0]
                    org = posting.get("hiringOrganization") or {}
                    emp = org.get("name") if isinstance(org, dict) else str(org or "")
                    title = str(posting.get("title") or title)
                    employer = str(emp or employer)
                    body_text = str(posting.get("description") or label)
                    location_hint = format_jsonld_location(posting.get("jobLocation")) or location_hint
                    compensation_raw = format_jsonld_salary(posting.get("baseSalary"))
                    posted_date_raw = posting.get("datePosted") or posted_date_raw
                    expires_at = parse_iso_date(posting.get("validThrough"))
                    employment_hint = str(posting.get("employmentType") or "") or employment_hint
                    access_basis = "public_jsonld_metadata"
                else:
                    _, desc, body = extract_html_meta(detail_html)
                    # Strip leading raw URL echoed inside Prescreen/Jobbase meta descriptions
                    clean_desc = re.sub(r"^https?://\S+\s*", "", desc or "").strip()
                    combined_detail = f"{clean_desc} {body}".strip() if clean_desc else body.strip()
                    if combined_detail:
                        body_text = combined_detail

        listings.append(
            build_raw_listing(
                source_id=source["source_id"],
                source_channel="club_direct",
                source_record_id=canon,
                title=title,
                employer=employer,
                source_url=canon,
                content_access_basis=access_basis,
                body_text=body_text,
                location_hint=location_hint,
                compensation_raw=compensation_raw,
                posted_date_raw=posted_date_raw,
                expires_at=expires_at,
                employment_hint=employment_hint,
                default_city=source.get("default_city"),
                default_district=source.get("default_district"),
                http_status=200,
            )
        )
        if len(listings) >= cap:
            break
    return listings


def parse_career_page(source: dict[str, Any], payload: bytes) -> list[dict[str, Any]]:
    """Parse a single-page studio hiring page (when no separate per-job URLs exist)."""
    listings = parse_jsonld_page(source, payload)
    if listings:
        return listings

    html_text = payload.decode("utf-8", errors="replace")
    page_title, desc, body = extract_html_meta(html_text)
    combined = f"{page_title} {desc} {body}".strip()
    if not combined:
        return []
    if NO_VACANCY_RE.search(combined):
        return []
    if not ACTIVE_HIRING_PAGE_RE.search(combined):
        return []

    # Clean brand suffix from HTML <title> (e.g., "Pilates Instructor Jobs in Vienna | Aware Pilates")
    clean_title = re.split(r"\s*[|–—]\s*", page_title)[0].strip() if page_title else ""
    if not clean_title or GENERIC_NAV_LABEL_RE.match(clean_title):
        h1_match = re.search(r"<h1[^>]*>(.*?)</h1>", html_text, re.DOTALL | re.IGNORECASE)
        clean_title = sanitize_text(h1_match.group(1)) if h1_match else source["name"]
    clean_title = clean_title[:300] or source["name"]

    canon = canonicalize_url(source["endpoint_url"], allowed_domains=source["allowed_domains"])
    body_excerpt = f"{desc} {body}".strip() if desc and desc not in body[: len(desc) + 40] else (body or desc)
    return [
        build_raw_listing(
            source_id=source["source_id"],
            source_channel="club_direct",
            source_record_id=canon,
            title=clean_title,
            employer=source["publisher"],
            source_url=canon,
            content_access_basis="public_career_page_metadata",
            body_text=body_excerpt,
            default_city=source.get("default_city"),
            default_district=source.get("default_district"),
            http_status=200,
        )
    ]


def collect_clubs(
    sources_path: Path = DEFAULT_CLUBS_SOURCES,
    *,
    fetcher: Fetcher = fetch_bytes,
    robots: RobotsCache | None = None,
    rate_limiter: RateLimiter | None = None,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    registry = json.loads(sources_path.read_text(encoding="utf-8"))
    validate_against_schema(registry, "jobs/schemas/source-registry.schema.json")
    robots_cache = robots or RobotsCache(fetcher)
    limiter = (
        rate_limiter
        if rate_limiter is not None
        else (RateLimiter(max_wait_seconds=1.5) if fetcher is fetch_bytes else None)
    )

    all_listings: list[dict[str, Any]] = []
    source_results: list[dict[str, Any]] = []
    for source in registry["sources"]:
        if not source.get("enabled"):
            continue
        sid = source["source_id"]
        adapter = source["adapter_type"]
        url = source["endpoint_url"]
        try:
            if adapter in {"html_links", "jsonld_page", "career_page"} and not robots_cache.allowed(url):
                raise CollectionError("blocked by robots.txt", status_code=403)
            if limiter is not None:
                limiter.wait(sid, source.get("rate_limit_rpm"))
            payload = fetcher(url)
            if adapter == "personio_xml":
                rows = parse_personio_xml(source, payload)
            elif adapter == "greenhouse_api":
                rows = parse_greenhouse_json(source, payload)
            elif adapter == "lever_api":
                rows = parse_lever_json(source, payload)
            elif adapter == "workable_api":
                rows = parse_workable_json(source, payload)
            elif adapter == "recruitee_api":
                rows = parse_recruitee_json(source, payload)
            elif adapter in {"join_api", "onlyfy_feed"}:
                rows = parse_join_or_onlyfy_json(source, payload)
            elif adapter == "wordpress_json":
                rows = parse_wordpress_json(source, payload)
            elif adapter == "jsonld_page":
                rows = parse_jsonld_page(source, payload)
            elif adapter == "career_page":
                rows = parse_career_page(source, payload)
            elif adapter == "html_links":
                rows = parse_html_career_links(
                    source,
                    payload,
                    fetcher=fetcher,
                    robots=robots_cache,
                    rate_limiter=limiter,
                )
            else:
                raise CollectionError(f"unsupported club adapter: {adapter}")
            all_listings.extend(rows)
            source_results.append(
                {
                    "source_id": sid,
                    "channel": "club_direct",
                    "status": "success",
                    "fetched": len(rows),
                }
            )
        except CollectionError as error:
            source_results.append(
                {
                    "source_id": sid,
                    "channel": "club_direct",
                    "status": "failed",
                    "error": str(error)[:200],
                }
            )
    return all_listings, source_results
