import logging
import time
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class TranscriptSegment:
    order_idx: int
    start_sec: float
    end_sec: float
    text: str


@lru_cache(maxsize=2)
def _get_model(model_size: str, device: str, compute_type: str):
    from faster_whisper import WhisperModel

    return WhisperModel(model_size, device=device, compute_type=compute_type)


def transcribe_audio(
    audio_path: Path,
    model_size: str = "small",
    device: str = "cpu",
    compute_type: str = "int8",
) -> tuple[str, list[TranscriptSegment]]:
    """Transcribe 16 kHz mono WAV using faster-whisper with VAD and auto language detection."""
    t0 = time.perf_counter()
    model = _get_model(model_size, device, compute_type)
    segments_iter, info = model.transcribe(
        str(audio_path),
        vad_filter=True,
        vad_parameters={"min_silence_duration_ms": 500},
    )

    segments: list[TranscriptSegment] = []
    for idx, seg in enumerate(segments_iter):
        text = seg.text.strip()
        if not text:
            continue
        segments.append(
            TranscriptSegment(
                order_idx=len(segments),
                start_sec=round(float(seg.start), 2),
                end_sec=round(float(seg.end), 2),
                text=text,
            )
        )

    duration_ms = int((time.perf_counter() - t0) * 1000)
    logger.info(
        "Transcription finished",
        extra={"stage": "transcribe", "duration_ms": duration_ms},
    )
    return info.language or "unknown", segments
