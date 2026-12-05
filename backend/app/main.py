import shutil
import uuid
from contextlib import asynccontextmanager
from datetime import date
from pathlib import Path

from fastapi import Depends, FastAPI, File, Form, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, PlainTextResponse
from pydantic import BaseModel
from sqlalchemy import select, text
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.logging import setup_logging
from app.db.models import (
    Action,
    Base,
    Concept,
    Job,
    JobStatus,
    LLMCall,
    Lecture,
    Section,
    Segment,
)
from app.db.session import engine, get_db
from app.export.markdown import render_lecture_markdown
from app.export.notion import NotionExportError, export_to_notion
from app.llm.client import LLMClient
from app.llm.prompts import STUDY_MATERIAL_SYSTEM
from app.llm.schemas import QAAnswerOut, StudyMaterialOut
from app.pipeline.index import OpenAIEmbeddingProvider
from app.pipeline.ingest import (
    IngestError,
    compute_sha256,
    convert_to_wav_16k_mono,
    probe_media,
    sanitize_filename,
)
from app.pipeline.transcript_import import parse_transcript_text
from app.qa.service import answer_global_question, answer_question
from app.tasks import chunk_and_dispatch, dispatch_retry_for_job, transcribe_lecture

setup_logging(settings.log_level)


@asynccontextmanager
async def lifespan(_: FastAPI):
    settings.upload_dir.mkdir(parents=True, exist_ok=True)
    settings.audio_dir.mkdir(parents=True, exist_ok=True)
    Base.metadata.create_all(bind=engine)
    yield


app = FastAPI(title="Ders/Sunum Asistani API", version="0.2.0", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000", "http://127.0.0.1:3000"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


class ActionPatchIn(BaseModel):
    approved: bool | None = None
    text: str | None = None
    due_date: date | None = None


class AskIn(BaseModel):
    question: str


class NotionExportIn(BaseModel):
    confirm: bool = False


def get_qdrant_client():
    from qdrant_client import QdrantClient

    return QdrantClient(url=settings.qdrant_url)


def get_llm_client() -> LLMClient:
    return LLMClient()


def get_embedder() -> OpenAIEmbeddingProvider:
    return OpenAIEmbeddingProvider()


@app.get("/health")
def health() -> dict:
    return {"status": "ok"}


@app.get("/ready")
def ready(db: Session = Depends(get_db)) -> dict:
    db.execute(text("SELECT 1"))
    return {"status": "ready"}


@app.post("/lectures")
def upload_lecture(
    file: UploadFile = File(...),
    title: str | None = Form(default=None),
    session_type: str = Form(default="genel"),
    recorded_at: date | None = Form(default=None),
    db: Session = Depends(get_db),
) -> dict:
    safe_name = sanitize_filename(file.filename or "lecture.bin")
    lecture_id = str(uuid.uuid4())
    raw_path = settings.upload_dir / f"{lecture_id}_{safe_name}"
    raw_path.parent.mkdir(parents=True, exist_ok=True)

    max_bytes = settings.max_upload_mb * 1024 * 1024
    written = 0
    try:
        with raw_path.open("wb") as out:
            while chunk := file.file.read(1024 * 1024):
                written += len(chunk)
                if written > max_bytes:
                    raise HTTPException(
                        status_code=413,
                        detail=f"File exceeds {settings.max_upload_mb} MB limit",
                    )
                out.write(chunk)

        file_hash = compute_sha256(raw_path)
        existing = db.scalar(select(Lecture).where(Lecture.file_hash == file_hash))
        if existing is not None:
            raw_path.unlink(missing_ok=True)
            latest_job = db.scalar(
                select(Job)
                .where(Job.lecture_id == existing.id)
                .order_by(Job.created_at.desc())
                .limit(1)
            )
            return {
                "lecture_id": existing.id,
                "job_id": latest_job.id if latest_job else None,
                "deduplicated": True,
            }

        info = probe_media(raw_path, max_duration_sec=settings.max_duration_sec)
        wav_path = settings.audio_dir / f"{lecture_id}.wav"
        convert_to_wav_16k_mono(raw_path, wav_path)

        lecture = Lecture(
            id=lecture_id,
            title=title or safe_name,
            session_type=session_type,
            file_path=str(raw_path),
            audio_path=str(wav_path),
            file_hash=file_hash,
            duration_sec=info.duration_sec,
            recorded_at=recorded_at,
        )
        job = Job(
            id=str(uuid.uuid4()),
            lecture_id=lecture.id,
            status=JobStatus.QUEUED.value,
            stage="transcribe",
        )
        db.add_all([lecture, job])
        db.commit()

        transcribe_lecture.delay(job.id)
        return {
            "lecture_id": lecture.id,
            "job_id": job.id,
            "deduplicated": False,
        }
    except IngestError as exc:
        raw_path.unlink(missing_ok=True)
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception:
        raw_path.unlink(missing_ok=True)
        raise


@app.post("/lectures/transcript")
def upload_transcript(
    transcript_text: str | None = Form(default=None),
    file: UploadFile | None = File(default=None),
    title: str | None = Form(default=None),
    session_type: str = Form(default="toplanti"),
    language: str = Form(default="tr"),
    recorded_at: date | None = Form(default=None),
    db: Session = Depends(get_db),
) -> dict:
    """Import an existing transcript (.txt, .srt, .vtt or pasted text) and skip Whisper."""
    import hashlib

    raw_text = transcript_text or ""
    if file is not None:
        raw_bytes = file.file.read(5 * 1024 * 1024)  # 5 MB limit for text transcripts
        raw_text = raw_bytes.decode("utf-8", errors="replace")

    segments = parse_transcript_text(raw_text)
    if not segments:
        raise HTTPException(status_code=400, detail="Transcript is empty or could not be parsed")

    text_hash = hashlib.sha256(raw_text.strip().encode("utf-8")).hexdigest()
    existing = db.scalar(select(Lecture).where(Lecture.file_hash == text_hash))
    if existing is not None:
        latest_job = db.scalar(
            select(Job)
            .where(Job.lecture_id == existing.id)
            .order_by(Job.created_at.desc())
            .limit(1)
        )
        return {
            "lecture_id": existing.id,
            "job_id": latest_job.id if latest_job else None,
            "deduplicated": True,
        }

    lecture_id = str(uuid.uuid4())
    duration_sec = segments[-1].end_sec if segments else 0.0
    lecture = Lecture(
        id=lecture_id,
        title=title or (file.filename if file and file.filename else "Transkript Kaydı"),
        session_type=session_type,
        file_path="",
        audio_path=None,
        file_hash=text_hash,
        duration_sec=duration_sec,
        language=language,
        recorded_at=recorded_at,
    )
    job = Job(
        id=str(uuid.uuid4()),
        lecture_id=lecture.id,
        status=JobStatus.ANALYZING.value,
        stage="analyze",
    )
    db.add_all([lecture, job])
    db.add_all(
        [
            Segment(
                lecture_id=lecture.id,
                order_idx=s.order_idx,
                start_sec=s.start_sec,
                end_sec=s.end_sec,
                text=s.text,
            )
            for s in segments
        ]
    )
    db.commit()

    chunk_and_dispatch.delay(job.id)
    return {
        "lecture_id": lecture.id,
        "job_id": job.id,
        "deduplicated": False,
        "segments_count": len(segments),
    }


@app.get("/lectures")
def list_lectures(db: Session = Depends(get_db)) -> list[dict]:
    lectures = db.scalars(select(Lecture).order_by(Lecture.created_at.desc())).all()
    results = []
    for lec in lectures:
        latest_job = db.scalar(
            select(Job)
            .where(Job.lecture_id == lec.id)
            .order_by(Job.created_at.desc())
            .limit(1)
        )
        results.append(
            {
                "id": lec.id,
                "title": lec.title,
                "session_type": lec.session_type,
                "duration_sec": lec.duration_sec,
                "language": lec.language,
                "recorded_at": lec.recorded_at.isoformat() if lec.recorded_at else None,
                "created_at": lec.created_at.isoformat(),
                "status": latest_job.status if latest_job else None,
                "job_id": latest_job.id if latest_job else None,
            }
        )
    return results


@app.get("/lectures/{lecture_id}")
def get_lecture_detail(lecture_id: str, db: Session = Depends(get_db)) -> dict:
    lecture = db.get(Lecture, lecture_id)
    if lecture is None:
        raise HTTPException(status_code=404, detail="Lecture not found")

    latest_job = db.scalar(
        select(Job)
        .where(Job.lecture_id == lecture_id)
        .order_by(Job.created_at.desc())
        .limit(1)
    )
    sections = db.scalars(
        select(Section)
        .where(Section.lecture_id == lecture_id)
        .order_by(Section.order_idx.asc())
    ).all()
    concepts = db.scalars(
        select(Concept)
        .where(Concept.lecture_id == lecture_id)
        .order_by(Concept.source_start_sec.asc())
    ).all()
    actions = db.scalars(
        select(Action)
        .where(Action.lecture_id == lecture_id)
        .order_by(Action.source_start_sec.asc())
    ).all()

    llm_stats = {"calls": 0, "input_tokens": 0, "output_tokens": 0, "duration_ms": 0}
    if latest_job is not None:
        calls = db.scalars(select(LLMCall).where(LLMCall.job_id == latest_job.id)).all()
        llm_stats = {
            "calls": len(calls),
            "input_tokens": sum(c.input_tokens for c in calls),
            "output_tokens": sum(c.output_tokens for c in calls),
            "duration_ms": sum(c.duration_ms for c in calls),
        }

    return {
        "id": lecture.id,
        "title": lecture.title,
        "session_type": lecture.session_type,
        "duration_sec": lecture.duration_sec,
        "language": lecture.language,
        "recorded_at": lecture.recorded_at.isoformat() if lecture.recorded_at else None,
        "created_at": lecture.created_at.isoformat(),
        "job": {
            "id": latest_job.id,
            "status": latest_job.status,
            "stage": latest_job.stage,
            "error": latest_job.error,
        }
        if latest_job
        else None,
        "sections": [
            {
                "id": s.id,
                "order_idx": s.order_idx,
                "start_sec": s.start_sec,
                "end_sec": s.end_sec,
                "summary": s.summary,
            }
            for s in sections
        ],
        "concepts": [
            {
                "id": c.id,
                "term": c.term,
                "definition": c.definition,
                "source_start_sec": c.source_start_sec,
                "source_quote": c.source_quote,
            }
            for c in concepts
        ],
        "actions": [
            {
                "id": a.id,
                "kind": a.kind,
                "text": a.text,
                "due_text": a.due_text,
                "due_date": a.due_date.isoformat() if a.due_date else None,
                "source_start_sec": a.source_start_sec,
                "source_quote": a.source_quote,
                "approved": a.approved,
            }
            for a in actions
        ],
        "llm_stats": llm_stats,
    }


@app.get("/jobs/{job_id}")
def get_job(job_id: str, db: Session = Depends(get_db)) -> dict:
    job = db.get(Job, job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="Job not found")
    return {
        "id": job.id,
        "lecture_id": job.lecture_id,
        "status": job.status,
        "stage": job.stage,
        "error": job.error,
        "started_at": job.started_at.isoformat() if job.started_at else None,
        "finished_at": job.finished_at.isoformat() if job.finished_at else None,
    }


@app.post("/jobs/{job_id}/retry")
def retry_job(job_id: str, db: Session = Depends(get_db)) -> dict:
    job = db.get(Job, job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="Job not found")
    if job.status != JobStatus.FAILED.value:
        raise HTTPException(status_code=409, detail="Only failed jobs can be retried")

    job.status = JobStatus.QUEUED.value
    job.error = None
    db.commit()

    resumed_stage = dispatch_retry_for_job(job)
    return {"job_id": job.id, "resumed_from": resumed_stage, "status": job.status}


@app.get("/lectures/{lecture_id}/media")
def get_lecture_media(lecture_id: str, db: Session = Depends(get_db)):
    lecture = db.get(Lecture, lecture_id)
    if lecture is None:
        raise HTTPException(status_code=404, detail="Lecture not found")
    path = Path(lecture.file_path) if lecture.file_path else None
    if not path or not path.is_file():
        audio = Path(lecture.audio_path) if lecture.audio_path else None
        if audio and audio.is_file():
            return FileResponse(audio)
        raise HTTPException(status_code=404, detail="Media file not found")
    return FileResponse(path)


@app.get("/lectures/{lecture_id}/transcript")
def get_transcript(lecture_id: str, db: Session = Depends(get_db)) -> dict:
    lecture = db.get(Lecture, lecture_id)
    if lecture is None:
        raise HTTPException(status_code=404, detail="Lecture not found")
    segments = db.scalars(
        select(Segment)
        .where(Segment.lecture_id == lecture_id)
        .order_by(Segment.order_idx.asc())
    ).all()
    return {
        "lecture_id": lecture.id,
        "language": lecture.language,
        "segments": [
            {
                "order_idx": s.order_idx,
                "start_sec": s.start_sec,
                "end_sec": s.end_sec,
                "text": s.text,
            }
            for s in segments
        ],
    }


@app.get("/lectures/{lecture_id}/actions")
def list_actions(lecture_id: str, db: Session = Depends(get_db)) -> list[dict]:
    lecture = db.get(Lecture, lecture_id)
    if lecture is None:
        raise HTTPException(status_code=404, detail="Lecture not found")
    actions = db.scalars(
        select(Action)
        .where(Action.lecture_id == lecture_id)
        .order_by(Action.source_start_sec.asc())
    ).all()
    return [
        {
            "id": a.id,
            "kind": a.kind,
            "text": a.text,
            "due_text": a.due_text,
            "due_date": a.due_date.isoformat() if a.due_date else None,
            "source_start_sec": a.source_start_sec,
            "source_quote": a.source_quote,
            "approved": a.approved,
        }
        for a in actions
    ]


@app.patch("/lectures/{lecture_id}/actions/{action_id}")
def patch_action(
    lecture_id: str,
    action_id: str,
    body: ActionPatchIn,
    db: Session = Depends(get_db),
) -> dict:
    action = db.scalar(
        select(Action).where(Action.id == action_id, Action.lecture_id == lecture_id)
    )
    if action is None:
        raise HTTPException(status_code=404, detail="Action not found")

    if body.approved is not None:
        action.approved = body.approved
    if body.text is not None:
        action.text = body.text
    if body.due_date is not None:
        action.due_date = body.due_date
    db.commit()

    return {
        "id": action.id,
        "kind": action.kind,
        "text": action.text,
        "due_date": action.due_date.isoformat() if action.due_date else None,
        "approved": action.approved,
    }


@app.post("/ask", response_model=QAAnswerOut)
def ask_all_lectures(
    body: AskIn,
    db: Session = Depends(get_db),
    qdrant=Depends(get_qdrant_client),
    embedder: OpenAIEmbeddingProvider = Depends(get_embedder),
    llm: LLMClient = Depends(get_llm_client),
) -> QAAnswerOut:
    return answer_global_question(
        question=body.question,
        db=db,
        qdrant=qdrant,
        embedder=embedder,
        llm=llm,
    )


@app.post("/lectures/{lecture_id}/ask", response_model=QAAnswerOut)
def ask_lecture(
    lecture_id: str,
    body: AskIn,
    db: Session = Depends(get_db),
    qdrant=Depends(get_qdrant_client),
    embedder: OpenAIEmbeddingProvider = Depends(get_embedder),
    llm: LLMClient = Depends(get_llm_client),
) -> QAAnswerOut:
    lecture = db.get(Lecture, lecture_id)
    if lecture is None:
        raise HTTPException(status_code=404, detail="Lecture not found")
    return answer_question(
        lecture_id=lecture_id,
        question=body.question,
        db=db,
        qdrant=qdrant,
        embedder=embedder,
        llm=llm,
    )


@app.post("/lectures/{lecture_id}/quiz", response_model=StudyMaterialOut)
def generate_quiz(
    lecture_id: str,
    db: Session = Depends(get_db),
    llm: LLMClient = Depends(get_llm_client),
) -> StudyMaterialOut:
    lecture = db.get(Lecture, lecture_id)
    if lecture is None:
        raise HTTPException(status_code=404, detail="Lecture not found")

    sections = db.scalars(
        select(Section)
        .where(Section.lecture_id == lecture_id)
        .order_by(Section.order_idx.asc())
    ).all()
    concepts = db.scalars(
        select(Concept).where(Concept.lecture_id == lecture_id)
    ).all()
    if not sections and not concepts:
        raise HTTPException(status_code=400, detail="Lecture has not been analyzed yet")

    summary_text = "\n".join(f"- {s.summary}" for s in sections)
    concept_text = "\n".join(f"- {c.term}: {c.definition}" for c in concepts)
    user_prompt = (
        f"Ders: {lecture.title}\n\n"
        f"Bölüm Özetleri:\n{summary_text}\n\n"
        f"Kavramlar:\n{concept_text}"
    )
    return llm.generate_structured(
        system_prompt=STUDY_MATERIAL_SYSTEM,
        user_prompt=user_prompt,
        response_model=StudyMaterialOut,
        stage="quiz",
    )


@app.get("/lectures/{lecture_id}/export/markdown", response_class=PlainTextResponse)
def export_markdown(lecture_id: str, db: Session = Depends(get_db)) -> str:
    lecture = db.get(Lecture, lecture_id)
    if lecture is None:
        raise HTTPException(status_code=404, detail="Lecture not found")
    sections = list(
        db.scalars(
            select(Section)
            .where(Section.lecture_id == lecture_id)
            .order_by(Section.order_idx.asc())
        ).all()
    )
    concepts = list(
        db.scalars(
            select(Concept)
            .where(Concept.lecture_id == lecture_id)
            .order_by(Concept.source_start_sec.asc())
        ).all()
    )
    actions = list(
        db.scalars(
            select(Action)
            .where(Action.lecture_id == lecture_id)
            .order_by(Action.source_start_sec.asc())
        ).all()
    )
    return render_lecture_markdown(lecture, sections, concepts, actions)


@app.post("/lectures/{lecture_id}/export/notion")
def export_notion_endpoint(
    lecture_id: str,
    body: NotionExportIn,
    db: Session = Depends(get_db),
) -> dict:
    lecture = db.get(Lecture, lecture_id)
    if lecture is None:
        raise HTTPException(status_code=404, detail="Lecture not found")

    sections = list(
        db.scalars(
            select(Section)
            .where(Section.lecture_id == lecture_id)
            .order_by(Section.order_idx.asc())
        ).all()
    )
    concepts = list(
        db.scalars(
            select(Concept)
            .where(Concept.lecture_id == lecture_id)
            .order_by(Concept.source_start_sec.asc())
        ).all()
    )
    actions = list(
        db.scalars(
            select(Action)
            .where(Action.lecture_id == lecture_id)
            .order_by(Action.source_start_sec.asc())
        ).all()
    )

    if not body.confirm:
        return {
            "preview": True,
            "markdown": render_lecture_markdown(lecture, sections, concepts, actions),
        }

    try:
        res = export_to_notion(lecture, sections, concepts, actions)
        return {"preview": False, **res}
    except NotionExportError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.delete("/lectures/{lecture_id}")
def delete_lecture(
    lecture_id: str,
    db: Session = Depends(get_db),
    qdrant=Depends(get_qdrant_client),
) -> dict:
    lecture = db.get(Lecture, lecture_id)
    if lecture is None:
        raise HTTPException(status_code=404, detail="Lecture not found")

    for path_str in (lecture.file_path, lecture.audio_path):
        if path_str:
            p = Path(path_str)
            if p.exists():
                if p.is_dir():
                    shutil.rmtree(p, ignore_errors=True)
                else:
                    p.unlink(missing_ok=True)

    # Best-effort Qdrant vector cleanup
    try:
        from qdrant_client.models import FieldCondition, Filter, FilterSelector, MatchValue

        if qdrant.collection_exists(settings.qdrant_collection):
            qdrant.delete(
                collection_name=settings.qdrant_collection,
                points_selector=FilterSelector(
                    filter=Filter(
                        must=[FieldCondition(key="lecture_id", match=MatchValue(value=lecture_id))]
                    )
                ),
            )
    except Exception:
        pass

    db.delete(lecture)
    db.commit()
    return {"deleted": True, "lecture_id": lecture_id}
