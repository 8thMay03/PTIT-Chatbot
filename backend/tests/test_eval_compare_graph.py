"""So báo cáo truy xuất có và không có đồ thị quy chế; số đoạn mỗi câu được phép khác nhau."""

import pytest

from evaluation.benchmark import retrieve_case, summarize_retrieval
from evaluation.compare_graph import compare, config_differences, print_comparison
from evaluation.dataset import EvalCase, EvidenceGroup


def _case(case_id, *, coverage, groups=2, strong=True, answerable=True, split="dev", contexts=4, graph=None) -> dict:
    return {
        "id": case_id,
        "question": f"Câu {case_id}?",
        "split": split,
        "answerable": answerable,
        "evidence_groups": groups if answerable else 0,
        "all_groups_rank": contexts if coverage == 1.0 else None,
        "strong_context": strong,
        "coverage": {"coverage@4": min(coverage, 0.5), "coverage_all": coverage} if answerable else {},
        "contexts": [{}] * contexts,
        "latency_ms": {"total": 100.0 + contexts},
        "graph": {"regulation": graph} if graph else {},
    }


def _report(*cases, top_k=6, **config) -> dict:
    return {"eval": {"top_k": top_k}, "config": config, "cases": list(cases)}


def test_lists_every_case_that_changes_and_splits_dev_from_test(capsys) -> None:
    graph = {"mode": "extend", "reason": "matched", "added": 2}
    before = _report(
        _case("a", coverage=0.5), _case("b", coverage=1.0, split="test"), _case("c", coverage=1.0),
        _case("k", coverage=0, answerable=False, strong=False),
    )
    after = _report(
        _case("a", coverage=1.0, contexts=6, graph=graph), _case("b", coverage=0.5, split="test"), _case("c", coverage=1.0),
        _case("k", coverage=0, answerable=False, strong=True), top_k=4,
    )
    result = compare(before, after)

    assert [(item["id"], item["change"]) for item in result["changed"]] == [("a", "tốt lên"), ("b", "xấu đi"), ("k", "xấu đi")]
    assert [side["all_groups"] for side in result["splits"]["dev"]] == [0.5, 1.0]
    assert [side["all_groups"] for side in result["splits"]["test"]] == [1.0, 0.0]
    assert [side["refused"] for side in result["splits"]["tất cả"]] == [1.0, 0.0]
    assert result["graph"] == {"added": 1, "gathered": 0}
    print_comparison({**result, "config_differences": ["reranker_model"]})
    output = capsys.readouterr().out
    assert "CẢNH BÁO" in output and "[tốt lên] a (dev): phủ 50% -> 100%" in output


def test_old_reports_without_coverage_all_still_compare() -> None:
    old = _case("a", coverage=1.0)
    old["coverage"] = {"coverage@6": 1.0}
    assert compare(_report(old), _report(_case("a", coverage=1.0)))["changed"] == []


def test_different_datasets_are_rejected() -> None:
    with pytest.raises(SystemExit, match="không cùng bộ"):
        compare(_report(_case("a", coverage=1.0)), _report(_case("b", coverage=1.0)))


def test_only_non_graph_settings_are_reported_as_differences() -> None:
    before = _report(reranker_model="x", graph_regulation_enabled=False)
    after = _report(reranker_model="y", graph_regulation_enabled=True)
    assert config_differences(before, after) == ["reranker_model"]


def test_benchmark_counts_chunks_added_after_top_k() -> None:
    texts = ["thi hộ bị đình chỉ", "nhà ăn", "không được đi thực tập"]

    class Chain:
        def iter_retrieve_context(self, question, top_k):
            contexts = [{"chunk_id": str(i), "text": text} for i, text in enumerate(texts)]
            debug = {"graph": {"regulation": {"added": 1, "mode": "extend"}}}
            yield {"result": {"contexts": contexts, "retrieval_debug": debug, "guardrail_allowed": True, "strong_context": True}}

    case = EvalCase(id="a", query="q", evidence=(EvidenceGroup((("đình chỉ",),)), EvidenceGroup((("thực tập",),))))
    record = {"id": "a", "question": "q", "query_type": "x", "answerable": True, "split": "dev", "evidence_groups": 2}
    record |= retrieve_case(Chain(), case, 2)
    assert record["coverage"] == {"coverage@2": 0.5, "coverage_all": 1.0} and record["graph"]["regulation"]["added"] == 1
    quality = summarize_retrieval([record], 2)["quality"]
    assert (quality["coverage_all"], quality["all_groups@2"], quality["mean_contexts"]) == (1.0, 1.0, 3.0)
