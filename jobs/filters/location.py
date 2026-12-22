"""Gate B: strict Vienna, Austria (1010-1230) location and disambiguation filter."""

from __future__ import annotations

import re
from dataclasses import dataclass

VIENNA_DISTRICTS: tuple[tuple[str, str], ...] = (
    ("1010", "innere stadt"),
    ("1020", "leopoldstadt"),
    ("1030", "landstraße"),
    ("1030", "landstrasse"),
    ("1040", "wieden"),
    ("1050", "margareten"),
    ("1060", "mariahilf"),
    ("1070", "neubau"),
    ("1080", "josefstadt"),
    ("1090", "alsergrund"),
    ("1100", "favoriten"),
    ("1110", "simmering"),
    ("1120", "meidling"),
    ("1130", "hietzing"),
    ("1140", "penzing"),
    ("1150", "rudolfsheim-fünfhaus"),
    ("1150", "rudolfsheim"),
    ("1160", "ottakring"),
    ("1170", "hernals"),
    ("1180", "währing"),
    ("1180", "wahring"),
    ("1190", "döbling"),
    ("1190", "dobling"),
    ("1200", "brigittenau"),
    ("1210", "floridsdorf"),
    ("1220", "donaustadt"),
    ("1230", "liesing"),
)

US_VIENNA_RE = re.compile(
    r"\b(vienna,\s*(?:va|virginia|wv|west\s+virginia|oh|ohio|ga|georgia|il|illinois|me|maine|sd|md)\b|"
    r"vienna\s+virginia|fairfax\s+county|22180|22181|22182|tysons\s+corner)\b",
    re.IGNORECASE,
)

OTHER_AUSTRIAN_CITIES_RE = re.compile(
    r"\b(graz|salzburg|innsbruck|linz|klagenfurt|bregenz|st\.\s*pölten|sankt\s+pölten|wels|villach|steyr|dornbirn)\b",
    re.IGNORECASE,
)

VIENNA_WORD_RE = re.compile(r"\b(vienna|wien)\b", re.IGNORECASE)
DISTRICT_CODE_PATTERN = r"1(?:0[1-9]|1[0-9]|2[0-3])0"
DISTRICT_CODE_RE = re.compile(rf"\b({DISTRICT_CODE_PATTERN})\b")
CONTEXTUAL_POSTAL_RE = re.compile(
    rf"(?:"
    rf"(?:A-|AT-)({DISTRICT_CODE_PATTERN})\b|"
    rf"\b({DISTRICT_CODE_PATTERN})\s*,?\s*(?:vienna|wien)\b|"
    rf"\b(?:vienna|wien)\s*[-,/]?\s*({DISTRICT_CODE_PATTERN})\b|"
    rf"\b(?:district|bezirk|plz|postal\s*code|zip)\s*:?\s*({DISTRICT_CODE_PATTERN})\b"
    rf")",
    re.IGNORECASE,
)
NON_POSTAL_BEFORE_RE = re.compile(r"(?:€|eur|usd|chf|\$|salary|pay|from|ab|min\.?|max\.?|approx\.?|ca\.?|over|up\s+to)\s*$", re.IGNORECASE)
NON_POSTAL_AFTER_RE = re.compile(
    r"^\s*(?:€|eur|usd|chf|\$|kcal|cal|m²|m2|sqm|km|kg|lbs?|cm|mm|hours?|hrs?|members?|clients?|per\b|/|gross|brutto|netto|monthly|month|year|p\.?a\.?)",
    re.IGNORECASE,
)
REMOTE_ONLY_RE = re.compile(r"\b(100%\s*remote|fully\s+remote|remote\s+only|remote\s+global|worldwide\s+remote)\b", re.IGNORECASE)


@dataclass(frozen=True)
class LocationResult:
    eligible: bool
    vienna_district: str | None
    work_mode: str
    reason: str


def _first_non_currency_postal(text: str) -> str | None:
    for match in DISTRICT_CODE_RE.finditer(text or ""):
        before = text[max(0, match.start() - 24):match.start()]
        after = text[match.end():match.end() + 24]
        if NON_POSTAL_BEFORE_RE.search(before) or NON_POSTAL_AFTER_RE.search(after):
            continue
        return match.group(1)
    return None


def _extract_district(
    title: str,
    body_text: str = "",
    *,
    location_hint: str = "",
    has_vienna_word: bool = False,
) -> str | None:
    # 1. Explicit postal code in dedicated location field (skip currency/metric values)
    hint_code = _first_non_currency_postal(location_hint)
    if hint_code:
        return hint_code

    # 2. Contextual Vienna postal code anywhere in location_hint / title / body
    combined = f"{location_hint}\n{title}\n{body_text}"
    ctx_match = CONTEXTUAL_POSTAL_RE.search(combined)
    if ctx_match:
        for grp in ctx_match.groups():
            if grp:
                return grp

    # 3. Named Vienna district (e.g., "Neubau", "Mariahilf", "Innere Stadt")
    low = combined.casefold()
    for code, name in VIENNA_DISTRICTS:
        if re.search(rf"\b{re.escape(name)}\b", low):
            return code

    # 4. Standalone 1010-1230 only when Vienna/Wien is already confirmed and not a salary/metric
    if has_vienna_word:
        return _first_non_currency_postal(f"{title}\n{body_text}")
    return None


def _detect_work_mode(text: str) -> str:
    low = text.casefold()
    if re.search(r"\b(outdoor|park\s+training|donauinsel|prater\s+park|stadtpark)\b", low):
        return "outdoor_vienna"
    if re.search(r"\b(mobile\s+trainer|in-home|at\s+clients'?\s+homes|client\s+homes)\b", low):
        return "mobile_client_home"
    if re.search(r"\bhybrid\b", low):
        return "hybrid"
    if re.search(r"\b(on[- ]site|in[- ]studio|in\s+person|studio\s+in|club\s+in|gym\s+in|location:\s*vienna)\b", low):
        return "on_site"
    return "unknown"


def evaluate_location(
    title: str,
    body_text: str = "",
    *,
    location_hint: str = "",
    default_city: str | None = None,
    default_district: str | None = None,
) -> LocationResult:
    """Ensure the job is genuinely located in Vienna, Austria."""
    combined = f"{title}\n{location_hint}\n{body_text}".strip()
    if not combined:
        return LocationResult(False, None, "unknown", "empty_location")

    if US_VIENNA_RE.search(combined):
        return LocationResult(False, None, "unknown", "us_vienna_rejected")

    has_vienna_word = bool(VIENNA_WORD_RE.search(combined))
    district = _extract_district(
        title,
        body_text,
        location_hint=location_hint,
        has_vienna_word=has_vienna_word,
    )
    has_vienna = has_vienna_word or district is not None
    has_other_at = bool(OTHER_AUSTRIAN_CITIES_RE.search(f"{location_hint} {title}"))

    if has_other_at and not has_vienna:
        return LocationResult(False, None, "unknown", "other_austrian_city_only")

    if not has_vienna:
        if default_city and default_city.lower() == "vienna":
            if REMOTE_ONLY_RE.search(combined):
                return LocationResult(False, None, "unknown", "remote_only_rejected")
            resolved_district = district or default_district
            return LocationResult(True, resolved_district, _detect_work_mode(combined), "source_default_vienna")
        return LocationResult(False, None, "unknown", "no_vienna_match")

    if REMOTE_ONLY_RE.search(f"{title} {location_hint}") and not re.search(r"\b(hybrid|on[- ]site|1\d\d0)\b", combined, re.I):
        return LocationResult(False, None, "unknown", "remote_only_rejected")

    resolved_district = district or default_district
    return LocationResult(True, resolved_district, _detect_work_mode(combined), "vienna_verified")
