from dataclasses import dataclass
from datetime import date

from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session

from app.db.models import Base, Chunk, Job, LLMCall, Lecture, QALog
from app.llm.client import LLMClient
from app.llm.schemas import ActionOut, ChunkAnalysisOut, ConceptOut, QAAnswerOut, QACitationOut
from app.pipeline.chunking import ChunkData, build_chunks
from app.pipeline.index import index_lecture_chunks
from app.pipeline.reduce import deduplicate_actions, resolve_due_date
from app.pipeline.transcribe import TranscriptSegment
from app.pipeline.verify import verify_chunk_analysis
from app.qa.service import NOT_FOUND_ANSWER, answer_question


class FakeLLMProvider:
    def __init__(self, responses: list[str]) -> None:
        self.responses = list(responses)

    def chat_json(self, system_prompt: str, user_prompt: str, model: str, temperature: float = 0.1):
        return self.responses.pop(0), 120, 45


class FakeEmbedder:
    def embed(self, texts: list[str]) -> list[list[float]]:
        return [[1.0, 0.0, 0.0, 0.0] for _ in texts]


@dataclass
class _FakeHit:
    id: str


@dataclass
class _FakeQueryResp:
    points: list[_FakeHit]


class FakeQdrant:
    def __init__(self) -> None:
        self.collections: dict[str, list[dict]] = {}

    def collection_exists(self, name: str) -> bool:
        return name in self.collections

    def create_collection(self, collection_name: str, vectors_config) -> None:
        self.collections[collection_name] = []

    def upsert(self, collection_name: str, points: list) -> None:
        for p in points:
            pid = p["id"] if isinstance(p, dict) else p.id
            payload = p["payload"] if isinstance(p, dict) else p.payload
            self.collections[collection_name].append({"id": pid, "payload": payload})

    def query_points(self, collection_name: str, query, query_filter, limit: int):
        if query_filter is None:
            pts = [_FakeHit(id=item["id"]) for item in self.collections.get(collection_name, [])]
            return _FakeQueryResp(points=pts[:limit])
        lid = query_filter["lecture_id"] if isinstance(query_filter, dict) else query_filter.must[0].match.value
        pts = [
            _FakeHit(id=item["id"])
            for item in self.collections.get(collection_name, [])
            if item["payload"]["lecture_id"] == lid
        ]
        return _FakeQueryResp(points=pts[:limit])


def _memory_db() -> Session:
    engine = create_engine("sqlite:///:memory:", future=True)
    Base.metadata.create_all(bind=engine)
    return Session(engine)


def test_build_chunks_preserves_timestamps_and_overlap() -> None:
    segments = [
        TranscriptSegment(order_idx=i, start_sec=float(i * 10), end_sec=float((i + 1) * 10), text="kelime " * 40)
        for i in range(6)
    ]
    chunks = build_chunks(segments, target_tokens=150, overlap_ratio=0.2)
    assert len(chunks) >= 2
    assert chunks[0].start_sec == 0.0
    assert chunks[-1].end_sec == 60.0
    assert chunks[1].start_sec < chunks[0].end_sec  # overlap preserved


def test_verify_chunk_analysis_drops_hallucinations_and_snaps_timestamps() -> None:
    segments = [
        TranscriptSegment(order_idx=0, start_sec=10.0, end_sec=15.0, text="Bugün ağaç veri yapılarını işliyoruz."),
        TranscriptSegment(order_idx=1, start_sec=42.0, end_sec=48.0, text="İlk ödev gelecek perşembe teslim edilecek."),
    ]
    chunk_text = " ".join(s.text for s in segments)
    raw = ChunkAnalysisOut(
        summary="Ağaçlar ve ödev duyurusu",
        concepts=[
            ConceptOut(term="Ağaç", definition="Hiyerarşik veri yapısı", source_quote="ağaç veri yapılarını işliyoruz", start_sec=0.0),
            ConceptOut(term="Uydurma", definition="Yok", source_quote="tamamen uydurma bir cümle", start_sec=0.0),
        ],
        actions=[
            ActionOut(kind="odev", text="İlk ödev teslimi", due_text="gelecek perşembe", source_quote="İlk ödev gelecek perşembe teslim edilecek", start_sec=0.0),
        ],
    )
    verified = verify_chunk_analysis(raw, chunk_text, segments)
    assert len(verified.concepts) == 1
    assert verified.concepts[0].term == "Ağaç"
    assert verified.concepts[0].start_sec == 10.0
    assert len(verified.actions) == 1
    assert verified.actions[0].start_sec == 42.0


def test_resolve_due_date_and_deduplicate() -> None:
    # 2026-12-02 is Wednesday (weekday=2)
    anchor = date(2026, 12, 2)
    assert resolve_due_date("yarın", anchor) == date(2026, 12, 3)
    assert resolve_due_date("gelecek perşembe", anchor) == date(2026, 12, 10)
    assert resolve_due_date("15.12.2026", anchor) == date(2026, 12, 15)

    actions = [
        ActionOut(kind="odev", text="Ödev 1 teslim edilecek", due_text="gelecek perşembe", source_quote="ödev 1", start_sec=10.0),
        ActionOut(kind="odev", text="Ödev 1 teslim edilecek!", due_text="gelecek perşembe", source_quote="ödev 1", start_sec=12.0),
    ]
    assert len(deduplicate_actions(actions)) == 1


def test_llm_client_retries_and_logs_to_db() -> None:
    with _memory_db() as db:
        lec = Lecture(title="Test", file_path="/tmp/a.mp4", file_hash="b" * 64)
        db.add(lec)
        db.flush()
        job = Job(lecture_id=lec.id)
        db.add(job)
        db.commit()

        bad_json = '{"summary": 123}'  # invalid: summary must be str? actually pydantic coerces or fails; missing/bad type:
        bad_json = '{"concepts": "not_a_list"}'
        good_json = ChunkAnalysisOut(summary="Özet", concepts=[], actions=[]).model_dump_json()

        client = LLMClient(provider=FakeLLMProvider([bad_json, good_json]), model="test-model")
        res = client.generate_structured(
            system_prompt="sys",
            user_prompt="usr",
            response_model=ChunkAnalysisOut,
            stage="analyze_chunk",
            db=db,
            job_id=job.id,
        )
        assert res.summary == "Özet"
        calls = db.scalars(select(LLMCall).where(LLMCall.job_id == job.id)).all()
        assert len(calls) == 2


def test_qa_service_verifies_citations_and_blocks_hallucinations() -> None:
    with _memory_db() as db:
        lec = Lecture(title="Test", file_path="/tmp/a.mp4", file_hash="c" * 64)
        db.add(lec)
        db.flush()

        chunk_data = ChunkData(
            id="11111111-1111-1111-1111-111111111111",
            order_idx=0,
            start_sec=2400.0,
            end_sec=2450.0,
            text="Arkadaşlar ara sınavda ilk dört üniteden sorumlusunuz.",
        )
        db.add(
            Chunk(
                id=chunk_data.id,
                lecture_id=lec.id,
                order_idx=0,
                start_sec=chunk_data.start_sec,
                end_sec=chunk_data.end_sec,
                text=chunk_data.text,
            )
        )
        db.commit()

        qdrant = FakeQdrant()
        embedder = FakeEmbedder()
        index_lecture_chunks(lec.id, [chunk_data], embedder, qdrant, collection_name="test_col")

        # 1. Valid grounded answer
        valid_qa = QAAnswerOut(
            answer="Ara sınavda ilk 4 ünite sorulacak.",
            citations=[QACitationOut(chunk_id=chunk_data.id, quote="ilk dört üniteden sorumlusunuz")],
            grounded=True,
        ).model_dump_json()
        res1 = answer_question(
            lecture_id=lec.id,
            question="Ara sınavda hangi üniteler var?",
            db=db,
            qdrant=qdrant,
            embedder=embedder,
            llm=LLMClient(provider=FakeLLMProvider([valid_qa]), model="test"),
            collection_name="test_col",
        )
        assert res1.grounded is True
        assert len(res1.citations) == 1

        # 2. Hallucinated quote -> dropped -> grounded becomes False
        fake_qa = QAAnswerOut(
            answer="Finalde tüm kitap var.",
            citations=[QACitationOut(chunk_id=chunk_data.id, quote="finalde tüm kitap sorulacak")],
            grounded=True,
        ).model_dump_json()
        res2 = answer_question(
            lecture_id=lec.id,
            question="Finalde ne var?",
            db=db,
            qdrant=qdrant,
            embedder=embedder,
            llm=LLMClient(provider=FakeLLMProvider([fake_qa]), model="test"),
            collection_name="test_col",
        )
        assert res2.grounded is False
        assert res2.answer == NOT_FOUND_ANSWER
        assert len(db.scalars(select(QALog)).all()) == 2
