import re
from datetime import date, timedelta
from difflib import SequenceMatcher

try:
    from rapidfuzz import fuzz as _rf_fuzz
except ImportError:  # pragma: no cover - stdlib fallback for bare local runs
    _rf_fuzz = None

from app.llm.schemas import ActionOut, ConceptOut
from app.pipeline.verify import normalize_text


def _token_sort_ratio(a: str, b: str) -> float:
    if _rf_fuzz is not None:
        return float(_rf_fuzz.token_sort_ratio(a, b))
    sa = " ".join(sorted(a.split()))
    sb = " ".join(sorted(b.split()))
    return SequenceMatcher(None, sa, sb).ratio() * 100.0

_TR_WEEKDAYS = {
    "pazartesi": 0,
    "sali": 1,
    "salı": 1,
    "carsamba": 2,
    "çarşamba": 2,
    "persembe": 3,
    "perşembe": 3,
    "cuma": 4,
    "cumartesi": 5,
    "pazar": 6,
}

_EN_WEEKDAYS = {
    "monday": 0,
    "tuesday": 1,
    "wednesday": 2,
    "thursday": 3,
    "friday": 4,
    "saturday": 5,
    "sunday": 6,
}

_EXPLICIT_DATE_RE = re.compile(r"\b(\d{1,2})[./](\d{1,2})(?:[./](\d{2,4}))?\b")


def resolve_due_date(due_text: str | None, anchor_date: date) -> date | None:
    """Deterministically resolve relative/explicit due expressions against lecture date."""
    if not due_text:
        return None
    norm = normalize_text(due_text)
    if not norm:
        return None

    if "bugun" in norm or "bugün" in norm or "today" in norm:
        return anchor_date
    if "yarin" in norm or "yarın" in norm or "tomorrow" in norm:
        return anchor_date + timedelta(days=1)

    # Check explicit DD.MM(.YYYY)
    m = _EXPLICIT_DATE_RE.search(due_text)
    if m:
        day, month = int(m.group(1)), int(m.group(2))
        year = int(m.group(3)) if m.group(3) else anchor_date.year
        if year < 100:
            year += 2000
        try:
            return date(year, month, day)
        except ValueError:
            return None

    # Check weekday names (e.g., "gelecek perşembe", "haftaya cuma", "next friday")
    all_days = {**_TR_WEEKDAYS, **_EN_WEEKDAYS}
    for name, target_wd in all_days.items():
        if name in norm:
            days_ahead = (target_wd - anchor_date.weekday()) % 7
            if days_ahead == 0 or "gelecek" in norm or "haftaya" in norm or "next" in norm:
                if days_ahead == 0:
                    days_ahead = 7
                elif ("gelecek" in norm or "haftaya" in norm or "next" in norm) and days_ahead <= 2:
                    days_ahead += 7
            return anchor_date + timedelta(days=days_ahead)

    return None


def deduplicate_concepts(concepts: list[ConceptOut]) -> list[ConceptOut]:
    """Keep unique concepts across overlapping chunks."""
    unique: list[ConceptOut] = []
    seen_terms: list[str] = []
    for c in concepts:
        norm_term = normalize_text(c.term)
        if not norm_term:
            continue
        if any(_token_sort_ratio(norm_term, s) >= 88 for s in seen_terms):
            continue
        seen_terms.append(norm_term)
        unique.append(c)
    return unique


def deduplicate_actions(actions: list[ActionOut]) -> list[ActionOut]:
    """Keep unique actions of the same kind across overlapping chunks."""
    unique: list[ActionOut] = []
    for a in actions:
        norm_text = normalize_text(a.text)
        if not norm_text:
            continue
        is_dup = any(
            u.kind == a.kind and _token_sort_ratio(norm_text, normalize_text(u.text)) >= 85
            for u in unique
        )
        if not is_dup:
            unique.append(a)
    return unique
