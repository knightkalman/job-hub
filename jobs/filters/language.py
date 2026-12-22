"""Gate A: strict English-only and no-mandatory-German filter."""

from __future__ import annotations

import re
from dataclasses import dataclass

ENGLISH_STOPWORDS = {
    "the", "and", "with", "you", "your", "our", "for", "from", "are", "have",
    "will", "role", "apply", "join", "team", "experience", "classes", "clients",
    "work", "working", "part", "full", "time", "looking", "seeking", "studio",
    "fitness", "training", "coach", "instructor", "teacher", "certified", "english",
    "required", "plus", "benefits", "schedule", "flexible", "about", "we", "this",
    "in", "at", "to", "of", "on", "is", "as", "be", "or",
}

GERMAN_STOPWORDS = {
    "und", "mit", "für", "fuer", "wir", "dich", "dir", "deine", "deinen", "deiner",
    "deinem", "suchen", "aufgaben", "bewerbung", "bewirb", "vollzeit", "teilzeit",
    "kenntnisse", "stunden", "gehalt", "geringfügig", "ab", "sofort", "bist", "du",
    "bei", "uns", "einem", "einer", "eine", "einen", "ein", "das", "der", "die",
    "auch", "nicht", "oder", "sind", "wird", "werden", "zum", "zur", "von", "auf",
    "als", "nach", "über", "ueber", "voraussetzungen", "erfahrung", "freuen",
    "verlässlich", "pünktlich", "hilfsbereit", "umfeld", "herausforderung", "hast",
}

GERMAN_BOILERPLATE_RE = re.compile(
    r"\b(wir\s+suchen|deine\s+aufgaben|was\s+wir\s+bieten|das\s+bringst\s+du\s+mit|"
    r"du\s+bist\s+|bewerbung\s+an|mindestgehalt\s+laut\s+kv|keine\s+offenen\s+stellen|"
    r"derzeit\s+keine\s+offenen|jetzt\s+bewerben|freuen\s+uns\s+auf\s+deine|"
    r"ab\s+sofort\s+unser\s+team|wir\s+erweitern|anforderungen:|voraussetzungen:)\b",
    re.IGNORECASE,
)

NO_VACANCY_GERMAN_RE = re.compile(
    r"\b(keine\s+offenen\s+stellen|derzeit\s+(?:sind\s+.*?)?(?:keine\s+offenen|alle\s+stellen\s+besetzt)|"
    r"aktuell\s+keine\s+offenen\s+stellen)\b",
    re.IGNORECASE,
)

MANDATORY_GERMAN_RE = re.compile(
    r"(?<!no\s)(?<!not\s)(?<!without\s)\b("
    r"fluent\s+(?:in\s+)?german|fluency\s+in\s+german|"
    r"(?<!no\s)(?<!not\s)german(?:\s+(?:language|skills?|knowledge))?\s+(?:is\s+|are\s+)?(?<!not\s)(?:required|mandatory|essential|a\s+must)|"
    r"(?:english\s+and\s+german|german\s+and\s+english)(?:\s+(?:language|skills?))?\s+(?:is\s+|are\s+)?(?:required|mandatory|essential)|"
    r"(?:good|very\s+good|strong|excellent|solid)\s+german(?:\s+(?:language|skills?|knowledge))?(?:\s+and\s+english)?\s+(?:is\s+|are\s+)?(?:required|mandatory|needed|essential)|"
    r"(?:good|very\s+good|strong|excellent|solid)\s+german\s+(?:language|skills?|knowledge)(?!\s+(?:is|are)\s+(?:a\s+)?(?:plus|bonus|advantage|optional|preferred|appreciated|nice\s+to\s+have))|"
    r"native\s+german|german\s+at\s+native|c1\s+german|c2\s+german|b2\s+german\s+required|"
    r"german\s+(?:level\s+)?(?:c1|c2|b2\+?)\s*(?:required|mandatory|needed|essential)?|"
    r"must\s+speak\s+german|proficiency\s+in\s+german|"
    r"sehr\s+gute\s+deutschkenntnisse|gute\s+deutschkenntnisse\s+(?:erforderlich|vorausgesetzt|in\s+wort\s+und\s+schrift)|"
    r"deutschkenntnisse\s+in\s+wort\s+und\s+schrift|deutsch\s+in\s+wort\s+und\s+schrift|"
    r"perfekte[ns]?\s+deutsch|verhandlungssichere[ns]?\s+deutsch|"
    r"deutsch\s+auf\s+muttersprachenniveau|deutschkenntnisse\s+erforderlich|"
    r"fließend\w*\s+deutsch|fliessend\w*\s+deutsch|deutsch\s+(?:c1|c2|b2)|"
    r"deutsch\s+vorausgesetzt)\b",
    re.IGNORECASE,
)

NEGATED_GERMAN_RE = re.compile(
    r"\b(?:no|zero|without)\s+german(?:\s+(?:skills?|knowledge|language))?\s*(?:is\s+|are\s+)?(?:required|needed|necessary|mandatory)?\b|"
    r"\bgerman(?:\s+(?:skills?|knowledge|language))?\s+(?:is|are)\s+not\s+(?:required|needed|necessary|mandatory)\b|"
    r"\bdeutschkenntnisse\s+(?:nicht\s+erforderlich|sind\s+nicht\s+erforderlich)\b",
    re.IGNORECASE,
)

GERMAN_OPTIONAL_RE = re.compile(
    r"\b(german\s+(?:is\s+)?(?:a\s+)?(?:plus|bonus|advantage|optional|preferred|nice\s+to\s+have|"
    r"not\s+mandatory|appreciated)|basic\s+german\s+is\s+a\s+plus|deutsch\s+(?:von\s+vorteil|optional))\b",
    re.IGNORECASE,
)

NO_GERMAN_REQUIRED_RE = re.compile(
    r"\b(no\s+german\s+(?:required|needed|necessary)|german\s+(?:skills?\s+)?(?:is|are)\s+not\s+(?:required|needed|necessary|mandatory)|"
    r"english[- ]only|english\s+working\s+language|"
    r"working\s+language\s+(?:is\s+)?english|without\s+german|all\s+classes\s+in\s+english)\b",
    re.IGNORECASE,
)

MWD_RE = re.compile(r"\(\s*[mwfd]\s*/\s*[mwfd]\s*/\s*[mwfd]\s*\)|\b(?:m/w/d|w/m/d|f/m/d)\b", re.IGNORECASE)
GERMAN_GENDER_SUFFIX_RE = re.compile(r"\w+(?:[:/*]in|innen)\b|\bgesucht\b", re.IGNORECASE)
SHORT_ENGLISH_FITNESS_TITLE_RE = re.compile(
    r"\b(?:personal\s+trainer|gym\s+trainer|fitness\s+trainer|functional\s+trainer|"
    r"reformer\s+pilates|pilates\s+(?:instructor|teacher|coach)|yoga\s+(?:instructor|teacher)|"
    r"crossfit\s+coach|hyrox\s+coach|strength\s+(?:and|&)\s+conditioning|"
    r"group\s+fitness|cycling\s+instructor|barre\s+instructor|boxing\s+coach|"
    r"swimming\s+coach|swim\s+instructor|studio\s+host|club\s+host|studio\s+manager)\b",
    re.IGNORECASE,
)
WORD_RE = re.compile(r"[a-zA-ZäöüÄÖÜß]+")


@dataclass(frozen=True)
class LanguageResult:
    eligible: bool
    german_requirement: str  # none | optional | unknown | required
    german_clause_check: str  # pass | unclear
    confidence: float
    reason: str
    tags: tuple[str, ...] = ()
    language_detected: str = "en"


def _language_counts(text: str) -> tuple[int, int]:
    tokens = [t.casefold() for t in WORD_RE.findall(text)]
    en_hits = sum(1 for t in tokens if t in ENGLISH_STOPWORDS)
    de_hits = sum(1 for t in tokens if t in GERMAN_STOPWORDS)
    return en_hits, de_hits


def _german_ad_result(
    combined: str,
    *,
    allow_german_without_requirement: bool,
    reject_reason: str,
    reject_confidence: float,
) -> LanguageResult:
    if not allow_german_without_requirement:
        return LanguageResult(False, "required", "pass", reject_confidence, reject_reason, (), "de")
    if NO_VACANCY_GERMAN_RE.search(combined):
        return LanguageResult(False, "unknown", "pass", 0.95, "german_no_open_vacancies", (), "de")
    if NO_GERMAN_REQUIRED_RE.search(combined):
        return LanguageResult(
            True,
            "none",
            "pass",
            0.9,
            "german_ad_no_german_required",
            ("german_ad", "no_german_required"),
            "de",
        )
    if GERMAN_OPTIONAL_RE.search(combined):
        return LanguageResult(
            True,
            "optional",
            "pass",
            0.88,
            "german_ad_german_optional",
            ("german_ad", "german_optional"),
            "de",
        )
    return LanguageResult(
        True,
        "unknown",
        "unclear",
        0.85,
        "german_ad_no_mandatory_german",
        ("german_ad", "no_mandatory_german_stated"),
        "de",
    )


def evaluate_language(
    title: str,
    body_text: str = "",
    *,
    declared_language: str | None = None,
    allow_german_without_requirement: bool = False,
) -> LanguageResult:
    """Enforce no-mandatory-German gate and classify ad language ('en' vs 'de')."""
    clean_title = (title or "").strip()
    clean_body = (body_text or "").strip()
    combined = f"{clean_title}\n{clean_body}".strip()

    if not combined:
        return LanguageResult(False, "unknown", "unclear", 0.0, "empty_text")

    scrubbed_for_mandatory = NEGATED_GERMAN_RE.sub(" ", combined)
    if MANDATORY_GERMAN_RE.search(scrubbed_for_mandatory):
        return LanguageResult(False, "required", "pass", 0.96, "mandatory_german_clause")

    if declared_language and declared_language.lower().startswith("de"):
        return _german_ad_result(
            combined,
            allow_german_without_requirement=allow_german_without_requirement,
            reject_reason="declared_language_de",
            reject_confidence=0.95,
        )

    # Check body independently so English-titled ads with German bodies are accurately classified.
    if len(clean_body) >= 50:
        body_en, body_de = _language_counts(clean_body)
        if GERMAN_BOILERPLATE_RE.search(clean_body):
            return _german_ad_result(
                combined,
                allow_german_without_requirement=allow_german_without_requirement,
                reject_reason="german_body_boilerplate",
                reject_confidence=0.94,
            )
        if body_de >= 4 and body_de >= body_en * 0.7:
            return _german_ad_result(
                combined,
                allow_german_without_requirement=allow_german_without_requirement,
                reject_reason="german_body_dominant",
                reject_confidence=0.90,
            )
        if body_de >= 6 and body_en < body_de * 1.4:
            return _german_ad_result(
                combined,
                allow_german_without_requirement=allow_german_without_requirement,
                reject_reason="german_body_mixed",
                reject_confidence=0.85,
            )

    if GERMAN_BOILERPLATE_RE.search(clean_title):
        return _german_ad_result(
            combined,
            allow_german_without_requirement=allow_german_without_requirement,
            reject_reason="german_title_boilerplate",
            reject_confidence=0.92,
        )

    en_hits, de_hits = _language_counts(combined)
    if de_hits >= 2 and de_hits > en_hits:
        return _german_ad_result(
            combined,
            allow_german_without_requirement=allow_german_without_requirement,
            reject_reason="german_dominant",
            reject_confidence=0.88,
        )
    if MWD_RE.search(clean_title) and en_hits <= 2 and de_hits >= 1:
        return _german_ad_result(
            combined,
            allow_german_without_requirement=allow_german_without_requirement,
            reject_reason="german_mwd_listing",
            reject_confidence=0.82,
        )
    if allow_german_without_requirement and (de_hits >= 1 or GERMAN_GENDER_SUFFIX_RE.search(clean_title)):
        if de_hits >= en_hits or GERMAN_GENDER_SUFFIX_RE.search(clean_title):
            return _german_ad_result(
                combined,
                allow_german_without_requirement=True,
                reject_reason="german_short_listing",
                reject_confidence=0.80,
            )

    if NO_GERMAN_REQUIRED_RE.search(combined):
        return LanguageResult(
            True,
            "none",
            "pass",
            0.97,
            "explicit_no_german_required",
            ("english_primary", "no_german_required", "english_verified"),
            "en",
        )
    if GERMAN_OPTIONAL_RE.search(combined):
        return LanguageResult(
            True,
            "optional",
            "pass",
            0.93,
            "german_explicitly_optional",
            ("english_primary", "german_optional", "english_verified"),
            "en",
        )

    if len(clean_body) >= 80 and en_hits >= 5 and de_hits <= 1:
        return LanguageResult(
            True,
            "none",
            "pass",
            0.9,
            "english_body_verified",
            ("english_primary", "english_verified"),
            "en",
        )

    if en_hits >= 2 and de_hits == 0:
        return LanguageResult(
            True,
            "unknown",
            "unclear",
            0.72,
            "english_headline_no_german_clause",
            ("english_primary",),
            "en",
        )

    # Short purely-fitness English title with zero German markers (e.g., "Personal Trainer")
    if (
        de_hits == 0
        and not re.search(r"[äöüß]", combined, re.IGNORECASE)
        and not GERMAN_GENDER_SUFFIX_RE.search(combined)
        and (en_hits >= 1 or SHORT_ENGLISH_FITNESS_TITLE_RE.search(clean_title))
    ):
        return LanguageResult(
            True,
            "unknown",
            "unclear",
            0.64,
            "short_english_title_ambiguous",
            ("english_primary",),
            "en",
        )

    return LanguageResult(False, "unknown", "unclear", 0.4, "insufficient_english_signal")
