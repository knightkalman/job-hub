"""Gate C: fitness/movement domain relevance, false-positive blocker & taxonomy."""

from __future__ import annotations

import re
from dataclasses import dataclass

NON_FITNESS_BLOCK_RE = re.compile(
    r"\b("
    r"english\s+trainer|business\s+english|language\s+trainer|language\s+teacher|"
    r"esl\s+teacher|tefl|tesol|german\s+teacher|deutschtrainer|sprachschule|"
    r"it\s+trainer|sap\s+trainer|software\s+trainer|sales\s+trainer|"
    r"leadership\s+trainer|communication\s+trainer|corporate\s+trainer|"
    r"agile\s+coach|scrum\s+master|devops|technical\s+trainer|"
    r"ai\s+trainer|llm\s+trainer|rlhf|data\s+annotat\w*|"
    r"dog\s+trainer|hundetrainer|horse\s+trainer|equine\s+trainer|"
    r"driving\s+instructor|fahrschule|flight\s+instructor|pilot\s+trainer"
    r")\b",
    re.IGNORECASE,
)

POSITIVE_FITNESS_RE = re.compile(
    r"\b("
    r"personal\s+trainer|fitness\s+trainer|fitness\s+coach|fitness\s+instructor|"
    r"pilates|reformer|yoga|crossfit|hyrox|hiit|bootcamp|spinning|cycling\s+instructor|"
    r"barre|strength\s+(?:and|&)\s+conditioning|kettlebell|calisthenics|olympic\s+lifting|"
    r"gym\s+trainer|gym\s+instructor|gym\s+floor|group\s+fitness|group\s+exercise|"
    r"aqua\s+fitness|swimming\s+coach|swim\s+instructor|running\s+coach|triathlon\s+coach|"
    r"climbing\s+coach|boulder\w*\s*trainer|boxing\s+coach|kickboxing|mobility\s+coach|"
    r"movement\s+coach|wellness\s+coach|spa\s+(?:and|&)\s+fitness|studio\s+manager|"
    r"studio\s+host|club\s+host|functional\s+trainer|functional\s+fitness|"
    r"athletic\s+(?:performance\s+)?coach|dance\s+fitness|zumba|breathwork|health\s+club"
    r")\b",
    re.IGNORECASE,
)

CATEGORY_RULES: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("club_wellness", re.compile(r"\b(studio\s+host|club\s+host|studio\s+manager|member\s+experience|front\s+desk|reception)\b", re.I)),
    ("pilates_yoga", re.compile(r"\b(pilates|reformer|yoga|vinyasa|hatha|yin|ashtanga|breathwork|mobility)\b", re.I)),
    ("crossfit_functional", re.compile(r"\b(crossfit|hyrox|kettlebell|calisthenics|olympic\s+lifting|functional\s+(?:fitness|trainer|coach))\b", re.I)),
    ("personal_training", re.compile(r"\b(personal\s+trainer|1[:\-]1\s+(?:pt|coach|trainer)|private\s+(?:fitness\s+)?coach|pt\s+(?:role|space|coach))\b", re.I)),
    ("group_studio", re.compile(r"\b(group\s+fitness|group\s+exercise|hiit|bootcamp|cycling\s+instructor|spinning|barre|zumba|dance\s+fitness|aqua\s+fitness)\b", re.I)),
    ("sports_coaching", re.compile(r"\b(strength\s+(?:and|&)\s+conditioning|athletic\s+(?:performance\s+)?coach|swimming|swim\s+instructor|running\s+coach|triathlon|climbing|boulder\w*|boxing|kickboxing|martial\s+arts|course\s+leader)\b", re.I)),
    ("club_wellness", re.compile(r"\b(gym\s+floor|wellness|spa\s+(?:and|&)\s+fitness|health\s+club)\b", re.I)),
)

TAG_RULES: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("reformer_pilates", re.compile(r"\breformer\b", re.I)),
    ("pilates", re.compile(r"\bpilates\b", re.I)),
    ("yoga", re.compile(r"\byoga\b", re.I)),
    ("personal_training", re.compile(r"\b(personal\s+trainer|1[:\-]1\s+pt)\b", re.I)),
    ("group_fitness", re.compile(r"\b(group\s+fitness|hiit|bootcamp|group\s+class)\b", re.I)),
    ("crossfit", re.compile(r"\bcrossfit\b", re.I)),
    ("hyrox", re.compile(r"\bhyrox\b", re.I)),
    ("barre", re.compile(r"\bbarre\b", re.I)),
    ("cycling", re.compile(r"\b(cycling|spinning)\b", re.I)),
    ("swimming", re.compile(r"\b(swimming|swim\s+instructor|aqua\s+fitness)\b", re.I)),
    ("strength_conditioning", re.compile(r"\b(strength\s+(?:and|&)\s+conditioning|weightlifting|kettlebell)\b", re.I)),
    ("climbing", re.compile(r"\b(climbing|boulder\w*)\b", re.I)),
    ("boxing", re.compile(r"\b(boxing|kickboxing)\b", re.I)),
    ("rent_a_spot", re.compile(r"\b(rent[- ]a[- ]spot|flächenmiete|flachenmiete|space\s+rental|studio\s+space\s+available)\b", re.I)),
    ("subbing", re.compile(r"\b(subbing|sub\s+needed|cover\s+needed|cover\s+teacher|vertretung)\b", re.I)),
    ("freelance", re.compile(r"\b(freelance|self[- ]employed|contractor|selbstständig|freier\s+dienstnehmer|honorarbasis)\b", re.I)),
    ("sports_union_prae", re.compile(r"\b(übungsleiterpauschale|prae|sportunion|usi\s+wien)\b", re.I)),
)

COMPENSATION_RE = re.compile(
    r"((?:€|EUR)\s*\d[\d.,]*(?:\s*[-–]\s*(?:€|EUR)?\s*\d[\d.,]*)?(?:\s*(?:per|/|a)\s*(?:hour|hr|class|session|month|year)|(?:\s*(?:gross|brutto|netto|p\.?a\.?)))?)",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class DomainResult:
    eligible: bool
    role_category: str
    employment_type: str
    compensation_raw: str | None
    tags: tuple[str, ...]
    reason: str


def detect_employment_type(text: str, hint: str = "") -> str:
    combined = f"{hint} {text}".casefold()
    if re.search(r"\b(rent[- ]a[- ]spot|flächenmiete|flachenmiete|space\s+rental|studio\s+sublet)\b", combined):
        return "rent_a_spot"
    if re.search(r"\b(subbing|sub\s+needed|cover\s+needed|cover\s+teacher|vertretung)\b", combined):
        return "subbing"
    if re.search(r"\b(freelance|contractor|self[- ]employed|honorarbasis|selbstständig|freier\s+dienstnehmer)\b", combined):
        return "freelance"
    if re.search(r"\b(intern|internship|praktikum|trainee)\b", combined):
        return "internship"
    if re.search(r"\b(part[- ]?time|teilzeit|geringfügig|mini[- ]?job)\b", combined):
        return "part_time"
    if re.search(r"\b(full[- ]?time|vollzeit)\b", combined):
        return "full_time"
    return "unknown"


def extract_compensation(text: str) -> str | None:
    match = COMPENSATION_RE.search(text or "")
    if not match:
        return None
    return " ".join(match.group(1).split())[:160]


def evaluate_domain(
    title: str,
    body_text: str = "",
    *,
    employment_hint: str = "",
    compensation_hint: str | None = None,
) -> DomainResult:
    """Confirm fitness/coaching relevance and reject common non-fitness false positives."""
    combined_title = (title or "").strip()
    combined = f"{combined_title}\n{body_text}".strip()
    if not combined:
        return DomainResult(False, "club_wellness", "unknown", None, (), "empty_text")

    # Block clear non-fitness trainer roles immediately if found in title or heavily in body.
    if NON_FITNESS_BLOCK_RE.search(combined_title):
        return DomainResult(False, "club_wellness", "unknown", None, (), "blocked_non_fitness_title")
    if not POSITIVE_FITNESS_RE.search(combined_title) and NON_FITNESS_BLOCK_RE.search(combined):
        return DomainResult(False, "club_wellness", "unknown", None, (), "blocked_non_fitness_body")

    if not POSITIVE_FITNESS_RE.search(combined):
        return DomainResult(False, "club_wellness", "unknown", None, (), "no_fitness_keywords")

    # Ambiguous "studio host" / "studio manager" needs fitness context in title or body.
    if re.search(r"\b(studio\s+host|studio\s+manager|member\s+experience)\b", combined_title, re.I):
        if not re.search(r"\b(pilates|reformer|yoga|fitness|gym|crossfit|wellness|cycling|barre|workout|club|movement)\b", combined, re.I):
            return DomainResult(False, "club_wellness", "unknown", None, (), "non_fitness_studio_role")

    category = "club_wellness"
    # Prefer matching the title first for higher precision.
    for candidate, pattern in CATEGORY_RULES:
        if pattern.search(combined_title):
            category = candidate
            break
    else:
        for candidate, pattern in CATEGORY_RULES:
            if pattern.search(combined):
                category = candidate
                break

    tags = sorted({tag for tag, pattern in TAG_RULES if pattern.search(combined)})
    emp_type = detect_employment_type(combined, employment_hint)
    comp = compensation_hint or extract_compensation(combined)
    return DomainResult(True, category, emp_type, comp, tuple(tags), "fitness_domain_verified")
