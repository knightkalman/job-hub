"""JSON Schema Draft 2020-12 helpers for Job Hub Vienna."""

from __future__ import annotations

import json
import urllib.parse
from datetime import datetime
from functools import lru_cache
from pathlib import Path
from typing import Any

import jsonschema

ROOT = Path(__file__).resolve().parent.parent


class SchemaValidationError(ValueError):
    """Raised when a document fails Job Hub Vienna schema validation."""


def _build_format_checker() -> jsonschema.FormatChecker:
    checker = jsonschema.FormatChecker()

    @checker.checks("date-time", ValueError)
    def _check_datetime(value: object) -> bool:
        if not isinstance(value, str):
            return True
        if "T" not in value and "t" not in value:
            return False
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
        return parsed.tzinfo is not None

    @checker.checks("uri")
    def _check_uri(value: object) -> bool:
        if not isinstance(value, str):
            return True
        if any(ch.isspace() for ch in value):
            return False
        parts = urllib.parse.urlsplit(value)
        return bool(parts.scheme and (parts.netloc or parts.path))

    return checker


FORMAT_CHECKER = _build_format_checker()


@lru_cache(maxsize=16)
def load_schema(relative_path: str) -> dict[str, Any]:
    path = ROOT / relative_path
    try:
        schema = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as error:
        raise SchemaValidationError(f"could not load schema {relative_path}: {error}") from error
    jsonschema.Draft202012Validator.check_schema(schema)
    return schema


def validate_against_schema(payload: Any, relative_path: str) -> None:
    schema = load_schema(relative_path)
    validator = jsonschema.Draft202012Validator(
        schema, format_checker=FORMAT_CHECKER
    )
    errors = sorted(validator.iter_errors(payload), key=lambda err: list(err.path))
    if errors:
        first = errors[0]
        location = ".".join(str(part) for part in first.path) or "<root>"
        raise SchemaValidationError(
            f"schema {relative_path} failed at {location}: {first.message}"
        )
