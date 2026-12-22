"""Unified Job Hub Vienna pipeline orchestrator (collect -> filter -> dedupe -> enrich -> publish)."""

from __future__ import annotations

import argparse
import json
import os
import sys
from datetime import datetime
from pathlib import Path
from typing import Any, Mapping

from jobs.collectors.adverts import collect_adverts
from jobs.collectors.clubs import collect_clubs
from jobs.collectors.job_boards import collect_job_boards
from jobs.collectors.search_discovery import collect_search_discovery
from jobs.common import (
    ROOT,
    CollectionError,
    canonicalize_url,
    iso_datetime,
    load_takedown_blocklist,
    parse_posted_date,
    stable_id,
    strip_pii,
    utc_now,
)
from jobs.dedupe import compute_dedupe_fingerprint, merge_and_expire
from jobs.enricher import append_audit_jsonl, enrich_candidates, resolve_api_key
from jobs.filters.domain import evaluate_domain
from jobs.filters.language import evaluate_language
from jobs.filters.location import evaluate_location
from jobs.publish_metadata import publish
from jobs.schema_utils import SchemaValidationError, validate_against_schema


def load_state(path: Path) -> dict[str, Any]:
    if not path.exists():
        return {"state_version": 1, "latest_run": None, "items": []}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as error:
        raise CollectionError(f"could not read prior state: {error}") from error
    if data.get("state_version") != 1 or not isinstance(data.get("items"), list):
        raise CollectionError("prior state has invalid shape")
    return data


def filter_raw_listing(
    raw: dict[str, Any],
    *,
    now: datetime,
    run_id: str,
    takedown_ids: set[str],
    takedown_urls: set[str],
    allow_german_without_requirement: bool = True,
) -> tuple[dict[str, Any] | None, str]:
    """Pass a raw listing through URL, takedown, PII, Language, Vienna, and Fitness gates."""
    try:
        canon_url = canonicalize_url(raw["source_url"])
    except CollectionError as error:
        return None, f"url:{error}"

    item_id = stable_id(canon_url)
    if item_id in takedown_ids or canon_url in takedown_urls:
        return None, "takedown_blocked"

    title = strip_pii(raw.get("title") or "")
    body = strip_pii(raw.get("body_text") or "")
    employer = strip_pii(raw.get("employer") or raw["source_id"])[:200]
    if not title:
        return None, "empty_title"

    lang = evaluate_language(
        title,
        body,
        declared_language=raw.get("declared_language"),
        allow_german_without_requirement=allow_german_without_requirement,
    )
    if not lang.eligible:
        return None, f"language:{lang.reason}"

    loc = evaluate_location(
        title,
        body,
        location_hint=raw.get("location_hint") or "",
        default_city=raw.get("default_city"),
        default_district=raw.get("default_district"),
    )
    if not loc.eligible:
        return None, f"location:{loc.reason}"

    dom = evaluate_domain(
        title,
        body,
        employment_hint=raw.get("employment_hint") or "",
        compensation_hint=strip_pii(raw.get("compensation_raw")) or None,
    )
    if not dom.eligible:
        return None, f"domain:{dom.reason}"

    posted_date, precision, posted_raw = parse_posted_date(raw.get("posted_date_raw"), now=now)
    now_iso = iso_datetime(now)
    snippet_source = body if body and body != title else ""
    snippet = (snippet_source[:497] + "...") if len(snippet_source) > 500 else (snippet_source or None)

    tags = sorted(set(lang.tags) | set(dom.tags))[:20]
    candidate: dict[str, Any] = {
        "schema_version": 1,
        "item_id": item_id,
        "dedupe_fingerprint": compute_dedupe_fingerprint(employer, title, loc.vienna_district),
        "source_id": raw["source_id"],
        "source_channel": raw["source_channel"],
        "source_record_id": str(raw["source_record_id"])[:200],
        "title": title[:300],
        "employer": employer or raw["source_id"],
        "location_city": "Vienna",
        "vienna_district": loc.vienna_district,
        "work_mode": loc.work_mode,
        "employment_type": dom.employment_type,
        "language_detected": lang.language_detected,
        "language_confidence": round(lang.confidence, 3),
        "german_requirement": lang.german_requirement,
        "role_category": dom.role_category,
        "tags": tags,
        "compensation_raw": dom.compensation_raw[:160] if dom.compensation_raw else None,
        "posted_date": posted_date,
        "posted_date_precision": precision,
        "posted_date_raw": posted_raw,
        "first_seen_at": now_iso,
        "last_seen_at": now_iso,
        "expires_at": raw.get("expires_at"),
        "source_url": canon_url,
        "alternate_urls": [],
        "content_access_basis": raw["content_access_basis"],
        "snippet": snippet,
        "summary": None,
        "verification_signals": {
            "english_gate": "pass",
            "vienna_gate": "pass",
            "domain_gate": "pass",
            "german_clause_check": lang.german_clause_check,
            "http_status": raw.get("http_status"),
        },
        "review_state": "candidate",
        "run_id": run_id,
        "last_updated": now_iso,
    }
    try:
        validate_against_schema(candidate, "jobs/schemas/job-item.schema.json")
    except SchemaValidationError as error:
        return None, f"schema:{error}"
    return candidate, "accepted"


def write_step_summary(run: dict[str, Any], rejections: dict[str, int]) -> None:
    lines = [
        "## Job Hub Vienna — Collection Summary",
        "",
        f"- Run: `{run['run_id']}`",
        f"- Mode: `{run['mode']}`",
        f"- Started (UTC): `{run['started_at']}`",
        f"- Status: **{run['status']}**",
        f"- Sources: {run['sources_succeeded']}/{run['sources_total']} active succeeded",
        f"- Active items retained: {run['active_items']}",
        "",
        "| Source | Channel | Status | Fetched | Accepted |",
        "| --- | --- | --- | ---: | ---: |",
    ]
    for src in run["source_results"]:
        lines.append(
            f"| `{src['source_id']}` | `{src['channel']}` | {src['status']} | "
            f"{src.get('fetched', '—')} | {src.get('accepted', '—')} |"
        )
    if rejections:
        lines.extend(["", "Filter rejection breakdown:"])
        for reason, count in sorted(rejections.items(), key=lambda kv: (-kv[1], kv[0]))[:12]:
            lines.append(f"- `{reason}`: {count}")
    if run.get("enrichment"):
        lines.append("")
        lines.append(f"Enrichment: `{run['enrichment']}`")

    text = "\n".join(lines) + "\n"
    summary_path = os.environ.get("GITHUB_STEP_SUMMARY")
    if summary_path:
        with open(summary_path, "a", encoding="utf-8") as fh:
            fh.write(text)
    else:
        print(text)


MODE_CHANNELS: dict[str, set[str]] = {
    "core": {"job_board", "club_direct", "small_advert", "community_submission"},
    "search": {"search_engine"},
    "all": {"job_board", "club_direct", "small_advert", "community_submission", "search_engine"},
}


def _merge_source_results(
    prior_results: list[dict[str, Any]],
    current_results: list[dict[str, Any]],
    *,
    mode: str,
) -> list[dict[str, Any]]:
    """Preserve prior source statuses from other modes while refreshing the current mode's channels."""
    replaced_channels = MODE_CHANNELS.get(mode, set())
    merged: dict[str, dict[str, Any]] = {}
    order: list[str] = []
    for entry in prior_results:
        sid = entry.get("source_id")
        if isinstance(sid, str) and entry.get("channel") not in replaced_channels:
            merged[sid] = dict(entry)
            if sid not in order:
                order.append(sid)
    for entry in current_results:
        sid = entry.get("source_id")
        if isinstance(sid, str):
            merged[sid] = dict(entry)
            if sid not in order:
                order.append(sid)
    return [merged[sid] for sid in order]


def run_pipeline(
    *,
    mode: str,
    state_path: Path,
    output_path: Path,
    run_id: str,
    do_enrich: bool = False,
    do_publish: bool = False,
    english_only: bool = False,
    heartbeat_hours: float | None = None,
    max_enrich: int = 25,
    audit_path: Path | None = None,
    takedown_path: Path | None = None,
    now: datetime | None = None,
    env: Mapping[str, str] | None = None,
    collectors: dict[str, Any] | None = None,
) -> tuple[dict[str, Any], dict[str, Any] | None]:
    run_time = now or utc_now()
    runtime_env = os.environ if env is None else env
    state = load_state(state_path)
    takedown_ids, takedown_urls = load_takedown_blocklist(takedown_path)

    raw_listings: list[dict[str, Any]] = []
    source_results: list[dict[str, Any]] = []

    if collectors is not None:
        for name, fn in collectors.items():
            rows, res = fn()
            raw_listings.extend(rows)
            source_results.extend(res)
    else:
        if mode in {"all", "core"}:
            rows, res = collect_job_boards(now=run_time, env=runtime_env)
            raw_listings.extend(rows)
            source_results.extend(res)
            rows, res = collect_clubs()
            raw_listings.extend(rows)
            source_results.extend(res)
            rows, res = collect_adverts()
            raw_listings.extend(rows)
            source_results.extend(res)
        if mode in {"all", "search"}:
            rows, res = collect_search_discovery(now=run_time, env=runtime_env)
            raw_listings.extend(rows)
            source_results.extend(res)

    accepted_by_source: dict[str, int] = {}
    rejections: dict[str, int] = {}
    new_candidates: list[dict[str, Any]] = []

    for raw in raw_listings:
        candidate, outcome = filter_raw_listing(
            raw,
            now=run_time,
            run_id=run_id,
            takedown_ids=takedown_ids,
            takedown_urls=takedown_urls,
            allow_german_without_requirement=not english_only,
        )
        if candidate is None:
            rejections[outcome] = rejections.get(outcome, 0) + 1
            continue
        new_candidates.append(candidate)
        sid = candidate["source_id"]
        accepted_by_source[sid] = accepted_by_source.get(sid, 0) + 1

    for src in source_results:
        if src["status"] == "success":
            src["accepted"] = accepted_by_source.get(src["source_id"], 0)

    merged_items = merge_and_expire(
        state["items"],
        new_candidates,
        now=run_time,
        takedown_ids=takedown_ids,
    )

    enrich_stats = None
    if do_enrich:
        api_key = resolve_api_key(runtime_env)
        merged_items, audit_entries, enrich_stats = enrich_candidates(
            merged_items,
            api_key=api_key,
            run_id=run_id,
            model=runtime_env.get("ANTIGRAVITY_MODEL"),
            max_items=max_enrich,
        )
        if audit_path and audit_entries:
            append_audit_jsonl(audit_path, audit_entries)

    attempted = [s for s in source_results if s["status"] in {"success", "failed"}]
    succeeded = [s for s in attempted if s["status"] == "success"]
    remote_attempted = [s for s in attempted if s.get("channel") != "community_submission"]
    remote_succeeded = [s for s in remote_attempted if s["status"] == "success"]

    if not attempted:
        status = "skipped_unconfigured"
    elif len(succeeded) == 0 or (remote_attempted and len(remote_succeeded) == 0):
        status = "failed"
    elif len(succeeded) < len(attempted):
        status = "partial"
    else:
        status = "success"

    prior_run = state.get("latest_run") if isinstance(state.get("latest_run"), dict) else None
    prior_source_results = (
        prior_run.get("source_results", [])
        if prior_run and isinstance(prior_run.get("source_results"), list)
        else []
    )
    merged_source_results = (
        _merge_source_results(prior_source_results, source_results, mode=mode)
        if mode != "all" and prior_source_results
        else source_results
    )
    merged_attempted = [s for s in merged_source_results if s["status"] in {"success", "failed"}]
    merged_succeeded = [s for s in merged_attempted if s["status"] == "success"]

    active_count = sum(1 for i in merged_items if i["review_state"] not in {"rejected", "expired"})
    latest_run = {
        "run_id": run_id,
        "mode": mode,
        "started_at": iso_datetime(run_time),
        "status": status,
        "sources_succeeded": len(merged_succeeded) if status != "failed" else len(succeeded),
        "sources_total": len(merged_attempted) if status != "failed" else len(attempted),
        "source_results": merged_source_results if status != "failed" else source_results,
        "active_items": active_count,
        "enrichment": enrich_stats,
    }
    new_state = {
        "state_version": 1,
        "latest_run": latest_run,
        "items": merged_items,
    }
    state_path.parent.mkdir(parents=True, exist_ok=True)
    state_path.write_text(json.dumps(new_state, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    write_step_summary(latest_run, rejections)

    published_feed = None
    if do_publish and status in {"success", "partial"}:
        published_feed = publish(
            state_path=state_path,
            output_path=output_path,
            takedown_path=takedown_path,
            generated_at=run_time,
            heartbeat_hours=heartbeat_hours,
        )
    return new_state, published_feed


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--mode", choices=("all", "core", "search"), default="core")
    parser.add_argument("--state", type=Path, default=ROOT / ".job-hub-state" / "candidates.json")
    parser.add_argument("--output", type=Path, default=ROOT / "public" / "jobs" / "jobs.json")
    parser.add_argument("--audit", type=Path, default=ROOT / "jobs" / "private-audit.jsonl")
    parser.add_argument("--run-id", default=os.environ.get("GITHUB_RUN_ID", "local"))
    parser.add_argument("--enrich", action="store_true")
    parser.add_argument("--publish", action="store_true")
    parser.add_argument(
        "--english-only",
        action="store_true",
        help="Reject German-written postings even when no mandatory German requirement is stated.",
    )
    parser.add_argument(
        "--heartbeat-hours",
        type=float,
        default=None,
        help="Skip rewriting output when listings and status are unchanged and last publish is newer than N hours.",
    )
    parser.add_argument("--max-enrich", type=int, default=25)
    args = parser.parse_args(argv)

    try:
        new_state, _ = run_pipeline(
            mode=args.mode,
            state_path=args.state,
            output_path=args.output,
            audit_path=args.audit,
            run_id=args.run_id,
            do_enrich=args.enrich,
            do_publish=args.publish,
            english_only=args.english_only,
            heartbeat_hours=args.heartbeat_hours,
            max_enrich=args.max_enrich,
        )
    except CollectionError as error:
        print(f"Pipeline error: {error}", file=sys.stderr)
        return 2

    status = new_state["latest_run"]["status"]
    if status == "failed":
        print("All active configured sources failed; public feed preserved.", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
