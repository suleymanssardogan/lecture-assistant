import re

from app.pipeline.transcribe import TranscriptSegment

_SRT_VTT_TS_RE = re.compile(
    r"(?:(\d{1,2}):)?(\d{2}):(\d{2})[,.](\d{3})\s*-->\s*(?:(\d{1,2}):)?(\d{2}):(\d{2})[,.](\d{3})"
)
_INLINE_TS_RE = re.compile(r"^\[?(?:(\d{1,2}):)?(\d{2}):(\d{2})\]?\s+(.*)$")


def _to_seconds(h: str | None, m: str, s: str, ms: str = "0") -> float:
    hours = int(h) if h else 0
    return round(hours * 3600 + int(m) * 60 + int(s) + int(ms) / 1000.0, 2)


def parse_transcript_text(raw_text: str) -> list[TranscriptSegment]:
    """Parse SRT, VTT, timestamped lines ([MM:SS] ...), or plain text into TranscriptSegments."""
    text = raw_text.strip()
    if not text:
        return []

    # 1. Try SRT / VTT cue blocks
    if "-->" in text:
        segments: list[TranscriptSegment] = []
        blocks = re.split(r"\r?\n\s*\r?\n", text)
        for block in blocks:
            lines = [ln.strip() for ln in block.splitlines() if ln.strip()]
            if not lines or lines[0].upper().startswith("WEBVTT"):
                continue
            ts_idx = next((i for i, ln in enumerate(lines) if "-->" in ln), None)
            if ts_idx is None:
                continue
            m = _SRT_VTT_TS_RE.search(lines[ts_idx])
            if not m:
                continue
            start_sec = _to_seconds(m.group(1), m.group(2), m.group(3), m.group(4))
            end_sec = _to_seconds(m.group(5), m.group(6), m.group(7), m.group(8))
            body = re.sub(r"<[^>]+>", "", " ".join(lines[ts_idx + 1 :])).strip()
            if body:
                segments.append(
                    TranscriptSegment(
                        order_idx=len(segments),
                        start_sec=start_sec,
                        end_sec=max(end_sec, start_sec),
                        text=body,
                    )
                )
        if segments:
            return segments

    # 2. Try line-by-line [MM:SS] or plain lines
    segments = []
    for line in text.splitlines():
        line = line.strip()
        if not line:
            continue
        m_inline = _INLINE_TS_RE.match(line)
        if m_inline:
            start_sec = _to_seconds(m_inline.group(1), m_inline.group(2), m_inline.group(3))
            body = m_inline.group(4).strip()
            if body:
                segments.append(
                    TranscriptSegment(
                        order_idx=len(segments),
                        start_sec=start_sec,
                        end_sec=start_sec + 5.0,
                        text=body,
                    )
                )
        else:
            # Plain text fallback: split long paragraphs into ~30-word segments
            words = line.split()
            for i in range(0, len(words), 30):
                chunk = " ".join(words[i : i + 30])
                idx = len(segments)
                segments.append(
                    TranscriptSegment(
                        order_idx=idx,
                        start_sec=float(idx * 10),
                        end_sec=float((idx + 1) * 10),
                        text=chunk,
                    )
                )
    return segments
