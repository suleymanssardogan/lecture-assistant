from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

try:
    from qdrant_client.models import FieldCondition, Filter, MatchValue
except ImportError:  # pragma: no cover
    FieldCondition = None
    Filter = None
    MatchValue = None

from app.core.config import settings
from app.db.models import Chunk, Lecture, QALog
from app.llm.client import LLMClient
from app.llm.prompts import QA_SYSTEM
from app.llm.schemas import QAAnswerOut, QACitationOut
from app.pipeline.index import EmbeddingProvider
from app.pipeline.verify import quote_exists_in_text

NOT_FOUND_ANSWER = "Kayıtta bu bilgi geçmiyor."


def _lecture_filter(lecture_id: str) -> Any:
    if Filter is not None and FieldCondition is not None and MatchValue is not None:
        return Filter(must=[FieldCondition(key="lecture_id", match=MatchValue(value=lecture_id))])
    return {"lecture_id": lecture_id}


def answer_question(
    *,
    lecture_id: str,
    question: str,
    db: Session,
    qdrant: Any,
    embedder: EmbeddingProvider,
    llm: LLMClient,
    top_k: int = 5,
    collection_name: str | None = None,
) -> QAAnswerOut:
    """Retrieve top-k chunks for a lecture, answer via LLM, and verify citations."""
    col = collection_name or settings.qdrant_collection
    query_vec = embedder.embed([question])[0]

    hits = qdrant.query_points(
        collection_name=col,
        query=query_vec,
        query_filter=_lecture_filter(lecture_id),
        limit=top_k,
    ).points

    chunk_ids = [str(hit.id) for hit in hits]
    if not chunk_ids:
        result = QAAnswerOut(answer=NOT_FOUND_ANSWER, citations=[], grounded=False)
        _save_qa_log(db, lecture_id, question, result)
        return result

    chunks = list(
        db.scalars(
            select(Chunk)
            .where(Chunk.lecture_id == lecture_id, Chunk.id.in_(chunk_ids))
            .order_by(Chunk.order_idx.asc())
        ).all()
    )
    chunk_map = {c.id: c for c in chunks}

    context_blocks = [
        f"[chunk_id={c.id} | {c.start_sec:.1f}s - {c.end_sec:.1f}s]\n{c.text}"
        for c in chunks
    ]
    user_prompt = (
        f"Soru: {question}\n\n"
        "Transkript Parçaları:\n" + "\n\n---\n\n".join(context_blocks)
    )

    raw_answer = llm.generate_structured(
        system_prompt=QA_SYSTEM,
        user_prompt=user_prompt,
        response_model=QAAnswerOut,
        stage="qa",
    )

    verified_citations: list[QACitationOut] = []
    for cit in raw_answer.citations:
        chunk = chunk_map.get(cit.chunk_id)
        if chunk is None:
            continue
        if quote_exists_in_text(cit.quote, chunk.text):
            verified_citations.append(
                QACitationOut(
                    chunk_id=chunk.id,
                    start_sec=chunk.start_sec,
                    end_sec=chunk.end_sec,
                    quote=cit.quote,
                )
            )

    if not raw_answer.grounded or not verified_citations:
        final_result = QAAnswerOut(
            answer=NOT_FOUND_ANSWER,
            citations=[],
            grounded=False,
        )
    else:
        final_result = QAAnswerOut(
            answer=raw_answer.answer,
            citations=verified_citations,
            grounded=True,
        )

    _save_qa_log(db, lecture_id, question, final_result)
    return final_result


def _save_qa_log(db: Session, lecture_id: str, question: str, result: QAAnswerOut) -> None:
    db.add(
        QALog(
            lecture_id=lecture_id,
            question=question,
            answer=result.answer,
            citations=[c.model_dump() for c in result.citations],
            grounded=result.grounded,
        )
    )
    db.commit()


def answer_global_question(
    *,
    question: str,
    db: Session,
    qdrant: Any,
    embedder: EmbeddingProvider,
    llm: LLMClient,
    top_k: int = 6,
    collection_name: str | None = None,
) -> QAAnswerOut:
    """Search across all recordings in Qdrant and return grounded citations with lecture info."""
    col = collection_name or settings.qdrant_collection
    query_vec = embedder.embed([question])[0]

    hits = qdrant.query_points(
        collection_name=col,
        query=query_vec,
        query_filter=None,
        limit=top_k,
    ).points

    chunk_ids = [str(hit.id) for hit in hits]
    if not chunk_ids:
        return QAAnswerOut(answer=NOT_FOUND_ANSWER, citations=[], grounded=False)

    chunks = list(
        db.scalars(
            select(Chunk).where(Chunk.id.in_(chunk_ids)).order_by(Chunk.start_sec.asc())
        ).all()
    )
    chunk_map = {c.id: c for c in chunks}
    lecture_ids = {c.lecture_id for c in chunks}
    lectures = {
        lec.id: lec.title
        for lec in db.scalars(select(Lecture).where(Lecture.id.in_(lecture_ids))).all()
    }

    context_blocks = [
        f"[chunk_id={c.id} | kayıt={lectures.get(c.lecture_id, c.lecture_id)} | {c.start_sec:.1f}s - {c.end_sec:.1f}s]\n{c.text}"
        for c in chunks
    ]
    user_prompt = (
        f"Soru: {question}\n\n"
        "Tüm Kayıtlardan Parçalar:\n" + "\n\n---\n\n".join(context_blocks)
    )

    raw_answer = llm.generate_structured(
        system_prompt=QA_SYSTEM,
        user_prompt=user_prompt,
        response_model=QAAnswerOut,
        stage="qa_global",
    )

    verified_citations: list[QACitationOut] = []
    for cit in raw_answer.citations:
        chunk = chunk_map.get(cit.chunk_id)
        if chunk is None:
            continue
        if quote_exists_in_text(cit.quote, chunk.text):
            verified_citations.append(
                QACitationOut(
                    chunk_id=chunk.id,
                    lecture_id=chunk.lecture_id,
                    lecture_title=lectures.get(chunk.lecture_id),
                    start_sec=chunk.start_sec,
                    end_sec=chunk.end_sec,
                    quote=cit.quote,
                )
            )

    if not raw_answer.grounded or not verified_citations:
        return QAAnswerOut(answer=NOT_FOUND_ANSWER, citations=[], grounded=False)

    return QAAnswerOut(answer=raw_answer.answer, citations=verified_citations, grounded=True)
