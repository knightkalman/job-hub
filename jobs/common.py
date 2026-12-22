"""Shared HTTP, URL canonicalization, date parsing, robots, and PII utilities."""

from __future__ import annotations

import gzip
import hashlib
import html
import json
import re
import time
import urllib.error
import urllib.parse
import urllib.request
import urllib.robotparser
import zlib
from datetime import date, datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from pathlib import Path
from typing import Any, Callable, Sequence

ROOT = Path(__file__).resolve().parent.parent
MAX_RESPONSE_BYTES = 5_000_000
USER_AGENT = (
    "JobHubVienna/1.0 "
    "(https://github.com/knightkalman/job-hub; compliant metadata aggregator)"
)

TRACKING_QUERY_KEYS = {
    "fbclid",
    "gclid",
    "mc_cid",
    "mc_eid",
    "ref",
    "source",
    "trk",
    "igshid",
    "yclid",
}

EMAIL_RE = re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")
CHAT_LINK_RE = re.compile(
    r"(?:https?://)?(?:wa\.me|api\.whatsapp\.com|t\.me|telegram\.me)/[^\s,;)>]+",
    re.IGNORECASE,
)
AT_PHONE_RE = re.compile(
    r"(?<!\w)(?:(?:\+|00)43[\s./-]*\(?(?:0)?\)?[\s./-]*(?:\d[\s./-]*){6,12}|"
    r"0(?:650|660|664|670|676|677|678|680|681|686|688|699)[\s./-]*(?:\d[\s./-]*){6,9}|"
    r"(?!01[./-](?:0[1-9]|1[0-2])[./-](?:19|20)\d{2}(?!\d))(?:\(01\)|01)[\s/-]+(?:\d[\s/-]*){6,9})(?!\w)"
)
GENERIC_INTL_PHONE_RE = re.compile(r"(?<!\w)\+\d{1,3}[\s./-](?:\d[\s./-]*){7,13}(?!\w)")
APARTMENT_RE = re.compile(
    r"\b(?:Stiege|Stg\.?|Tür|Tuer|Top)\s*\d+[A-Za-z]?\b", re.IGNORECASE
)
SCRIPT_STYLE_RE = re.compile(
    r"<(script|style|noscript)[^>]*>.*?</\1>", re.DOTALL | re.IGNORECASE
)
CHROME_SECTION_RE = re.compile(
    r"<(header|nav|footer|aside)[^>]*>.*?</\1>", re.DOTALL | re.IGNORECASE
)
MAIN_TAG_RE = re.compile(r"<main[^>]*>(.*?)</main>", re.DOTALL | re.IGNORECASE)
ARTICLE_TAG_RE = re.compile(r"<article[^>]*>(.*?)</article>", re.DOTALL | re.IGNORECASE)
H1_RE = re.compile(r"<h1[^>]*>(.*?)</h1>", re.DOTALL | re.IGNORECASE)
TAG_RE = re.compile(r"<[^>]+>")
JSONLD_RE = re.compile(
    r'<script[^>]+type=["\']application/ld\+json["\'][^>]*>(.*?)</script>',
    re.DOTALL | re.IGNORECASE,
)
TITLE_RE = re.compile(r"<title[^>]*>(.*?)</title>", re.DOTALL | re.IGNORECASE)
META_DESC_RE = re.compile(
    r'<meta[^>]+(?:name|property)=["\'](?:description|og:description)["\'][^>]+content=["\']([^"\']*)["\']',
    re.IGNORECASE,
)
META_DESC_REV_RE = re.compile(
    r'<meta[^>]+content=["\']([^"\']*)["\'][^>]+(?:name|property)=["\'](?:description|og:description)["\']',
    re.IGNORECASE,
)
RELATIVE_DAYS_RE = re.compile(
    r"\b(\d+)\s+(hour|hours|day|days|week|weeks|month|months)\s+ago\b", re.IGNORECASE
)


class CollectionError(Exception):
    """Raised when a remote resource or local input cannot be safely processed."""

    def __init__(self, message: str, *, status_code: int | None = None) -> None:
        super().__init__(message)
        self.status_code = status_code


Fetcher = Callable[..., bytes]


def utc_now() -> datetime:
    return datetime.now(timezone.utc).replace(microsecond=0)


def iso_datetime(value: datetime) -> str:
    return (
        value.astimezone(timezone.utc)
        .replace(microsecond=0)
        .isoformat()
        .replace("+00:00", "Z")
    )


def stable_id(canonical_url: str) -> str:
    return hashlib.sha256(canonical_url.encode("utf-8")).hexdigest()


def redact_secrets(text: str, secret_values: Sequence[str] = ()) -> str:
    cleaned = text
    for secret in secret_values:
        if secret and len(secret) >= 4:
            cleaned = cleaned.replace(secret, "[REDACTED]")
    return cleaned


def sanitize_text(value: str | None) -> str:
    if not value:
        return ""
    stripped = SCRIPT_STYLE_RE.sub(" ", value)
    stripped = TAG_RE.sub(" ", stripped)
    stripped = html.unescape(stripped)
    stripped = TAG_RE.sub(" ", stripped)
    return " ".join(stripped.split())


def strip_pii(text: str | None) -> str:
    """Redact emails, phone numbers, chat handles, and private apartment identifiers."""
    if not text:
        return ""
    cleaned = CHAT_LINK_RE.sub("[redacted]", text)
    cleaned = EMAIL_RE.sub("[redacted]", cleaned)
    cleaned = AT_PHONE_RE.sub("[redacted]", cleaned)
    cleaned = GENERIC_INTL_PHONE_RE.sub("[redacted]", cleaned)
    cleaned = APARTMENT_RE.sub("[redacted]", cleaned)
    cleaned = re.sub(r"(\[redacted\]\s*){2,}", "[redacted] ", cleaned)
    return " ".join(cleaned.split())


def contains_pii(text: str | None) -> bool:
    if not text:
        return False
    return bool(
        EMAIL_RE.search(text)
        or CHAT_LINK_RE.search(text)
        or AT_PHONE_RE.search(text)
        or GENERIC_INTL_PHONE_RE.search(text)
        or APARTMENT_RE.search(text)
    )


def host_matches(host: str, domain: str) -> bool:
    norm_host = host.lower().rstrip(".")
    norm_domain = domain.lower().lstrip(".").rstrip(".")
    return norm_host == norm_domain or norm_host.endswith("." + norm_domain)


def canonicalize_url(
    raw_url: str,
    *,
    allowed_domains: Sequence[str] | None = None,
    blocked_domains: Sequence[str] = (),
) -> str:
    parsed = urllib.parse.urlsplit((raw_url or "").strip())
    host = (parsed.hostname or "").lower().rstrip(".")
    if parsed.scheme.lower() != "https" or not host:
        raise CollectionError("URL must use HTTPS with a valid host")
    if parsed.username or parsed.password:
        raise CollectionError("URL must not contain embedded credentials")
    if any(host_matches(host, d) for d in blocked_domains):
        raise CollectionError("URL host is on the blocklist")
    if allowed_domains and not any(host_matches(host, d) for d in allowed_domains):
        raise CollectionError("URL host is outside the source allowlist")

    filtered_query = [
        (key, value)
        for key, value in urllib.parse.parse_qsl(parsed.query, keep_blank_values=True)
        if not key.lower().startswith("utm_")
        and key.lower() not in TRACKING_QUERY_KEYS
    ]
    path = re.sub(r"/+", "/", parsed.path)
    path = re.sub(r"/+$", "", path) or "/"
    return urllib.parse.urlunsplit(
        ("https", host, path, urllib.parse.urlencode(filtered_query, doseq=True), "")
    )


def _parse_month_token(token: str) -> int | None:
    cleaned = token.strip().rstrip(".")
    if cleaned.isdigit():
        num = int(cleaned)
        return num if 1 <= num <= 12 else None
    try:
        return datetime.strptime(cleaned[:3].title(), "%b").month
    except ValueError:
        return None


def parse_posted_date(
    raw_date: Any, *, now: datetime | None = None
) -> tuple[str | None, str, str | None]:
    """Parse upstream publication dates into (iso_date, precision, raw_label)."""
    if raw_date is None:
        return None, "unknown", None
    if isinstance(raw_date, (int, float)) and not isinstance(raw_date, bool):
        try:
            ts = raw_date / 1000.0 if raw_date > 1e12 else float(raw_date)
            dt = datetime.fromtimestamp(ts, tz=timezone.utc)
            return dt.date().isoformat(), "day", str(raw_date)[:80]
        except (OverflowError, OSError, ValueError):
            return None, "unknown", str(raw_date)[:80]

    value = str(raw_date).strip()
    if not value:
        return None, "unknown", None
    raw_label = value[:80]

    ref = (now or utc_now()).date()
    low = value.casefold()
    if low in {"today", "just posted", "just now"}:
        return ref.isoformat(), "day", raw_label
    if low == "yesterday":
        return (ref - timedelta(days=1)).isoformat(), "day", raw_label
    rel_match = RELATIVE_DAYS_RE.search(low)
    if rel_match:
        amount = int(rel_match.group(1))
        unit = rel_match.group(2)
        if unit.startswith("hour"):
            return ref.isoformat(), "day", raw_label
        if unit.startswith("day"):
            return (ref - timedelta(days=amount)).isoformat(), "day", raw_label
        if unit.startswith("week"):
            return (ref - timedelta(days=amount * 7)).isoformat(), "day", raw_label
        if unit.startswith("month"):
            return (ref - timedelta(days=amount * 30)).isoformat(), "day", raw_label

    try:
        parsed_dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
        return parsed_dt.date().isoformat(), "day", raw_label
    except ValueError:
        pass
    try:
        parsed_dt = parsedate_to_datetime(value)
        return parsed_dt.date().isoformat(), "day", raw_label
    except (TypeError, ValueError, OverflowError):
        pass

    ymd = re.fullmatch(r"(\d{4})[\s/.-]+(\d{1,2})[\s/.-]+(\d{1,2})", value)
    if ymd:
        try:
            return date(int(ymd.group(1)), int(ymd.group(2)), int(ymd.group(3))).isoformat(), "day", raw_label
        except ValueError:
            return None, "unknown", raw_label

    dmy = re.fullmatch(r"(\d{1,2})\.(\d{1,2})\.(\d{4})", value)
    if dmy:
        try:
            return date(int(dmy.group(3)), int(dmy.group(2)), int(dmy.group(1))).isoformat(), "day", raw_label
        except ValueError:
            return None, "unknown", raw_label

    if re.fullmatch(r"\d{4}", value):
        return None, "year", value

    partial_month = re.fullmatch(r"(\d{4})[\s/-]+([A-Za-z]+|\d{1,2})", value)
    if partial_month and _parse_month_token(partial_month.group(2)) is not None:
        return None, "month", raw_label

    return None, "unknown", raw_label


def parse_iso_date(raw_date: Any) -> str | None:
    """Return a validated YYYY-MM-DD date string or None if missing/malformed."""
    if raw_date is None:
        return None
    text = str(raw_date).strip()
    if not text:
        return None
    prefix = text[:10]
    try:
        return date.fromisoformat(prefix).isoformat()
    except ValueError:
        iso_val, precision, _ = parse_posted_date(text)
        return iso_val if precision == "day" else None


class RateLimiter:
    """Simple per-source request pacer honoring registry rate_limit_rpm values."""

    def __init__(
        self,
        *,
        clock: Callable[[], float] = time.monotonic,
        sleep_fn: Callable[[float], None] = time.sleep,
        max_wait_seconds: float | None = None,
    ) -> None:
        self._clock = clock
        self._sleep = sleep_fn
        self._max_wait = max_wait_seconds
        self._last_call: dict[str, float] = {}

    def wait(self, source_id: str, rate_limit_rpm: int | float | None) -> None:
        if not rate_limit_rpm or rate_limit_rpm <= 0:
            return
        min_interval = 60.0 / float(rate_limit_rpm)
        if self._max_wait is not None:
            min_interval = min(min_interval, self._max_wait)
        now = self._clock()
        prev = self._last_call.get(source_id)
        if prev is not None:
            remaining = min_interval - (now - prev)
            if remaining > 0:
                self._sleep(remaining)
                now = self._clock()
        self._last_call[source_id] = now


def _decompress_payload(payload: bytes, content_encoding: str) -> bytes:
    encoding = (content_encoding or "").lower()
    try:
        if "gzip" in encoding or payload[:2] == b"\x1f\x8b":
            decompressed = gzip.decompress(payload)
        elif "deflate" in encoding:
            try:
                decompressed = zlib.decompress(payload)
            except zlib.error:
                decompressed = zlib.decompress(payload, -zlib.MAX_WBITS)
        else:
            return payload
    except (OSError, EOFError, zlib.error) as error:
        raise CollectionError(f"failed to decompress HTTP response: {error}") from error
    if len(decompressed) > MAX_RESPONSE_BYTES:
        raise CollectionError("decompressed response exceeded the 5 MB size limit")
    return decompressed


def fetch_bytes(
    url: str,
    *,
    headers: dict[str, str] | None = None,
    data: bytes | None = None,
    method: str = "GET",
    timeout: int = 15,
    attempts: int = 3,
    same_host_only: bool = False,
    redact_tokens: Sequence[str] = (),
) -> bytes:
    """Fetch an HTTPS URL with bounded size, retries, Retry-After, and secret redaction."""
    parsed = urllib.parse.urlsplit(url)
    if parsed.scheme.lower() != "https" or not parsed.hostname:
        raise CollectionError("refusing to fetch non-HTTPS URL")

    req_headers = {
        "User-Agent": USER_AGENT,
        "Accept": "application/json, application/xml, text/xml, text/html;q=0.9, */*;q=0.5",
        "Accept-Encoding": "gzip, deflate",
    }
    if headers:
        req_headers.update(headers)

    last_error: Exception | None = None
    last_status: int | None = None
    for attempt in range(attempts):
        request = urllib.request.Request(
            url, data=data, headers=req_headers, method=method
        )
        try:
            with urllib.request.urlopen(request, timeout=timeout) as response:
                if same_host_only:
                    final_host = (urllib.parse.urlsplit(response.geturl()).hostname or "").lower()
                    orig_host = (parsed.hostname or "").lower()
                    if not (final_host == orig_host or final_host.removeprefix("www.") == orig_host.removeprefix("www.")):
                        raise CollectionError("response redirected to a different host")
                payload = response.read(MAX_RESPONSE_BYTES + 1)
                if len(payload) > MAX_RESPONSE_BYTES:
                    raise CollectionError("response exceeded the 5 MB size limit")
                content_encoding = response.headers.get("Content-Encoding", "") if response.headers else ""
                return _decompress_payload(payload, content_encoding)
        except urllib.error.HTTPError as error:
            last_status = error.code
            last_error = error
            if error.code in {401, 403, 404, 410}:
                raise CollectionError(
                    redact_secrets(f"HTTP {error.code}", redact_tokens),
                    status_code=error.code,
                ) from error
            if error.code == 429 and attempt + 1 < attempts:
                retry_after_raw = error.headers.get("Retry-After") if error.headers else None
                wait = 1.0
                if retry_after_raw and retry_after_raw.isdigit():
                    wait = min(float(retry_after_raw), 3.0)
                time.sleep(wait)
                continue
            if 500 <= error.code < 600 and attempt + 1 < attempts:
                time.sleep(0.5 * (2**attempt))
                continue
            break
        except CollectionError:
            raise
        except (urllib.error.URLError, TimeoutError, OSError) as error:
            last_error = error
            if attempt + 1 < attempts:
                time.sleep(0.4 * (2**attempt))
    detail = redact_secrets(f"{last_error}", redact_tokens)[:200]
    raise CollectionError(
        f"request failed after {attempts} attempts: {detail}", status_code=last_status
    )


class RobotsCache:
    """Lightweight per-origin robots.txt cache honoring explicit Disallow rules."""

    _DISALLOW = object()

    def __init__(self, fetcher: Fetcher = fetch_bytes) -> None:
        self._fetcher = fetcher
        self._parsers: dict[str, urllib.robotparser.RobotFileParser | None | object] = {}

    def allowed(self, url: str, user_agent: str = USER_AGENT) -> bool:
        parts = urllib.parse.urlsplit(url)
        if parts.scheme.lower() != "https" or not parts.netloc:
            return False
        origin = f"{parts.scheme}://{parts.netloc}"
        if origin not in self._parsers:
            robots_url = f"{origin}/robots.txt"
            parser = urllib.robotparser.RobotFileParser()
            parser.set_url(robots_url)
            try:
                raw = self._fetcher(robots_url, timeout=5, attempts=1)
                parser.parse(raw.decode("utf-8", errors="replace").splitlines())
                self._parsers[origin] = parser
            except CollectionError as error:
                # RFC 9309: 404/410 means no robots.txt (allow); 401/403/429/5xx/network errors fail closed.
                if error.status_code in {404, 410}:
                    self._parsers[origin] = None
                else:
                    self._parsers[origin] = self._DISALLOW
        parser = self._parsers[origin]
        if parser is self._DISALLOW:
            return False
        if parser is None:
            return True
        return parser.can_fetch(user_agent, url)


def _walk_jsonld_nodes(node: Any) -> list[dict[str, Any]]:
    found: list[dict[str, Any]] = []
    if isinstance(node, list):
        for item in node:
            found.extend(_walk_jsonld_nodes(item))
    elif isinstance(node, dict):
        node_type = node.get("@type")
        types = node_type if isinstance(node_type, list) else [node_type]
        if any(isinstance(t, str) and t.lower() == "jobposting" for t in types):
            found.append(node)
        if "@graph" in node:
            found.extend(_walk_jsonld_nodes(node["@graph"]))
    return found


def extract_jsonld_job_postings(html_text: str) -> list[dict[str, Any]]:
    """Extract all Schema.org JobPosting objects from HTML JSON-LD blocks."""
    postings: list[dict[str, Any]] = []
    for raw_block in JSONLD_RE.findall(html_text or ""):
        block = raw_block.strip()
        if not block:
            continue
        try:
            data = json.loads(block)
        except json.JSONDecodeError:
            continue
        postings.extend(_walk_jsonld_nodes(data))
    return postings


def extract_html_meta(html_text: str) -> tuple[str, str, str]:
    """Return (title, meta_description, clean_body_excerpt), preferring <main>/<article>."""
    raw_html = html_text or ""
    title_match = TITLE_RE.search(raw_html)
    title = sanitize_text(title_match.group(1)) if title_match else ""
    desc_match = META_DESC_RE.search(raw_html) or META_DESC_REV_RE.search(raw_html)
    desc = sanitize_text(desc_match.group(1)) if desc_match else ""

    primary_text = ""
    main_match = MAIN_TAG_RE.search(raw_html)
    if main_match:
        primary_text = sanitize_text(CHROME_SECTION_RE.sub(" ", main_match.group(1)))
    if len(primary_text) < 120:
        article_match = ARTICLE_TAG_RE.search(raw_html)
        if article_match:
            cand = sanitize_text(CHROME_SECTION_RE.sub(" ", article_match.group(1)))
            if len(cand) > len(primary_text):
                primary_text = cand
    if len(primary_text) < 120:
        primary_text = sanitize_text(CHROME_SECTION_RE.sub(" ", raw_html))
    if not primary_text:
        primary_text = sanitize_text(raw_html)
    return title[:300], desc[:500], primary_text[:4000]


def format_jsonld_location(job_location: Any) -> str:
    locations = job_location if isinstance(job_location, list) else [job_location]
    parts: list[str] = []
    for loc in locations:
        if isinstance(loc, str):
            parts.append(loc)
        elif isinstance(loc, dict):
            addr = loc.get("address")
            if isinstance(addr, str):
                parts.append(addr)
            elif isinstance(addr, dict):
                for key in ("streetAddress", "postalCode", "addressLocality", "addressRegion", "addressCountry"):
                    val = addr.get(key)
                    if isinstance(val, str) and val.strip():
                        parts.append(val.strip())
    return " ".join(parts)


def format_jsonld_salary(base_salary: Any) -> str | None:
    if isinstance(base_salary, str):
        return sanitize_text(base_salary)[:160] or None
    if not isinstance(base_salary, dict):
        return None
    currency = str(base_salary.get("currency") or "EUR").strip()
    value = base_salary.get("value")
    if isinstance(value, (int, float)):
        return f"{currency} {value:,.0f}"[:160]
    if isinstance(value, dict):
        min_v = value.get("minValue")
        max_v = value.get("maxValue")
        unit = str(value.get("unitText") or "").lower().strip()
        if min_v is not None and max_v is not None:
            return f"{currency} {min_v}-{max_v}" + (f"/{unit}" if unit else "")
        if value.get("value") is not None:
            return f"{currency} {value['value']}" + (f"/{unit}" if unit else "")
    return None


def load_takedown_blocklist(path: Path | None = None) -> tuple[set[str], set[str]]:
    target = path or (ROOT / "jobs" / "takedown_blocklist.json")
    if not target.exists():
        return set(), set()
    data = json.loads(target.read_text(encoding="utf-8"))
    ids = {str(x).lower() for x in data.get("blocked_item_ids", []) if isinstance(x, str)}
    urls: set[str] = set()
    for raw in data.get("blocked_urls", []):
        if isinstance(raw, str):
            try:
                canon = canonicalize_url(raw)
                urls.add(canon)
                ids.add(stable_id(canon))
            except CollectionError:
                continue
    return ids, urls


def build_raw_listing(
    *,
    source_id: str,
    source_channel: str,
    source_record_id: str,
    title: str,
    employer: str,
    source_url: str,
    content_access_basis: str,
    body_text: str = "",
    location_hint: str = "",
    compensation_raw: str | None = None,
    posted_date_raw: Any = None,
    expires_at: str | None = None,
    declared_language: str | None = None,
    employment_hint: str | None = None,
    default_city: str | None = None,
    default_district: str | None = None,
    http_status: int | None = 200,
) -> dict[str, Any]:
    """Standardized pre-filter raw record emitted by every channel collector."""
    return {
        "source_id": source_id,
        "source_channel": source_channel,
        "source_record_id": str(source_record_id)[:200],
        "title": sanitize_text(title)[:300],
        "employer": sanitize_text(employer)[:200] or source_id,
        "source_url": source_url.strip(),
        "content_access_basis": content_access_basis,
        "body_text": sanitize_text(body_text)[:6000],
        "location_hint": sanitize_text(location_hint)[:300],
        "compensation_raw": sanitize_text(compensation_raw)[:160] if compensation_raw else None,
        "posted_date_raw": posted_date_raw,
        "expires_at": expires_at,
        "declared_language": declared_language,
        "employment_hint": sanitize_text(employment_hint)[:120] if employment_hint else None,
        "default_city": default_city,
        "default_district": default_district,
        "http_status": http_status,
    }
