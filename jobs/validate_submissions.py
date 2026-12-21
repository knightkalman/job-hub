"""Validate source registries, club directory, takedown list, and job submissions."""

from __future__ import annotations

import json
import sys
from pathlib import Path

from jobs.common import ROOT, CollectionError, canonicalize_url, contains_pii, load_takedown_blocklist
from jobs.filters.domain import evaluate_domain
from jobs.filters.language import evaluate_language
from jobs.filters.location import evaluate_location
from jobs.schema_utils import SchemaValidationError, validate_against_schema

REGISTRY_FILES = (
    "jobs/sources_boards.json",
    "jobs/sources_clubs.json",
    "jobs/sources_adverts.json",
    "jobs/sources_search.json",
)


def validate_submission_file(path: Path, *, allow_example: bool = False) -> list[str]:
    errors: list[str] = []
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as error:
        return [f"{path.name}: invalid JSON ({error})"]

    required = {"title", "employer", "role_category", "source_url", "snippet"}
    missing = required - set(data)
    if missing:
        errors.append(f"{path.name}: missing required fields {sorted(missing)}")
        return errors

    try:
        canon = canonicalize_url(str(data["source_url"]))
    except CollectionError as error:
        errors.append(f"{path.name}: invalid source_url ({error})")
        canon = ""

    if not allow_example:
        blocked_ids, blocked_urls = load_takedown_blocklist()
        if canon in blocked_urls or any(x in canon for x in blocked_ids):
            errors.append(f"{path.name}: URL is on takedown blocklist")

    if contains_pii(str(data.get("snippet") or "")) or contains_pii(str(data.get("title") or "")):
        errors.append(f"{path.name}: contains personal contact details (GDPR violation)")

    lang = evaluate_language(str(data["title"]), str(data.get("snippet") or ""), declared_language="en")
    if not lang.eligible:
        errors.append(f"{path.name}: failed English-only gate ({lang.reason})")

    loc = evaluate_location(
        str(data["title"]),
        str(data.get("snippet") or ""),
        default_city="Vienna",
        default_district=data.get("vienna_district"),
    )
    if not loc.eligible:
        errors.append(f"{path.name}: failed Vienna location gate ({loc.reason})")

    dom = evaluate_domain(str(data["title"]), str(data.get("snippet") or ""))
    if not dom.eligible:
        errors.append(f"{path.name}: failed fitness domain gate ({dom.reason})")

    return errors


def validate_all(root: Path = ROOT) -> list[str]:
    errors: list[str] = []
    for rel in REGISTRY_FILES:
        target = root / rel
        if not target.exists():
            errors.append(f"missing registry file: {rel}")
            continue
        try:
            data = json.loads(target.read_text(encoding="utf-8"))
            validate_against_schema(data, "jobs/schemas/source-registry.schema.json")
            ids = [s["source_id"] for s in data["sources"]]
            if len(ids) != len(set(ids)):
                errors.append(f"{rel}: duplicate source_id entries")
        except (OSError, json.JSONDecodeError, SchemaValidationError) as error:
            errors.append(f"{rel}: {error}")

    clubs_path = root / "public/clubs/clubs.json"
    try:
        clubs_data = json.loads(clubs_path.read_text(encoding="utf-8"))
        validate_against_schema(clubs_data, "clubs/schemas/club-directory.schema.json")
    except (OSError, json.JSONDecodeError, SchemaValidationError) as error:
        errors.append(f"public/clubs/clubs.json: {error}")

    sub_dir = root / "jobs/submissions"
    if sub_dir.exists():
        for path in sorted(sub_dir.glob("*.json")):
            errors.extend(
                validate_submission_file(path, allow_example=(path.name.lower() == "template.json"))
            )
    return errors


def main() -> int:
    errors = validate_all()
    if errors:
        for err in errors:
            print(f"ERROR: {err}", file=sys.stderr)
        return 1
    print("All source registries, club directory, and job submissions are valid.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
