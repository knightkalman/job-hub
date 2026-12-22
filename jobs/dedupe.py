"""Cross-source deduplication, canonical URL priority, expiry & takedown engine."""

from __future__ import annotations

import hashlib
import re
from datetime import date, datetime, timedelta
from typing import Any, Iterable

from jobs.common import iso_datetime

CHANNEL_PRIORITY: dict[str, int] = {
    "club_direct": 5,
    "community_submission": 4,
    "job_board": 3,
    "small_advert": 2,
    "search_engine": 1,
}

NOISE_RE = re.compile(
    r"(\(\s*[mwfd]\s*/\s*[mwfd]\s*/\s*[mwfd]\s*\)|\b(?:all\s+genders?|m/w/d|f/m/d|w/m/d|"
    r"english[- ]speaking|english|vienna|wien|austria|österreich|"
    r"full[- ]?time|part[- ]?time|vollzeit|teilzeit|remote|hybrid|wanted|needed|hiring)\b)",
    re.IGNORECASE,
)
NON_ALNUM_RE = re.compile(r"[^a-z0-9]+")


def _norm_token(value: str) -> str:
    cleaned = NOISE_RE.sub(" ", (value or "").casefold())
    cleaned = NON_ALNUM_RE.sub(" ", cleaned)
    return " ".join(cleaned.split())


def compute_dedupe_fingerprint(
    employer: str, title: str, vienna_district: str | None = None
) -> str:
    emp = _norm_token(employer)
    role = _norm_token(title)
    loc = vienna_district or "vienna"
    key = f"{emp}|{role}|{loc}"
    return hashlib.sha256(key.encode("utf-8")).hexdigest()


def _parse_iso_dt(value: str) -> datetime:
    return datetime.fromisoformat(value.replace("Z", "+00:00"))


def _channel_rank(item: dict[str, Any]) -> int:
    return CHANNEL_PRIORITY.get(item.get("source_channel", ""), 0)


def _is_alive(item: dict[str, Any], today: date) -> bool:
    http_status = (item.get("verification_signals") or {}).get("http_status")
    if http_status in {404, 410}:
        return False
    if item.get("expires_at"):
        try:
            if date.fromisoformat(item["expires_at"]) < today:
                return False
        except ValueError:
            pass
    return item.get("review_state") != "expired"


def _merge_two(
    primary: dict[str, Any],
    secondary: dict[str, Any],
    now_iso: str,
    *,
    today: date,
    fresh_item: dict[str, Any] | None = None,
) -> dict[str, Any]:
    merged = dict(primary)
    # Keep earliest first_seen_at and latest last_seen_at.
    first_seen = min(
        primary.get("first_seen_at") or now_iso,
        secondary.get("first_seen_at") or now_iso,
    )
    last_seen = max(
        primary.get("last_seen_at") or now_iso,
        secondary.get("last_seen_at") or now_iso,
    )
    merged["first_seen_at"] = first_seen
    merged["last_seen_at"] = last_seen
    merged["last_updated"] = now_iso

    # Backfill missing optional metadata from the secondary copy.
    for field in (
        "vienna_district",
        "compensation_raw",
        "posted_date",
        "posted_date_raw",
        "expires_at",
        "snippet",
        "summary",
    ):
        if not merged.get(field) and secondary.get(field):
            merged[field] = secondary[field]
            if field == "posted_date":
                merged["posted_date_precision"] = secondary.get("posted_date_precision", "day")
    if merged.get("employment_type") == "unknown" and secondary.get("employment_type") not in {None, "unknown"}:
        merged["employment_type"] = secondary["employment_type"]
    if merged.get("work_mode") == "unknown" and secondary.get("work_mode") not in {None, "unknown"}:
        merged["work_mode"] = secondary["work_mode"]

    # Upgrade german_requirement if either copy gives a clearer passing answer.
    if merged.get("german_requirement") == "unknown" and secondary.get("german_requirement") in {"none", "optional"}:
        merged["german_requirement"] = secondary["german_requirement"]

    merged["tags"] = sorted(set(merged.get("tags", [])) | set(secondary.get("tags", [])))[:20]

    # Track alternate URLs (deduplicated, excluding the chosen canonical URL).
    alt_map: dict[str, dict[str, str]] = {}
    for entry in list(primary.get("alternate_urls", [])) + list(secondary.get("alternate_urls", [])):
        if entry["url"] != merged["source_url"]:
            alt_map[entry["url"]] = entry
    if secondary["source_url"] != merged["source_url"]:
        alt_map[secondary["source_url"]] = {
            "source_channel": secondary["source_channel"],
            "source_id": secondary["source_id"],
            "url": secondary["source_url"],
        }
    merged["alternate_urls"] = list(alt_map.values())[:15]

    # Preserve editorial decisions carefully; allow freshly re-seen expired listings to reactivate.
    p_state = primary.get("review_state")
    s_state = secondary.get("review_state")
    if p_state == "rejected" or s_state == "rejected":
        merged["review_state"] = "rejected"
    elif p_state == "verified" or s_state == "verified":
        merged["review_state"] = "verified"
    elif p_state == "needs_review" or s_state == "needs_review":
        merged["review_state"] = "needs_review"
    elif fresh_item is not None and _is_alive(fresh_item, today):
        merged["review_state"] = fresh_item.get("review_state", "candidate")
    return merged


def merge_and_expire(
    existing_items: Iterable[dict[str, Any]],
    new_items: Iterable[dict[str, Any]],
    *,
    now: datetime,
    takedown_ids: frozenset[str] | set[str] = frozenset(),
    expiry_days: int = 30,
    retain_expired_days: int = 60,
) -> list[dict[str, Any]]:
    """Deduplicate across channels, enforce takedowns, expire stale roles, and prune old state."""
    now_iso = iso_datetime(now)
    today = now.date()
    blocked = {x.lower() for x in takedown_ids}

    by_url_id: dict[str, dict[str, Any]] = {}
    by_fingerprint: dict[str, str] = {}

    def _repoint_fingerprints(old_id: str, new_id: str) -> None:
        for key, val in list(by_fingerprint.items()):
            if val == old_id:
                by_fingerprint[key] = new_id

    def _insert(candidate: dict[str, Any], *, is_fresh: bool) -> None:
        item_id = candidate["item_id"]
        if item_id.lower() in blocked:
            return
        fp = candidate["dedupe_fingerprint"]

        match_id = item_id if item_id in by_url_id else by_fingerprint.get(fp)
        if match_id is None:
            by_url_id[item_id] = dict(candidate)
            by_fingerprint[fp] = item_id
            return

        current = by_url_id[match_id]
        cand_rank = _channel_rank(candidate)
        curr_rank = _channel_rank(current)
        # Prefer higher-priority channel; on ties, prefer the fresh record so updates propagate.
        prefer_candidate = cand_rank > curr_rank or (is_fresh and cand_rank == curr_rank)
        if prefer_candidate:
            merged = _merge_two(
                candidate,
                current,
                now_iso,
                today=today,
                fresh_item=candidate if is_fresh else None,
            )
            if match_id != merged["item_id"]:
                del by_url_id[match_id]
                _repoint_fingerprints(match_id, merged["item_id"])
            by_url_id[merged["item_id"]] = merged
            by_fingerprint[fp] = merged["item_id"]
        else:
            merged = _merge_two(
                current,
                candidate,
                now_iso,
                today=today,
                fresh_item=candidate if is_fresh else None,
            )
            by_url_id[match_id] = merged
            by_fingerprint[fp] = match_id

    for item in existing_items:
        _insert(item, is_fresh=False)
    for item in new_items:
        _insert(item, is_fresh=True)

    result: list[dict[str, Any]] = []
    unseen_cutoff = now - timedelta(days=expiry_days)
    prune_cutoff = now - timedelta(days=retain_expired_days)

    for item in by_url_id.values():
        last_seen_dt = _parse_iso_dt(item["last_seen_at"])
        http_status = (item.get("verification_signals") or {}).get("http_status")
        expired = item.get("review_state") == "expired"

        if http_status in {404, 410}:
            expired = True
        if item.get("expires_at"):
            try:
                if date.fromisoformat(item["expires_at"]) < today:
                    expired = True
            except ValueError:
                pass
        if last_seen_dt < unseen_cutoff:
            expired = True

        if expired:
            if last_seen_dt < prune_cutoff:
                continue
            item = dict(item)
            item["review_state"] = "expired"
            item["last_updated"] = now_iso

        result.append(item)

    result.sort(
        key=lambda x: (
            x.get("posted_date") or "",
            x.get("last_seen_at") or "",
            x["item_id"],
        ),
        reverse=True,
    )
    return result
