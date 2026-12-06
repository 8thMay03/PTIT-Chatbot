"""Unit test cho phần thống kê và phát lại context của scripts.benchmark_rag.

Test thuần: không cần DB, mạng hay LLM.
"""

import json
from pathlib import Path

import pytest

from scripts.benchmark_rag import (
    contexts_from_report,
    latency_stats,
    metric_ks,
    percentile,
    ragas_sample,
    replay_context,
    summarize_generation,
    summarize_ragas,
    summarize_retrieval,
)
from scripts.eval_dataset import EvalCase


def test_percentile_interpolates_and_handles_empty() -> None:
    assert percentile([], 0.5) is None
    assert percentile([5.0], 0.95) == 5.0
    assert percentile([1.0, 2.0, 3.0, 4.0], 0.5) == 2.5
    assert percentile([10.0, 0.0, 20.0], 1.0) == 20.0


def test_latency_stats_skips_unmeasured_values() -> None:
    stats = latency_stats([100.0, None, 300.0])
    assert stats == {"n": 2, "mean": 200.0, "p50": 200.0, "p95": 290.0, "max": 300.0}
    assert latency_stats([None])["n"] == 0


def test_metric_ks_always_ends_with_top_k() -> None:
    assert metric_ks(4) == (1, 3, 4)
    assert metric_ks(1) == (1,)
    assert metric_ks(10) == (1, 3, 5, 10)


def test_replay_context_keeps_prompt_fields_only() -> None:
    context = {
        "chunk_id": "c1",
        "text": "Điều 5",
        "source_name": "so-tay.pdf",
        "legal_clauses": ["2"],
        "score": 0.123456789,
        "vector_score": 0.9,
        "heading": None,
    }
    assert replay_context(context) == {
        "chunk_id": "c1",
        "text": "Điều 5",
        "source_name": "so-tay.pdf",
        "legal_clauses": ["2"],
        "score": 0.123457,
    }


def _retrieval_record(**overrides) -> dict:
    record = {
        "id": "q",
        "query_type": "single_hop",
        "answerable": True,
        "evidence_groups": 1,
        "latency_ms": {"total": 100.0, "retrieve": 40.0},
        "guardrail_allowed": True,
        "strong_context": True,
        "first_hit_rank": 1,
        "all_groups_rank": 1,
        "coverage": {"coverage@4": 1.0},
    }
    record.update(overrides)
    return record


def test_summarize_retrieval_separates_quality_and_gate() -> None:
    records = [
        _retrieval_record(id="hit"),
        _retrieval_record(id="miss", first_hit_rank=None, all_groups_rank=None, coverage={"coverage@4": 0.0}),
        _retrieval_record(id="na_open", answerable=False, evidence_groups=0, coverage={}),
        _retrieval_record(id="na_blocked", answerable=False, evidence_groups=0, coverage={}, strong_context=False),
    ]
    summary = summarize_retrieval(records, top_k=4)

    assert summary["quality"]["cases"] == 2
    assert summary["quality"]["hit@1"] == 0.5
    assert summary["quality"]["mrr"] == 0.5
    assert summary["quality"]["coverage@4"] == 0.5
    assert summary["gate"]["answerable_pass_rate"] == 1.0
    assert summary["gate"]["unanswerable_block_rate"] == 0.5
    assert summary["gate"]["passed_without_all_evidence"] == 1
    assert summary["latency_ms"]["retrieve"]["n"] == 4
    assert summary["latency_ms"]["rerank"]["n"] == 0


def _generation_record(**overrides) -> dict:
    record = {
        "id": "q",
        "query_type": "single_hop",
        "answerable": True,
        "latency_ms": {"ttft": 50.0, "total": 200.0},
        "answer": "Có [1].",
        "answer_status": "answered",
        "replaced": False,
        "refusal": False,
        "citation_valid": True,
        "slot_coverage": 1.0,
    }
    record.update(overrides)
    return record


def test_summarize_generation_scores_answers_and_refusals() -> None:
    records = [
        _generation_record(id="ok"),
        _generation_record(id="partial", slot_coverage=0.5, citation_valid=False),
        _generation_record(id="error", error="TimeoutError: x", latency_ms={"total": None}),
        _generation_record(id="na_refused", answerable=False, refusal=True, answer_status="no_context", slot_coverage=None),
        _generation_record(id="na_answered", answerable=False, slot_coverage=None),
    ]
    summary = summarize_generation(records)

    assert summary["errors"] == 1
    assert summary["answerable"]["cases"] == 2
    assert summary["answerable"]["slot_coverage"] == 0.75
    assert summary["answerable"]["full_slot_rate"] == 0.5
    assert summary["answerable"]["citation_valid_rate"] == 0.5
    assert summary["unanswerable"]["correct_refusal_rate"] == 0.5
    assert summary["latency_ms"]["ttft"]["n"] == 4


def test_contexts_from_report_skips_missing_empty_and_gated(tmp_path: Path) -> None:
    report = {
        "stage": "retrieval",
        "eval": {"top_k": 4},
        "cases": [
            {"id": "a", "contexts": [{"text": "x"}], "strong_context": True},
            {"id": "b", "contexts": [], "strong_context": False},
            {"id": "c", "contexts": [{"text": "y"}], "strong_context": False},
        ],
    }
    path = tmp_path / "retrieval.json"
    path.write_text(json.dumps(report), encoding="utf-8")
    cases = [EvalCase(id=case_id, query="?") for case_id in ("a", "b", "c", "d")]

    selected, source = contexts_from_report(path, cases, respect_gate=False)
    assert sorted(selected) == ["a", "c"]
    assert source["skipped"] == {"missing": ["d"], "no_context": ["b"], "gated": []}

    selected, source = contexts_from_report(path, cases, respect_gate=True)
    assert sorted(selected) == ["a"]
    assert source["skipped"]["gated"] == ["c"]


def test_contexts_from_report_rejects_other_reports(tmp_path: Path) -> None:
    path = tmp_path / "other.json"
    path.write_text(json.dumps({"stage": "generation", "cases": []}), encoding="utf-8")
    with pytest.raises(SystemExit):
        contexts_from_report(path, [], respect_gate=False)


def test_ragas_sample_needs_reference_contexts_and_answer() -> None:
    record = {
        "id": "q",
        "question": "Học phần bao nhiêu tín chỉ?",
        "answerable": True,
        "ground_truth": "Từ 2 đến 4 tín chỉ.",
        "contexts": [{"text": "Mỗi học phần từ 2 đến 4 tín chỉ."}, {"chunk_id": "no-text"}],
    }
    assert ragas_sample(record, "retrieval") == {
        "id": "q",
        "user_input": "Học phần bao nhiêu tín chỉ?",
        "reference": "Từ 2 đến 4 tín chỉ.",
        "retrieved_contexts": ["Mỗi học phần từ 2 đến 4 tín chỉ."],
        "response": "",
    }
    # Generation cần câu trả lời; retrieval thì không.
    assert ragas_sample(record, "generation") is None
    assert ragas_sample({**record, "answer": "2–4 tín chỉ [1]."}, "generation")["response"] == "2–4 tín chỉ [1]."
    assert ragas_sample({**record, "answerable": False}, "retrieval") is None
    assert ragas_sample({**record, "ground_truth": ""}, "retrieval") is None
    assert ragas_sample({**record, "contexts": []}, "retrieval") is None
    assert ragas_sample({**record, "error": "boom"}, "retrieval") is None


def test_summarize_ragas_ignores_failed_scores() -> None:
    names = ("context_precision", "context_recall")
    records = [
        {"id": "a", "query_type": "single_hop", "ragas": {"context_precision": 1.0, "context_recall": 0.5}},
        {
            "id": "b",
            "query_type": "multi_hop",
            "ragas": {"context_precision": 0.5, "context_recall": None},
            "ragas_errors": {"context_recall": "TimeoutError"},
        },
        {"id": "unscored", "query_type": "single_hop"},
    ]
    summary = summarize_ragas(records, names)

    assert summary["cases"] == 2
    assert summary["errors"] == 1
    assert summary["context_precision"] == 0.75
    assert summary["context_recall"] == 0.5
    assert summary["by_query_type"]["multi_hop"] == {"cases": 1, "context_precision": 0.5, "context_recall": None}
