from fastapi.testclient import TestClient

from app.pipeline.transcript_import import parse_transcript_text
from tests.test_phase3_api_and_export import _setup_test_app


def test_parse_srt_and_vtt_and_inline_timestamps() -> None:
    srt = (
        "1\n"
        "00:01:10,500 --> 00:01:15,000\n"
        "Bugün sprint kararlarını alıyoruz.\n\n"
        "2\n"
        "00:02:00,000 --> 00:02:08,000\n"
        "Ödev gelecek perşembe teslim.\n"
    )
    segs = parse_transcript_text(srt)
    assert len(segs) == 2
    assert segs[0].start_sec == 70.5
    assert segs[1].start_sec == 120.0

    inline = "[00:15] İlk madde\n[01:02:05] İkinci madde"
    segs2 = parse_transcript_text(inline)
    assert len(segs2) == 2
    assert segs2[0].start_sec == 15.0
    assert segs2[1].start_sec == 3725.0


def test_upload_transcript_endpoint_skips_whisper(tmp_path) -> None:
    app, _ = _setup_test_app(tmp_path)
    from app.tasks import chunk_and_dispatch, transcribe_lecture

    transcribe_lecture.delay_calls.clear()
    chunk_and_dispatch.delay_calls.clear()

    client = TestClient(app)
    resp = client.post(
        "/lectures/transcript",
        data={
            "title": "Haftalık Sync",
            "session_type": "toplanti",
            "transcript_text": "[00:10] API embedding kullanmaya karar verdik.",
        },
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["segments_count"] == 1
    assert len(chunk_and_dispatch.delay_calls) == 1
    assert len(transcribe_lecture.delay_calls) == 0

    app.dependency_overrides.clear()
