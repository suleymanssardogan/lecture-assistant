import logging
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from celery import Celery, chord
from sqlalchemy import delete, select

from app.core.config import settings
from app.core.logging import setup_logging
from app.db.models import (
    Action,
    Chunk,
    Concept,
    Job,
    JobStatus,
    Lecture,
    Section,
    Segment,
)
from app.db.session import SessionLocal
from app.llm.client import LLMClient
from app.llm.schemas import ActionOut, ChunkAnalysisOut, ConceptOut
from app.pipeline.analyze import analyze_chunk
from app.pipeline.chunking import ChunkData, build_chunks
from app.pipeline.index import OpenAIEmbeddingProvider, index_lecture_chunks
from app.pipeline.reduce import deduplicate_actions, deduplicate_concepts, resolve_due_date
from app.pipeline.transcribe import TranscriptSegment, transcribe_audio

setup_logging(settings.log_level)
logger = logging.getLogger(__name__)

celery_app = Celery(
    "lecture_assistant",
    broker=settings.redis_url,
    backend=settings.redis_url,
)

celery_app.conf.update(
    task_serializer="json",
    result_serializer="json",
    accept_content=["json"],
    task_track_started=True,
    task_routes={
        "app.tasks.transcribe_lecture": {"queue": "transcribe"},
        "app.tasks.chunk_and_dispatch": {"queue": "llm"},
        "app.tasks.analyze_chunk_task": {"queue": "llm"},
        "app.tasks.reduce_and_index_task": {"queue": "llm"},
    },
)


def _mark_job_failed(job_id: str, error: str) -> None:
    with SessionLocal() as db:
        job = db.get(Job, job_id)
        if job is not None:
            job.status = JobStatus.FAILED.value
            job.error = error[:2000]
            job.finished_at = datetime.now(timezone.utc)
            db.commit()


@celery_app.task(name="app.tasks.transcribe_lecture")
def transcribe_lecture(job_id: str) -> dict[str, Any]:
    """Stage 2: Run faster-whisper transcription (idempotent) then dispatch LLM pipeline."""
    with SessionLocal() as db:
        job = db.get(Job, job_id)
        if job is None:
            raise ValueError(f"Job not found: {job_id}")

        lecture = db.get(Lecture, job.lecture_id)
        if lecture is None:
            raise ValueError(f"Lecture not found: {job.lecture_id}")

        job.status = JobStatus.TRANSCRIBING.value
        job.stage = "transcribe"
        job.started_at = job.started_at or datetime.now(timezone.utc)
        job.error = None
        db.commit()

        try:
            existing = db.scalar(
                select(Segment.id).where(Segment.lecture_id == lecture.id).limit(1)
            )
            if existing is None:
                if not lecture.audio_path:
                    raise RuntimeError("Lecture has no prepared audio_path")
                language, segments = transcribe_audio(
                    Path(lecture.audio_path),
                    model_size=settings.whisper_model,
                    device=settings.whisper_device,
                    compute_type=settings.whisper_compute_type,
                )
                lecture.language = language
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
            else:
                logger.info(
                    "Skipping transcription; segments already exist",
                    extra={"job_id": job.id, "lecture_id": lecture.id, "stage": "transcribe"},
                )
        except Exception as exc:
            db.rollback()
            _mark_job_failed(job_id, str(exc))
            logger.exception(
                "Transcription task failed",
                extra={"job_id": job_id, "lecture_id": lecture.id, "stage": "transcribe"},
            )
            raise

    chunk_and_dispatch.delay(job_id)
    return {"job_id": job_id, "stage": "transcribe_done"}


@celery_app.task(name="app.tasks.chunk_and_dispatch")
def chunk_and_dispatch(job_id: str) -> dict[str, Any]:
    """Stage 3 & 4 dispatch: Build overlapping chunks (idempotent) and fan out map-reduce."""
    with SessionLocal() as db:
        job = db.get(Job, job_id)
        if job is None:
            raise ValueError(f"Job not found: {job_id}")
        lecture_id = job.lecture_id

        job.status = JobStatus.ANALYZING.value
        job.stage = "analyze"
        job.error = None
        db.commit()

        try:
            existing_chunks = list(
                db.scalars(
                    select(Chunk)
                    .where(Chunk.lecture_id == lecture_id)
                    .order_by(Chunk.order_idx.asc())
                ).all()
            )
            if not existing_chunks:
                db_segments = list(
                    db.scalars(
                        select(Segment)
                        .where(Segment.lecture_id == lecture_id)
                        .order_by(Segment.order_idx.asc())
                    ).all()
                )
                seg_objs = [
                    TranscriptSegment(
                        order_idx=s.order_idx,
                        start_sec=s.start_sec,
                        end_sec=s.end_sec,
                        text=s.text,
                    )
                    for s in db_segments
                ]
                built = build_chunks(seg_objs)
                db.add_all(
                    [
                        Chunk(
                            id=c.id,
                            lecture_id=lecture_id,
                            order_idx=c.order_idx,
                            start_sec=c.start_sec,
                            end_sec=c.end_sec,
                            text=c.text,
                        )
                        for c in built
                    ]
                )
                db.commit()
                chunk_ids = [c.id for c in built]
            else:
                chunk_ids = [c.id for c in existing_chunks]
        except Exception as exc:
            db.rollback()
            _mark_job_failed(job_id, str(exc))
            raise

    if not chunk_ids:
        reduce_and_index_task.delay([], job_id)
        return {"job_id": job_id, "chunks": 0}

    header = [analyze_chunk_task.s(job_id, cid) for cid in chunk_ids]
    chord(header)(reduce_and_index_task.s(job_id))
    return {"job_id": job_id, "chunks": len(chunk_ids)}


@celery_app.task(
    name="app.tasks.analyze_chunk_task",
    autoretry_for=(Exception,),
    retry_backoff=True,
    retry_kwargs={"max_retries": 3},
)
def analyze_chunk_task(job_id: str, chunk_id: str) -> dict[str, Any]:
    """Stage 4 (map): Analyze a single chunk. Returns safe dict so chord never hangs."""
    try:
        with SessionLocal() as db:
            chunk = db.get(Chunk, chunk_id)
            if chunk is None:
                return {"chunk_id": chunk_id, "ok": False, "error": "Chunk not found"}

            db_segments = list(
                db.scalars(
                    select(Segment)
                    .where(
                        Segment.lecture_id == chunk.lecture_id,
                        Segment.end_sec >= chunk.start_sec,
                        Segment.start_sec <= chunk.end_sec,
                    )
                    .order_by(Segment.order_idx.asc())
                ).all()
            )
            seg_objs = [
                TranscriptSegment(
                    order_idx=s.order_idx,
                    start_sec=s.start_sec,
                    end_sec=s.end_sec,
                    text=s.text,
                )
                for s in db_segments
            ]
            chunk_data = ChunkData(
                id=chunk.id,
                order_idx=chunk.order_idx,
                start_sec=chunk.start_sec,
                end_sec=chunk.end_sec,
                text=chunk.text,
            )
            lecture = db.get(Lecture, chunk.lecture_id)
            result = analyze_chunk(
                chunk=chunk_data,
                segments=seg_objs,
                llm=LLMClient(),
                db=db,
                job_id=job_id,
                session_type=lecture.session_type if lecture else "genel",
            )
            db.commit()
            return {
                "chunk_id": chunk.id,
                "order_idx": chunk.order_idx,
                "start_sec": chunk.start_sec,
                "end_sec": chunk.end_sec,
                "ok": True,
                "analysis": result.model_dump(),
            }
    except Exception as exc:
        logger.warning(
            "Chunk analysis failed",
            extra={"job_id": job_id, "stage": "analyze_chunk"},
        )
        return {"chunk_id": chunk_id, "ok": False, "error": str(exc)}


@celery_app.task(name="app.tasks.reduce_and_index_task")
def reduce_and_index_task(map_results: list[dict[str, Any]], job_id: str) -> dict[str, Any]:
    """Stage 5, 6, 7, 8: Reduce verified results, resolve dates, index to Qdrant, mark done."""
    from qdrant_client import QdrantClient

    with SessionLocal() as db:
        job = db.get(Job, job_id)
        if job is None:
            raise ValueError(f"Job not found: {job_id}")
        lecture = db.get(Lecture, job.lecture_id)
        if lecture is None:
            raise ValueError(f"Lecture not found: {job.lecture_id}")

        try:
            job.status = JobStatus.INDEXING.value
            job.stage = "reduce_and_index"
            db.commit()

            # Replace derived tables idempotently on reduce
            db.execute(delete(Section).where(Section.lecture_id == lecture.id))
            db.execute(delete(Concept).where(Concept.lecture_id == lecture.id))
            db.execute(delete(Action).where(Action.lecture_id == lecture.id))

            all_concepts: list[ConceptOut] = []
            all_actions: list[ActionOut] = []
            failed_chunks = 0

            valid_results = sorted(
                [r for r in map_results if r.get("ok")],
                key=lambda r: r.get("order_idx", 0),
            )
            failed_chunks = sum(1 for r in map_results if not r.get("ok"))

            for idx, item in enumerate(valid_results):
                parsed = ChunkAnalysisOut.model_validate(item["analysis"])
                db.add(
                    Section(
                        lecture_id=lecture.id,
                        order_idx=idx,
                        start_sec=float(item["start_sec"]),
                        end_sec=float(item["end_sec"]),
                        summary=parsed.summary,
                    )
                )
                all_concepts.extend(parsed.concepts)
                all_actions.extend(parsed.actions)

            anchor_date = lecture.recorded_at or lecture.created_at.date()
            for c in deduplicate_concepts(all_concepts):
                db.add(
                    Concept(
                        lecture_id=lecture.id,
                        term=c.term,
                        definition=c.definition,
                        source_start_sec=c.start_sec,
                        source_quote=c.source_quote,
                    )
                )

            for a in deduplicate_actions(all_actions):
                db.add(
                    Action(
                        lecture_id=lecture.id,
                        kind=a.kind,
                        text=a.text,
                        due_text=a.due_text,
                        due_date=resolve_due_date(a.due_text, anchor_date),
                        source_start_sec=a.start_sec,
                        source_quote=a.source_quote,
                        approved=False,
                    )
                )

            # Index chunks into Qdrant
            db_chunks = list(
                db.scalars(
                    select(Chunk)
                    .where(Chunk.lecture_id == lecture.id)
                    .order_by(Chunk.order_idx.asc())
                ).all()
            )
            chunk_objs = [
                ChunkData(
                    id=c.id,
                    order_idx=c.order_idx,
                    start_sec=c.start_sec,
                    end_sec=c.end_sec,
                    text=c.text,
                )
                for c in db_chunks
            ]
            if chunk_objs:
                qdrant = QdrantClient(url=settings.qdrant_url)
                index_lecture_chunks(
                    lecture_id=lecture.id,
                    chunks=chunk_objs,
                    embedder=OpenAIEmbeddingProvider(),
                    qdrant=qdrant,
                )

            job.status = JobStatus.DONE.value
            job.stage = "done"
            job.error = f"{failed_chunks} bölüm işlenemedi" if failed_chunks > 0 else None
            job.finished_at = datetime.now(timezone.utc)
            db.commit()
            return {
                "job_id": job.id,
                "lecture_id": lecture.id,
                "status": job.status,
                "failed_chunks": failed_chunks,
            }
        except Exception as exc:
            db.rollback()
            _mark_job_failed(job_id, str(exc))
            logger.exception(
                "Reduce/index task failed",
                extra={"job_id": job_id, "lecture_id": lecture.id, "stage": "reduce_and_index"},
            )
            raise


def dispatch_retry_for_job(job: Job) -> str:
    """Resume a failed job from its failed stage instead of restarting from scratch."""
    if job.stage in ("ingest", "transcribe"):
        transcribe_lecture.delay(job.id)
        return "transcribe"
    chunk_and_dispatch.delay(job.id)
    return "analyze"
