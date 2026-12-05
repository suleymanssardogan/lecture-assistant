import re
from difflib import SequenceMatcher

try:
    from rapidfuzz import fuzz as _rf_fuzz
except ImportError:  # pragma: no cover - stdlib fallback for bare local runs
    _rf_fuzz = None

from app.llm.schemas import ActionOut, ChunkAnalysisOut, ConceptOut
from app.pipeline.transcribe import TranscriptSegment

_PUNCT_RE = re.compile(r"[^\w\s]", flags=re.UNICODE)
_SPACE_RE = re.compile(r"\s+")


def _partial_ratio(a: str, b: str) -> float:
    if _rf_fuzz is not None:
        return float(_rf_fuzz.partial_ratio(a, b))
    if not a or not b:
        return 0.0
    shorter, longer = (a, b) if len(a) <= len(b) else (b, a)
    m = SequenceMatcher(None, shorter, longer).find_longest_match(0, len(shorter), 0, len(longer))
    return (m.size / len(shorter)) * 100.0


def normalize_text(text: str) -> str:
    """Lowercase (Turkish-aware), strip punctuation, and collapse whitespace."""
    lowered = text.replace("İ", "i").replace("I", "ı").lower()
    no_punct = _PUNCT_RE.sub(" ", lowered)
    return _SPACE_RE.sub(" ", no_punct).strip()


def quote_exists_in_text(
    quote: str,
    source_text: str,
    fuzzy_threshold: int = 85,
) -> bool:
    """Verify quote appears in source_text via normalized substring or fuzzy match."""
    norm_quote = normalize_text(quote)
    norm_source = normalize_text(source_text)
    if not norm_quote or len(norm_quote) < 4:
        return False
    if norm_quote in norm_source:
        return True
    return _partial_ratio(norm_quote, norm_source) >= fuzzy_threshold


def find_quote_start_sec(
    quote: str,
    segments: list[TranscriptSegment],
    fallback_sec: float = 0.0,
) -> float:
    """Anchor a verified quote to the most likely Whisper segment start_sec."""
    norm_quote = normalize_text(quote)
    if not norm_quote or not segments:
        return fallback_sec

    best_score = -1.0
    best_sec = fallback_sec
    for seg in segments:
        norm_seg = normalize_text(seg.text)
        if not norm_seg:
            continue
        if norm_quote in norm_seg or norm_seg in norm_quote:
            return seg.start_sec
        score = _partial_ratio(norm_quote, norm_seg)
        if score > best_score:
            best_score = score
            best_sec = seg.start_sec

    return best_sec if best_score >= 70 else fallback_sec


def verify_chunk_analysis(
    analysis: ChunkAnalysisOut,
    chunk_text: str,
    segments: list[TranscriptSegment],
) -> ChunkAnalysisOut:
    """Filter out hallucinated concepts/actions and snap timestamps to Whisper segments."""
    verified_concepts: list[ConceptOut] = []
    for c in analysis.concepts:
        if quote_exists_in_text(c.source_quote, chunk_text):
            snapped_sec = find_quote_start_sec(c.source_quote, segments, c.start_sec)
            verified_concepts.append(c.model_copy(update={"start_sec": snapped_sec}))

    verified_actions: list[ActionOut] = []
    for a in analysis.actions:
        if quote_exists_in_text(a.source_quote, chunk_text):
            snapped_sec = find_quote_start_sec(a.source_quote, segments, a.start_sec)
            verified_actions.append(a.model_copy(update={"start_sec": snapped_sec}))

    return ChunkAnalysisOut(
        summary=analysis.summary,
        concepts=verified_concepts,
        actions=verified_actions,
    )
