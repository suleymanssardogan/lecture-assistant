import json
import sys
from pathlib import Path

from sqlalchemy import create_engine
from sqlalchemy.orm import Session

# Allow importing eval.run from repo root
REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from eval.run import evaluate_actions, evaluate_qa, run_evaluation
from app.db.models import Base, Chunk, Lecture
from app.llm.client import LLMClient
from app.llm.schemas import QAAnswerOut, QACitationOut
from app.pipeline.chunking import ChunkData
from app.pipeline.index import index_lecture_chunks
from app.qa.service import answer_global_question
from tests.test_pipeline_phase2 import FakeEmbedder, FakeLLMProvider, FakeQdrant


def test_eval_metrics_action_precision_recall_and_qa() -> None:
    gold_actions = [
        {"kind": "odev", "text": "Lab 2 BFS ödevi teslim edilecek", "start_sec": 2180, "end_sec": 2200},
        {"kind": "sinav", "text": "Ara sınavda ilk 4 ünite sorulacak", "start_sec": 2410, "end_sec": 2430},
    ]
    pred_actions = [
        {"kind": "odev", "text": "Lab 2 BFS ödevi teslim", "source_start_sec": 2185},
        {"kind": "karar", "text": "Yanlış uydurma karar", "source_start_sec": 100},
    ]
    act_res = evaluate_actions(gold_actions, pred_actions)
    assert act_res.true_positives == 1
    assert act_res.precision == 0.5
    assert act_res.recall == 0.5

    qa_pairs = [
        {"question": "Ara sınavda hangi üniteler var?", "answerable": True, "expected_start_sec": 2410, "expected_end_sec": 2435},
        {"question": "Sınav nerede?", "answerable": False},
    ]
    qa_preds = [
        {"question": "Ara sınavda hangi üniteler var?", "grounded": True, "citations": [{"start_sec": 2412, "end_sec": 2428}]},
        {"question": "Sınav nerede?", "grounded": False, "citations": []},
    ]
    qa_res = evaluate_qa(qa_pairs, qa_preds)
    assert qa_res["citation_accuracy"] == 1.0
    assert qa_res["ungrounded_rejection_rate"] == 1.0


def test_run_evaluation_writes_results_json(tmp_path: Path) -> None:
    labels = tmp_path / "labels.json"
    preds = tmp_path / "preds.json"
    out = tmp_path / "results.json"

    labels.write_text(
        json.dumps(
            {
                "dataset_name": "unit_test",
                "lectures": [
                    {
                        "lecture_id": "l1",
                        "duration_sec": 1800,
                        "actions": [{"kind": "karar", "text": "API embedding kullanılacak", "start_sec": 700, "end_sec": 720}],
                        "qa_pairs": [],
                    }
                ],
            }
        ),
        encoding="utf-8",
    )
    preds.write_text(
        json.dumps(
            {
                "lectures": [
                    {
                        "lecture_id": "l1",
                        "actions": [{"kind": "karar", "text": "API embedding kullanılacak", "source_start_sec": 705}],
                        "qa_predictions": [],
                        "cost_usd": 0.05,
                        "processing_sec": 45.0,
                    }
                ]
            }
        ),
        encoding="utf-8",
    )
    res = run_evaluation(labels, preds, out)
    assert out.exists()
    assert res["actions"]["precision"] == 1.0
    assert res["efficiency_per_hour_audio"]["cost_usd_per_hour"] == 0.1


def test_global_rag_searches_across_all_recordings() -> None:
    engine = create_engine("sqlite:///:memory:", future=True)
    Base.metadata.create_all(bind=engine)

    with Session(engine) as db:
        lec1 = Lecture(id="lec-a", title="Sprint Sync #14", session_type="toplanti", file_path="/tmp/a.mp4", file_hash="1" * 64)
        lec2 = Lecture(id="lec-b", title="Algoritmalar #3", session_type="ders", file_path="/tmp/b.mp4", file_hash="2" * 64)
        db.add_all([lec1, lec2])
        db.flush()

        c1 = ChunkData(id="aaaa1111-1111-1111-1111-111111111111", order_idx=0, start_sec=710.0, end_sec=730.0, text="RAM sınırına takılmamak için API embedding kullanacağız.")
        c2 = ChunkData(id="bbbb2222-2222-2222-2222-222222222222", order_idx=0, start_sec=2400.0, end_sec=2420.0, text="Ara sınavda ilk dört ünite sorulacak.")
        db.add_all(
            [
                Chunk(id=c1.id, lecture_id=lec1.id, order_idx=0, start_sec=c1.start_sec, end_sec=c1.end_sec, text=c1.text),
                Chunk(id=c2.id, lecture_id=lec2.id, order_idx=0, start_sec=c2.start_sec, end_sec=c2.end_sec, text=c2.text),
            ]
        )
        db.commit()

        qdrant = FakeQdrant()
        embedder = FakeEmbedder()
        index_lecture_chunks(lec1.id, [c1], embedder, qdrant, collection_name="global_col")
        index_lecture_chunks(lec2.id, [c2], embedder, qdrant, collection_name="global_col")

        qa_resp = QAAnswerOut(
            answer="Sprint Sync #14 toplantısında API embedding kararı alındı.",
            citations=[QACitationOut(chunk_id=c1.id, quote="API embedding kullanacağız")],
            grounded=True,
        ).model_dump_json()

        res = answer_global_question(
            question="Hangi toplantıda embedding kararı alındı?",
            db=db,
            qdrant=qdrant,
            embedder=embedder,
            llm=LLMClient(provider=FakeLLMProvider([qa_resp]), model="test"),
            collection_name="global_col",
        )
        assert res.grounded is True
        assert res.citations[0].lecture_id == "lec-a"
        assert res.citations[0].lecture_title == "Sprint Sync #14"
