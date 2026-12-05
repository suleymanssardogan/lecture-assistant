"""Evaluation runner for Ders, Sunum & Toplantı Asistanı.

Computes:
- Action extraction Precision & Recall (same kind + time proximity + text similarity)
- Q&A Citation Accuracy (citation interval overlaps ground-truth window)
- Ungrounded Rejection Rate (grounded=False on unanswerable questions)
- Total cost & latency summary

Usage:
    python -m eval.run --labels eval/data/labels.sample.json --predictions eval/data/predictions.sample.json
"""

from __future__ import annotations

import argparse
import json
from dataclasses import dataclass
from difflib import SequenceMatcher
from pathlib import Path
from typing import Any


@dataclass(frozen=True)
class ActionEvalMetrics:
    true_positives: int
    false_positives: int
    false_negatives: int
    precision: float
    recall: float


def _text_similarity(a: str, b: str) -> float:
    return SequenceMatcher(None, a.lower().strip(), b.lower().strip()).ratio()


def _intervals_overlap(a_start: float, a_end: float, b_start: float, b_end: float, tol: float = 15.0) -> bool:
    return (a_start - tol) <= b_end and (b_start - tol) <= a_end


def evaluate_actions(
    gold_actions: list[dict[str, Any]],
    pred_actions: list[dict[str, Any]],
    *,
    sim_threshold: float = 0.55,
    time_tolerance_sec: float = 30.0,
) -> ActionEvalMetrics:
    matched_gold: set[int] = set()
    tp = 0

    for pred in pred_actions:
        p_kind = pred.get("kind", "diger")
        p_text = pred.get("text", "")
        p_start = float(pred.get("source_start_sec", pred.get("start_sec", 0.0)))

        best_idx = None
        best_sim = -1.0
        for idx, gold in enumerate(gold_actions):
            if idx in matched_gold:
                continue
            if gold.get("kind") != p_kind:
                continue
            g_start = float(gold.get("start_sec", 0.0))
            g_end = float(gold.get("end_sec", g_start + 10.0))
            if not _intervals_overlap(p_start, p_start + 5.0, g_start, g_end, tol=time_tolerance_sec):
                continue
            sim = _text_similarity(p_text, gold.get("text", ""))
            if sim >= sim_threshold and sim > best_sim:
                best_sim = sim
                best_idx = idx

        if best_idx is not None:
            matched_gold.add(best_idx)
            tp += 1

    fp = max(0, len(pred_actions) - tp)
    fn = max(0, len(gold_actions) - tp)
    precision = tp / (tp + fp) if (tp + fp) > 0 else 1.0
    recall = tp / (tp + fn) if (tp + fn) > 0 else 1.0
    return ActionEvalMetrics(
        true_positives=tp,
        false_positives=fp,
        false_negatives=fn,
        precision=round(precision, 4),
        recall=round(recall, 4),
    )


def evaluate_qa(
    qa_pairs: list[dict[str, Any]],
    qa_predictions: list[dict[str, Any]],
) -> dict[str, float | int]:
    answerable_total = 0
    citation_hits = 0
    unanswerable_total = 0
    ungrounded_correct = 0

    pred_by_q = {p["question"]: p for p in qa_predictions}

    for gold in qa_pairs:
        pred = pred_by_q.get(gold["question"], {"grounded": False, "citations": []})
        if gold.get("answerable", True):
            answerable_total += 1
            g_start = float(gold.get("expected_start_sec", 0.0))
            g_end = float(gold.get("expected_end_sec", g_start + 15.0))
            citations = pred.get("citations", [])
            if any(
                _intervals_overlap(
                    float(c.get("start_sec", 0.0)),
                    float(c.get("end_sec", c.get("start_sec", 0.0))),
                    g_start,
                    g_end,
                )
                for c in citations
            ):
                citation_hits += 1
        else:
            unanswerable_total += 1
            if not pred.get("grounded", True):
                ungrounded_correct += 1

    citation_acc = citation_hits / answerable_total if answerable_total > 0 else 1.0
    rejection_rate = ungrounded_correct / unanswerable_total if unanswerable_total > 0 else 1.0
    return {
        "answerable_total": answerable_total,
        "citation_hits": citation_hits,
        "citation_accuracy": round(citation_acc, 4),
        "unanswerable_total": unanswerable_total,
        "ungrounded_rejection_rate": round(rejection_rate, 4),
    }


def run_evaluation(labels_path: Path, predictions_path: Path | None, output_path: Path) -> dict[str, Any]:
    labels_data = json.loads(labels_path.read_text(encoding="utf-8"))
    preds_data = (
        json.loads(predictions_path.read_text(encoding="utf-8"))
        if predictions_path and predictions_path.exists()
        else {"lectures": []}
    )
    pred_map = {lec["lecture_id"]: lec for lec in preds_data.get("lectures", [])}

    all_gold_actions: list[dict[str, Any]] = []
    all_pred_actions: list[dict[str, Any]] = []
    all_qa_gold: list[dict[str, Any]] = []
    all_qa_pred: list[dict[str, Any]] = []
    total_audio_sec = 0.0
    total_cost_usd = 0.0
    total_proc_sec = 0.0

    for lec in labels_data.get("lectures", []):
        lid = lec["lecture_id"]
        total_audio_sec += float(lec.get("duration_sec", 0.0))
        all_gold_actions.extend(lec.get("actions", []))
        all_qa_gold.extend(lec.get("qa_pairs", []))

        pred_lec = pred_map.get(lid, {})
        all_pred_actions.extend(pred_lec.get("actions", []))
        all_qa_pred.extend(pred_lec.get("qa_predictions", []))
        total_cost_usd += float(pred_lec.get("cost_usd", 0.0))
        total_proc_sec += float(pred_lec.get("processing_sec", 0.0))

    act = evaluate_actions(all_gold_actions, all_pred_actions)
    qa = evaluate_qa(all_qa_gold, all_qa_pred)

    hours = total_audio_sec / 3600.0 if total_audio_sec > 0 else 1.0
    results = {
        "dataset": labels_data.get("dataset_name", "unknown"),
        "lectures_count": len(labels_data.get("lectures", [])),
        "actions": {
            "precision": act.precision,
            "recall": act.recall,
            "tp": act.true_positives,
            "fp": act.false_positives,
            "fn": act.false_negatives,
        },
        "qa": qa,
        "efficiency_per_hour_audio": {
            "processing_sec_per_hour": round(total_proc_sec / hours, 2),
            "cost_usd_per_hour": round(total_cost_usd / hours, 4),
        },
    }

    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(json.dumps(results, indent=2, ensure_ascii=False), encoding="utf-8")
    return results


def main() -> None:
    parser = argparse.ArgumentParser(description="Evaluate lecture/meeting assistant outputs.")
    parser.add_argument("--labels", type=Path, default=Path("eval/data/labels.sample.json"))
    parser.add_argument("--predictions", type=Path, default=None)
    parser.add_argument("--output", type=Path, default=Path("eval/results.json"))
    args = parser.parse_args()

    res = run_evaluation(args.labels, args.predictions, args.output)
    print(json.dumps(res, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
