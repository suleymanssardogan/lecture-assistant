import uuid
from dataclasses import dataclass

from app.pipeline.transcribe import TranscriptSegment


@dataclass(frozen=True)
class ChunkData:
    id: str
    order_idx: int
    start_sec: float
    end_sec: float
    text: str


def estimate_tokens(text: str) -> int:
    """Fast multilingual token estimate (~1.35 tokens per whitespace-delimited word)."""
    words = text.split()
    if not words:
        return 0
    return max(1, int(len(words) * 1.35))


def build_chunks(
    segments: list[TranscriptSegment],
    target_tokens: int = 900,
    overlap_ratio: float = 0.12,
) -> list[ChunkData]:
    """Group timestamped segments into overlapping token windows preserving timestamps."""
    if not segments:
        return []

    overlap_tokens = max(0, int(target_tokens * overlap_ratio))
    chunks: list[ChunkData] = []
    i = 0
    n = len(segments)

    while i < n:
        window: list[TranscriptSegment] = []
        acc_tokens = 0
        j = i

        while j < n:
            seg = segments[j]
            seg_tokens = estimate_tokens(seg.text)
            if window and acc_tokens + seg_tokens > target_tokens:
                break
            window.append(seg)
            acc_tokens += seg_tokens
            j += 1

        chunk_text = " ".join(s.text for s in window)
        chunks.append(
            ChunkData(
                id=str(uuid.uuid4()),
                order_idx=len(chunks),
                start_sec=window[0].start_sec,
                end_sec=window[-1].end_sec,
                text=chunk_text,
            )
        )

        if j >= n:
            break

        # Step backwards from j to retain ~overlap_tokens for the next window
        back_tokens = 0
        next_i = j
        while next_i > i + 1 and back_tokens < overlap_tokens:
            next_i -= 1
            back_tokens += estimate_tokens(segments[next_i].text)

        i = max(i + 1, next_i)

    return chunks
