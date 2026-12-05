import subprocess
from pathlib import Path

import pytest

from app.pipeline.ingest import (
    IngestError,
    compute_sha256,
    convert_to_wav_16k_mono,
    probe_media,
    sanitize_filename,
)


def test_sanitize_filename_prevents_path_traversal() -> None:
    assert sanitize_filename("../../etc/passwd") == "passwd"
    assert sanitize_filename("ders 01 (final).mp4") == "ders_01__final_.mp4"
    assert sanitize_filename("...") == "upload.bin"


def test_compute_sha256_is_deterministic(tmp_path: Path) -> None:
    f = tmp_path / "sample.bin"
    f.write_bytes(b"lecture-assistant")
    h1 = compute_sha256(f)
    h2 = compute_sha256(f)
    assert h1 == h2
    assert len(h1) == 64


def test_probe_and_convert_wav_with_ffmpeg(tmp_path: Path) -> None:
    src = tmp_path / "src_stereo.wav"
    subprocess.run(
        [
            "ffmpeg",
            "-y",
            "-f",
            "lavfi",
            "-i",
            "anullsrc=r=44100:cl=stereo",
            "-t",
            "1",
            str(src),
        ],
        check=True,
        capture_output=True,
    )

    info = probe_media(src, max_duration_sec=10)
    assert info.has_audio is True
    assert info.duration_sec == pytest.approx(1.0, abs=0.2)

    out = tmp_path / "out_16k_mono.wav"
    convert_to_wav_16k_mono(src, out)
    assert out.exists()

    with pytest.raises(IngestError):
        probe_media(src, max_duration_sec=0)


def test_probe_rejects_non_media_file(tmp_path: Path) -> None:
    bad = tmp_path / "fake.mp4"
    bad.write_text("not a video", encoding="utf-8")
    with pytest.raises(IngestError):
        probe_media(bad)
