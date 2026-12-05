import sys
import types
from datetime import date

from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

from app.db.models import Action, Base, Concept, Job, JobStatus, Lecture, Section
from app.export.markdown import render_lecture_markdown
from app.llm.client import LLMClient
from app.llm.schemas import FlashcardOut, QuizQuestionOut, StudyMaterialOut


def _setup_test_app(tmp_path):
    # Provide a lightweight Celery stub if celery is not installed in bare local env
    if "celery" not in sys.modules:
        celery_mod = types.ModuleType("celery")

        class _FakeTask:
            def __init__(self, fn):
                self.fn = fn
                self.delay_calls = []

            def __call__(self, *args, **kwargs):
                return self.fn(*args, **kwargs)

            def delay(self, *args, **kwargs):
                self.delay_calls.append((args, kwargs))
                return None

            def s(self, *args, **kwargs):
                return (self.fn.__name__, args, kwargs)

        class _FakeCelery:
            def __init__(self, *args, **kwargs):
                self.conf = {}

            def task(self, *args, **kwargs):
                return lambda fn: _FakeTask(fn)

        celery_mod.Celery = _FakeCelery
        celery_mod.chord = lambda header: (lambda cb: None)
        sys.modules["celery"] = celery_mod

    from app.db.session import get_db
    from app.main import app, get_llm_client

    db_path = tmp_path / "test_api.db"
    engine = create_engine(f"sqlite:///{db_path}", connect_args={"check_same_thread": False}, future=True)
    Base.metadata.create_all(bind=engine)
    TestingSession = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)

    def _override_db():
        db = TestingSession()
        try:
            yield db
        finally:
            db.close()

    class _FakeLLMProvider:
        def chat_json(self, system_prompt, user_prompt, model, temperature=0.1):
            mat = StudyMaterialOut(
                flashcards=[FlashcardOut(front="BFS nedir?", back="Genişlik öncelikli arama")],
                quiz=[
                    QuizQuestionOut(
                        question="BFS hangi veri yapısını kullanır?",
                        options=["Stack", "Queue", "Heap", "Tree"],
                        correct_index=1,
                        explanation="BFS kuyruk (Queue) kullanır.",
                    )
                ],
            )
            return mat.model_dump_json(), 100, 80

    app.dependency_overrides[get_db] = _override_db
    app.dependency_overrides[get_llm_client] = lambda: LLMClient(provider=_FakeLLMProvider(), model="test")
    return app, TestingSession


def test_markdown_export_and_api_endpoints(tmp_path) -> None:
    app, TestingSession = _setup_test_app(tmp_path)

    with TestingSession() as db:
        lec = Lecture(
            id="lec-1",
            title="Algoritmalar - Hafta 3",
            file_path="/tmp/alg3.mp4",
            file_hash="d" * 64,
            duration_sec=185.0,
            language="tr",
            recorded_at=date(2026, 12, 2),
        )
        db.add(lec)
        db.flush()
        db.add(Job(id="job-1", lecture_id=lec.id, status=JobStatus.DONE.value, stage="done"))
        db.add(Section(lecture_id=lec.id, order_idx=0, start_sec=0.0, end_sec=120.0, summary="BFS giriş."))
        db.add(
            Concept(
                lecture_id=lec.id,
                term="BFS",
                definition="Genişlik öncelikli arama",
                source_start_sec=15.0,
                source_quote="genişlik öncelikli arama",
            )
        )
        action = Action(
            id="act-1",
            lecture_id=lec.id,
            kind="odev",
            text="Lab 2 teslimi",
            due_text="gelecek perşembe",
            due_date=date(2026, 12, 10),
            source_start_sec=90.0,
            source_quote="lab 2 gelecek perşembe",
            approved=False,
        )
        db.add(action)
        db.commit()

        md = render_lecture_markdown(lec, lec.sections, lec.concepts, lec.actions)
        assert "# Algoritmalar - Hafta 3" in md
        assert "**BFS**" in md
        assert "[ODEV]" in md

    client = TestClient(app)

    detail = client.get("/lectures/lec-1")
    assert detail.status_code == 200
    assert detail.json()["title"] == "Algoritmalar - Hafta 3"
    assert len(detail.json()["actions"]) == 1

    patched = client.patch("/lectures/lec-1/actions/act-1", json={"approved": True})
    assert patched.status_code == 200
    assert patched.json()["approved"] is True

    md_resp = client.get("/lectures/lec-1/export/markdown")
    assert md_resp.status_code == 200
    assert "- [x] **[ODEV]** Lab 2 teslimi" in md_resp.text

    notion_preview = client.post("/lectures/lec-1/export/notion", json={"confirm": False})
    assert notion_preview.status_code == 200
    assert notion_preview.json()["preview"] is True

    quiz_resp = client.post("/lectures/lec-1/quiz")
    assert quiz_resp.status_code == 200
    assert quiz_resp.json()["quiz"][0]["correct_index"] == 1

    app.dependency_overrides.clear()


def test_job_retry_resumes_from_failed_stage(tmp_path) -> None:
    app, TestingSession = _setup_test_app(tmp_path)
    from app.tasks import chunk_and_dispatch, transcribe_lecture

    with TestingSession() as db:
        lec = Lecture(id="lec-2", title="Test", file_path="/tmp/t.mp4", file_hash="e" * 64)
        db.add(lec)
        db.flush()
        db.add(
            Job(
                id="job-failed",
                lecture_id=lec.id,
                status=JobStatus.FAILED.value,
                stage="analyze",
                error="timeout",
            )
        )
        db.commit()

    client = TestClient(app)
    resp = client.post("/jobs/job-failed/retry")
    assert resp.status_code == 200
    assert resp.json()["resumed_from"] == "analyze"
    assert len(chunk_and_dispatch.delay_calls) == 1
    assert len(transcribe_lecture.delay_calls) == 0

    app.dependency_overrides.clear()
