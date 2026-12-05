from sqlalchemy.orm import Session

from app.llm.client import LLMClient
from app.llm.prompts import CHUNK_ANALYSIS_SYSTEM
from app.llm.schemas import ChunkAnalysisOut
from app.pipeline.chunking import ChunkData
from app.pipeline.transcribe import TranscriptSegment
from app.pipeline.verify import verify_chunk_analysis


def analyze_chunk(
    chunk: ChunkData,
    segments: list[TranscriptSegment],
    llm: LLMClient,
    db: Session | None = None,
    job_id: str | None = None,
    session_type: str = "genel",
) -> ChunkAnalysisOut:
    """Run LLM map step on a single chunk and verify all extracted quotes."""
    user_prompt = (
        f"Kayıt türü: {session_type}\n"
        f"Zaman aralığı: {chunk.start_sec:.1f}s - {chunk.end_sec:.1f}s\n\n"
        f"Transkript:\n{chunk.text}"
    )
    raw_analysis = llm.generate_structured(
        system_prompt=CHUNK_ANALYSIS_SYSTEM,
        user_prompt=user_prompt,
        response_model=ChunkAnalysisOut,
        stage="analyze_chunk",
        db=db,
        job_id=job_id,
    )
    chunk_segments = [
        s for s in segments if s.end_sec >= chunk.start_sec and s.start_sec <= chunk.end_sec
    ]
    return verify_chunk_analysis(raw_analysis, chunk.text, chunk_segments)
