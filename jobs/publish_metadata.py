"""Atomically publish validated, eligible Vienna English fitness jobs to public/jobs/jobs.json."""

from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from jobs.common import ROOT, CollectionError, iso_datetime, load_takedown_blocklist
from jobs.schema_utils import validate_against_schema

CHANNELS = (
    "job_board",
    "club_direct",
    "small_advert",
    "search_engine",
    "community_submission",
)


def project_public_item(item: dict[str, Any]) -> dict[str, Any]:
    validate_against_schema(item, "jobs/schemas/job-item.schema.json")
    return {
        "item_id": item["item_id"],
        "source_id": item["source_id"],
        "source_channel": item["source_channel"],
        "title": item["title"],
        "employer": item["employer"],
        "location_city": item["location_city"],
        "vienna_district": item["vienna_district"],
        "work_mode": item["work_mode"],
        "employment_type": item["employment_type"],
        "language_detected": item["language_detected"],
        "german_requirement": item["german_requirement"],
        "role_category": item["role_category"],
        "tags": item["tags"],
        "compensation_raw": item["compensation_raw"],
        "posted_date": item["posted_date"],
        "posted_date_precision": item["posted_date_precision"],
        "posted_date_raw": item["posted_date_raw"],
        "last_seen_at": item["last_seen_at"],
        "source_url": item["source_url"],
        "alternate_urls": item["alternate_urls"],
        "snippet": item["snippet"],
        "summary": item["summary"],
        "review_state": item["review_state"],
    }


def build_public_feed(
    state: dict[str, Any],
    *,
    takedown_ids: frozenset[str] | set[str] = frozenset(),
    generated_at: datetime | None = None,
) -> dict[str, Any]:
    latest_run = state.get("latest_run")
    if not isinstance(latest_run, dict):
        raise CollectionError("state has no latest_run metadata")
    status = latest_run.get("status")
    if status not in {"success", "partial"}:
        raise CollectionError("only successful or partial runs may update the public feed")
    if latest_run.get("sources_succeeded", 0) < 1:
        raise CollectionError("refusing to publish when zero sources succeeded")

    blocked = {x.lower() for x in takedown_ids}
    items_by_id: dict[str, dict[str, Any]] = {}
    for candidate in state.get("items", []):
        if candidate.get("item_id", "").lower() in blocked:
            continue
        if candidate.get("review_state") in {"rejected", "expired"}:
            continue
        if candidate.get("german_requirement") == "required":
            continue
        public_item = project_public_item(candidate)
        items_by_id[public_item["item_id"]] = public_item

    ordered_items = sorted(
        items_by_id.values(),
        key=lambda x: (
            x.get("posted_date") or "",
            x.get("last_seen_at") or "",
            x["item_id"],
        ),
        reverse=True,
    )

    counts = {ch: 0 for ch in CHANNELS}
    for item in ordered_items:
        counts[item["source_channel"]] = counts.get(item["source_channel"], 0) + 1

    public_source_results = []
    for res in latest_run.get("source_results", []):
        entry: dict[str, Any] = {
            "source_id": res["source_id"],
            "channel": res["channel"],
            "status": res["status"],
        }
        if "fetched" in res and isinstance(res["fetched"], int) and res["fetched"] >= 0:
            entry["fetched"] = res["fetched"]
        if "accepted" in res and isinstance(res["accepted"], int) and res["accepted"] >= 0:
            entry["accepted"] = res["accepted"]
        public_source_results.append(entry)

    has_verified = any(i["review_state"] == "verified" for i in ordered_items)
    feed = {
        "schema_version": 1,
        "publication_status": "verified_roundup" if has_verified else "metadata_roundup",
        "generated_at": iso_datetime(generated_at or datetime.now(timezone.utc)),
        "last_successful_collection": latest_run["started_at"],
        "collection_status": status,
        "sources_succeeded": latest_run["sources_succeeded"],
        "sources_total": latest_run["sources_total"],
        "source_results": public_source_results,
        "channel_counts": counts,
        "items": ordered_items,
    }
    validate_against_schema(feed, "jobs/schemas/public-feed.schema.json")
    return feed


def _feed_semantic_signature(feed: dict[str, Any]) -> dict[str, Any]:
    """Compare feeds ignoring volatile run timestamps and routine last_seen_at bumps."""
    stable_items = [
        {k: v for k, v in item.items() if k != "last_seen_at"}
        for item in feed.get("items", [])
        if isinstance(item, dict)
    ]
    stable_sources = [
        {
            "source_id": src.get("source_id"),
            "channel": src.get("channel"),
            "status": src.get("status"),
            "accepted": src.get("accepted"),
        }
        for src in feed.get("source_results", [])
        if isinstance(src, dict)
    ]
    return {
        "schema_version": feed.get("schema_version"),
        "publication_status": feed.get("publication_status"),
        "collection_status": feed.get("collection_status"),
        "sources_succeeded": feed.get("sources_succeeded"),
        "sources_total": feed.get("sources_total"),
        "channel_counts": feed.get("channel_counts"),
        "source_results": stable_sources,
        "items": stable_items,
    }


def _within_heartbeat(
    existing_feed: dict[str, Any],
    now: datetime,
    heartbeat_hours: float,
) -> bool:
    if heartbeat_hours <= 0:
        return False
    prev_ts = existing_feed.get("last_successful_collection") or existing_feed.get("generated_at")
    if not isinstance(prev_ts, str):
        return False
    try:
        prev_dt = datetime.fromisoformat(prev_ts.replace("Z", "+00:00"))
    except ValueError:
        return False
    age_hours = (now - prev_dt).total_seconds() / 3600.0
    return 0 <= age_hours < heartbeat_hours


def publish(
    *,
    state_path: Path,
    output_path: Path,
    takedown_path: Path | None = None,
    generated_at: datetime | None = None,
    heartbeat_hours: float | None = None,
) -> dict[str, Any]:
    try:
        state = json.loads(state_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as error:
        raise CollectionError(f"could not read state file: {error}") from error
    blocked_ids, _ = load_takedown_blocklist(takedown_path)
    publish_time = generated_at or datetime.now(timezone.utc)
    feed = build_public_feed(state, takedown_ids=blocked_ids, generated_at=publish_time)

    if heartbeat_hours is not None and output_path.exists():
        try:
            existing = json.loads(output_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            existing = None
        if (
            isinstance(existing, dict)
            and _feed_semantic_signature(existing) == _feed_semantic_signature(feed)
            and _within_heartbeat(existing, publish_time, heartbeat_hours)
        ):
            return existing

    output_path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = output_path.with_suffix(output_path.suffix + ".tmp")
    tmp_path.write_text(json.dumps(feed, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    tmp_path.replace(output_path)
    return feed


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--state", type=Path, default=ROOT / ".job-hub-state" / "candidates.json")
    parser.add_argument("--output", type=Path, default=ROOT / "public" / "jobs" / "jobs.json")
    parser.add_argument("--takedown", type=Path, default=ROOT / "jobs" / "takedown_blocklist.json")
    parser.add_argument("--heartbeat-hours", type=float, default=None)
    args = parser.parse_args(argv)
    try:
        feed = publish(
            state_path=args.state,
            output_path=args.output,
            takedown_path=args.takedown,
            heartbeat_hours=args.heartbeat_hours,
        )
    except CollectionError as error:
        print(f"Publication failed: {error}", file=sys.stderr)
        return 1
    print(
        f"Published {len(feed['items'])} Vienna English fitness job(s); "
        f"status={feed['collection_status']} ({feed['sources_succeeded']}/{feed['sources_total']} sources)."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
