import hashlib
import json
import re
import subprocess
from dataclasses import dataclass
from pathlib import Path


class IngestError(Exception):
    """Raised when uploaded media fails validation or conversion."""


@dataclass(frozen=True)
class MediaInfo:
    duration_sec: float
    has_audio: bool
    format_name: str


def sanitize_filename(filename: str) -> str:
    """Strip directory components and unsafe characters from an uploaded filename."""
    base = Path(filename).name
    cleaned = re.sub(r"[^A-Za-z0-9._-]", "_", base).strip("._")
    return cleaned or "upload.bin"


def compute_sha256(file_path: Path, chunk_size: int = 1024 * 1024) -> str:
    """Compute SHA-256 hex digest of a file without loading it all into memory."""
    digest = hashlib.sha256()
    with file_path.open("rb") as f:
        while chunk := f.read(chunk_size):
            digest.update(chunk)
    return digest.hexdigest()


def probe_media(file_path: Path, max_duration_sec: int | None = None) -> MediaInfo:
    """Validate media content using ffprobe (not file extension) and extract duration."""
    cmd = [
        "ffprobe",
        "-v",
        "error",
        "-show_format",
        "-show_streams",
        "-of",
        "json",
        str(file_path),
    ]
    result = subprocess.run(cmd, capture_output=True, text=True, check=False)
    if result.returncode != 0:
        raise IngestError(f"ffprobe failed: {result.stderr.strip()}")

    try:
        data = json.loads(result.stdout)
    except json.JSONDecodeError as exc:
        raise IngestError("Invalid ffprobe output") from exc

    streams = data.get("streams", [])
    has_audio = any(s.get("codec_type") == "audio" for s in streams)
    if not has_audio:
        raise IngestError("Uploaded file contains no audio stream")

    fmt = data.get("format", {})
    duration_raw = fmt.get("duration")
    if duration_raw is None:
        raise IngestError("Could not determine media duration")

    duration_sec = float(duration_raw)
    if duration_sec <= 0:
        raise IngestError("Media duration must be positive")
    if max_duration_sec is not None and duration_sec > max_duration_sec:
        raise IngestError(
            f"Media duration ({duration_sec:.1f}s) exceeds limit ({max_duration_sec}s)"
        )

    return MediaInfo(
        duration_sec=duration_sec,
        has_audio=has_audio,
        format_name=str(fmt.get("format_name", "unknown")),
    )


def convert_to_wav_16k_mono(input_path: Path, output_path: Path) -> Path:
    """Convert any supported audio/video file to 16 kHz mono 16-bit PCM WAV."""
    output_path.parent.mkdir(parents=True, exist_ok=True)
    cmd = [
        "ffmpeg",
        "-y",
        "-i",
        str(input_path),
        "-vn",
        "-ac",
        "1",
        "-ar",
        "16000",
        "-c:a",
        "pcm_s16le",
        str(output_path),
    ]
    result = subprocess.run(cmd, capture_output=True, text=True, check=False)
    if result.returncode != 0:
        raise IngestError(f"ffmpeg conversion failed: {result.stderr.strip()}")
    return output_path
