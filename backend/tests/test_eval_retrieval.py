"""Unit test cho phần chấm điểm của evaluation.retrieval.

Toàn bộ test thuần, không cần mạng, không cần OPENAI_API_KEY, không cần DB:
module chỉ import thư viện chuẩn ở top-level.
"""

import importlib
from pathlib import Path

import pytest

from evaluation.dataset import EvidenceGroup
from evaluation.retrieval import UNKNOWN_GROUP

FIXTURES = Path(__file__).parent / "fixtures"


def _load_module(monkeypatch: pytest.MonkeyPatch):
    """Nạp lại module trong môi trường không có key để chứng minh không phụ thuộc."""

    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.delenv("OPENAI_COMPATIBLE_API_KEY", raising=False)
    module = importlib.import_module("evaluation.retrieval")
    return importlib.reload(module)


def test_module_imports_without_api_key(monkeypatch: pytest.MonkeyPatch) -> None:
    module = _load_module(monkeypatch)
    assert hasattr(module, "compute_metrics")
    assert hasattr(module, "run_case")


def test_normalize_text_strips_html_and_folds_case() -> None:
    from evaluation.retrieval import normalize_text

    assert normalize_text("<b>Học&nbsp;Phí</b>") == "học phí"
    assert normalize_text("  ĐẠI   học\n\nPTIT  ") == "đại học ptit"
    assert normalize_text("") == ""


def test_normalize_text_keeps_text_after_literal_less_than() -> None:
    from evaluation.retrieval import normalize_text

    # Ô bảng TOEIC trong Sổ tay D26: "<225" không phải thẻ HTML, không được nuốt phần sau.
    cell = "|A1 (<225)\\*|A2 (225)\\*|\n|Course 3 Plus<br/>(2 tín chỉ)|"
    assert "course 3 plus (2 tín chỉ)" in normalize_text(cell)
    assert normalize_text("điểm < 4,0 là F") == "điểm < 4,0 là f"


def test_normalize_text_applies_nfkc_compatibility() -> None:
    from evaluation.retrieval import normalize_text

    # ﬁ (U+FB01) là ký tự tương thích, NFKC tách thành "fi".
    assert normalize_text("ﬁle") == "file"
    # Dấu tiếng Việt dạng tổ hợp (a + U+0323) phải về dạng dựng sẵn như trong kho.
    composed = normalize_text("đa\u0323i học")
    assert composed == normalize_text("đại học")
    assert composed == "đại học"


def _term_groups(*terms: str) -> tuple[EvidenceGroup, ...]:
    """Mỗi term một nhóm bằng chứng một slot."""

    return tuple(EvidenceGroup(terms=((term,),)) for term in terms)


def test_first_hit_matches_any_group_after_normalization() -> None:
    from evaluation.dataset import first_hit, group_ranks

    contexts = [
        {"text": "Thông tin thư viện và thẻ đọc."},
        {"text": "Mức <b>học phí</b> tín chỉ năm 2026."},
        {"text": "Quy chế thi cuối kỳ."},
    ]

    assert first_hit(group_ranks(contexts, _term_groups("học phí"))) == (2, "học phí")

    # Nhiều nhóm: chỉ cần một nhóm thỏa là trúng.
    assert first_hit(group_ranks(contexts, _term_groups("không có ở đâu", "thẻ đọc"))) == (1, "thẻ đọc")

    # Term viết hoa vẫn khớp sau casefold.
    rank, _ = first_hit(group_ranks(contexts, _term_groups("QUY CHẾ THI")))
    assert rank == 3

    assert first_hit(group_ranks(contexts, _term_groups("không tồn tại"))) == (None, None)
    assert first_hit(group_ranks([], _term_groups("bất kỳ"))) == (None, None)


def test_compute_metrics_hits_and_mrr() -> None:
    from evaluation.retrieval import compute_metrics

    ranks = [1, None, 4, 10, None, 2]
    metrics = compute_metrics(ranks)
    assert metrics["cases"] == 6
    # Giá trị được làm tròn 6 chữ số thập phân trong báo cáo.
    assert metrics["hit@1"] == pytest.approx(1 / 6, abs=1e-6)
    assert metrics["hit@4"] == pytest.approx(3 / 6, abs=1e-6)
    assert metrics["hit@10"] == pytest.approx(4 / 6, abs=1e-6)
    assert metrics["mrr"] == pytest.approx((1 + 0 + 0.25 + 0.1 + 0 + 0.5) / 6, abs=1e-6)


def test_compute_metrics_empty_and_edge_values() -> None:
    from evaluation.retrieval import compute_metrics

    empty = compute_metrics([])
    assert empty["cases"] == 0
    assert empty["mrr"] == 0.0

    all_miss = compute_metrics([None, None])
    assert all_miss["hit@1"] == 0.0
    assert all_miss["mrr"] == 0.0

    first = compute_metrics([1])
    assert first["hit@1"] == 1.0
    assert first["mrr"] == 1.0


def test_coverage_by_k_partial_and_full_coverage() -> None:
    from evaluation.dataset import coverage_by_k, group_ranks
    from evaluation.retrieval import METRIC_KS

    contexts = [
        {"text": "Học phí tín chỉ năm 2026."},
        {"text": "Thông tin thư viện."},
        {"text": "Thời hạn đóng học phí là cuối tháng 9."},
        {"text": "Chính sách học bổng."},
    ]

    def coverage(*terms: str) -> dict[str, float]:
        return coverage_by_k(group_ranks(contexts, _term_groups(*terms)), METRIC_KS)

    metrics = coverage("học phí", "thời hạn đóng học phí")
    assert metrics["coverage@1"] == 0.5  # chỉ phủ được nhóm "học phí"
    assert metrics["coverage@4"] == 1.0
    assert metrics["coverage@10"] == 1.0  # ít context hơn k thì lấy tất cả

    # Term không xuất hiện ở đâu cả.
    assert coverage("không tồn tại")["coverage@4"] == 0.0

    # HTML và chữ hoa được chuẩn hóa trước khi so.
    html_contexts = [{"text": "Mức <b>HỌC PHÍ</b> tín chỉ."}]
    assert coverage_by_k(group_ranks(html_contexts, _term_groups("học phí")), (1,))["coverage@1"] == 1.0


def test_compute_coverage_metrics_mean_and_skips_missing() -> None:
    from evaluation.retrieval import compute_coverage_metrics

    coverages = [
        {"coverage@1": 1.0, "coverage@4": 1.0, "coverage@10": 1.0},
        {"coverage@1": 0.0, "coverage@4": 0.5, "coverage@10": 0.5},
        {},  # câu thiếu dữ liệu coverage bị bỏ khỏi trung bình
    ]
    metrics = compute_coverage_metrics(coverages)
    assert metrics["coverage@1"] == 0.5
    assert metrics["coverage@4"] == 0.75
    assert metrics["coverage@10"] == 0.75

    assert compute_coverage_metrics([])["coverage@1"] == 0.0


def test_diacritics_group_classification() -> None:
    from evaluation.retrieval import diacritics_group

    assert diacritics_group("Học phí là bao nhiêu?") == "co_dau"
    assert diacritics_group("cho minh hoi thu tuc nhap hoc?") == "khong_dau"
    assert diacritics_group("tuition fee") == "khong_dau"


def test_aggregate_metrics_groups_and_overall() -> None:
    from evaluation.retrieval import aggregate_metrics

    cases = [
        {
            "id": "a",
            "first_hit_rank": 1,
            "diacritics": "co_dau",
            "question_type": "tuition",
            "source": "so_tay",
            "coverage": {"coverage@1": 1.0, "coverage@4": 1.0, "coverage@10": 1.0},
        },
        {
            "id": "b",
            "first_hit_rank": None,
            "diacritics": "khong_dau",
            "question_type": "tuition",
            "source": "so_tay",
            "coverage": {"coverage@1": 0.0, "coverage@4": 0.0, "coverage@10": 0.5},
        },
        {
            "id": "c",
            "first_hit_rank": 2,
            "diacritics": "co_dau",
            "question_type": UNKNOWN_GROUP,
            "source": UNKNOWN_GROUP,
            "coverage": {"coverage@1": 0.5, "coverage@4": 1.0, "coverage@10": 1.0},
        },
    ]

    metrics = aggregate_metrics(cases)
    assert metrics["overall"]["cases"] == 3
    assert metrics["overall"]["hit@1"] == pytest.approx(1 / 3, abs=1e-6)
    assert metrics["overall"]["mrr"] == pytest.approx((1 + 0 + 0.5) / 3, abs=1e-6)
    assert metrics["overall"]["coverage@1"] == pytest.approx(0.5, abs=1e-6)
    assert metrics["overall"]["coverage@4"] == pytest.approx(2 / 3, abs=1e-6)

    assert set(metrics["by_diacritics"]) == {"co_dau", "khong_dau"}
    assert metrics["by_diacritics"]["khong_dau"]["hit@1"] == 0.0
    assert metrics["by_diacritics"]["co_dau"]["coverage@1"] == pytest.approx(0.75, abs=1e-6)
    assert metrics["by_question_type"]["tuition"]["cases"] == 2
    assert metrics["by_source"]["so_tay"]["hit@1"] == pytest.approx(0.5)


def test_section_dominance_counts_each_case_once_within_top_k() -> None:
    from evaluation.retrieval import aggregate_metrics, section_dominance

    def retrieved(*sections: tuple[int, str]) -> list[dict]:
        return [
            {"rank": rank, "source_name": "so-tay.md", "heading": path.rsplit(" > ", 1)[-1], "section_path": path}
            for rank, path in sections
        ]

    big = "Chương III > 2. Khóa học"
    cases = [
        # Cùng section hai lần trong top-4 vẫn chỉ tính một câu.
        {"retrieved": retrieved((1, big), (2, big), (3, "Chương VI > Điều 33"))},
        {"retrieved": retrieved((1, "Chương VI > Điều 33"), (5, big))},
        {"retrieved": retrieved((4, big))},
    ]

    dominance = section_dominance(cases)

    assert dominance["k"] == 4
    assert dominance["max_share"] == pytest.approx(2 / 3, abs=1e-6)
    assert dominance["top"][0] == {"section": f"so-tay.md :: {big}", "cases": 2, "share": pytest.approx(2 / 3, abs=1e-6)}
    assert dominance["top"][1]["cases"] == 2

    full = [{**case, "first_hit_rank": None, "diacritics": "co_dau", "question_type": "x", "source": "y"} for case in cases]
    assert aggregate_metrics(full)["section_dominance"] == dominance


def test_section_dominance_falls_back_to_heading_for_old_reports() -> None:
    from evaluation.retrieval import report_dominance

    old_report = {
        "metrics": {"overall": {"cases": 2}},
        "cases": [
            {"retrieved": [{"rank": 1, "source_name": "", "heading": "2. Khóa học"}]},
            {"retrieved": [{"rank": 2, "source_name": "", "heading": "2. Khóa học"}]},
        ],
    }

    dominance = report_dominance(old_report)

    assert dominance["top"] == [{"section": "2. Khóa học", "cases": 2, "share": 1.0}]
    assert dominance["max_share"] == 1.0


def test_collect_metric_rows_flattens_groups_for_compare() -> None:
    from evaluation.retrieval import collect_metric_rows

    # Báo cáo schema v1 (chưa có coverage): chỉ giữ các metric thực sự có.
    metrics_v1 = {
        "overall": {"cases": 2, "hit@1": 0.5, "hit@4": 1.0, "hit@10": 1.0, "mrr": 0.75},
        "by_diacritics": {
            "co_dau": {"cases": 1, "hit@1": 1.0, "hit@4": 1.0, "hit@10": 1.0, "mrr": 1.0},
        },
    }
    rows = collect_metric_rows(metrics_v1)
    assert rows["overall"]["hit@1"] == 0.5
    assert rows["by_diacritics.co_dau"]["mrr"] == 1.0
    assert set(rows["overall"]) == {"hit@1", "hit@4", "hit@10", "mrr"}

    # Báo cáo schema v2: đủ cả coverage.
    metrics_v2 = {
        "overall": {
            "cases": 2,
            "hit@1": 0.5,
            "hit@4": 1.0,
            "hit@10": 1.0,
            "mrr": 0.75,
            "coverage@1": 0.5,
            "coverage@4": 1.0,
            "coverage@10": 1.0,
        }
    }
    rows_v2 = collect_metric_rows(metrics_v2)
    assert rows_v2["overall"]["coverage@1"] == 0.5
    assert "coverage@10" in rows_v2["overall"]


def test_cached_embedding_model_reuses_cache_and_persists(tmp_path, monkeypatch: pytest.MonkeyPatch) -> None:
    module = _load_module(monkeypatch)
    cache_file = tmp_path / "cache.json"

    class FakeInner:
        model_name = "fake-model"

        def __init__(self) -> None:
            self.calls: list[list[str]] = []

        def embed(self, texts: list[str]) -> list[list[float]]:
            self.calls.append(list(texts))
            return [[float(len(text)), 1.0] for text in texts]

    inner = FakeInner()
    cached = module.CachedEmbeddingModel(inner, "openai", "fake-model", cache_file)

    first = cached.embed(["aaaa", "bbbbbb"])
    assert first == [[4.0, 1.0], [6.0, 1.0]]
    assert inner.calls == [["aaaa", "bbbbbb"]]
    assert (cached.cache_hits, cached.cache_misses) == (0, 2)
    assert cache_file.exists()

    second_model = module.CachedEmbeddingModel(FakeInner(), "openai", "fake-model", cache_file)
    second = second_model.embed(["bbbbbb", "aaaa", "ccccccc"])
    # Hai câu cũ lấy từ cache, chỉ câu mới gọi API.
    assert second == [[6.0, 1.0], [4.0, 1.0], [7.0, 1.0]]
    assert second_model.inner.calls == [["ccccccc"]]
    assert (second_model.cache_hits, second_model.cache_misses) == (2, 1)

    # Khác model thì khác khóa cache.
    third_model = module.CachedEmbeddingModel(FakeInner(), "openai", "other-model", cache_file)
    third_model.embed(["aaaa"])
    assert third_model.inner.calls == [["aaaa"]]


def test_cache_key_is_model_and_text_sensitive() -> None:
    from evaluation.retrieval import CachedEmbeddingModel

    base = CachedEmbeddingModel.cache_key("openai", "m1", "text")
    assert base == CachedEmbeddingModel.cache_key("openai", "m1", "text")
    assert base != CachedEmbeddingModel.cache_key("openai", "m2", "text")
    assert base != CachedEmbeddingModel.cache_key("openai", "m1", "text khác")


def test_load_dataset_reads_v2_and_rejects_other_formats(tmp_path) -> None:
    import json

    from evaluation.retrieval import load_dataset

    good = tmp_path / "good.json"
    good.write_text(
        json.dumps(
            {
                "schema_version": 2,
                "cases": [
                    {
                        "id": "q1",
                        "query": "Học phí?",
                        "query_type": "single_hop",
                        "ground_truth": "Theo tín chỉ.",
                        "evidence": [{"doc_id": "quy_che.pdf", "terms": ["học phí"]}],
                    }
                ],
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    assert load_dataset(good) == [
        {
            "id": "q1",
            "question": "Học phí?",
            "evidence": (EvidenceGroup(terms=(("học phí",),), doc_id="quy_che.pdf"),),
            "source": "quy_che.pdf",
            "question_type": "single_hop",
            "split": "unknown",
        }
    ]

    legacy = tmp_path / "legacy.json"
    legacy.write_text('[{"id": "q2", "question": "Thi lại?", "expected_terms": ["thi lại"]}]', encoding="utf-8")
    with pytest.raises(ValueError, match="schema v2"):
        load_dataset(legacy)


def test_select_cases_skips_cases_without_evidence_and_filters_split() -> None:
    from evaluation.dataset import load_cases
    from evaluation.retrieval import select_cases

    dataset = load_cases(FIXTURES / "eval_schema_v2_example.json")

    cases, skipped = select_cases(dataset)
    assert skipped == ["ex_global_registration_timeline", "ex_unanswerable_cutoff_score"]
    assert {case["question_type"] for case in cases} == {"single_hop", "comparison", "multi_hop", "aggregation"}

    dev_cases, dev_skipped = select_cases(dataset, "dev")
    assert [case["id"] for case in dev_cases] == ["ex_single_hop_engineer_min_credits"]
    assert dev_skipped == []

    with pytest.raises(ValueError, match="không có câu nào"):
        select_cases(dataset, "missing-split")


def test_run_case_reports_all_groups_rank_for_multi_group_evidence() -> None:
    from evaluation.retrieval import run_case

    evidence = (EvidenceGroup(terms=(("25 tín chỉ",),)), EvidenceGroup(terms=(("12 tín chỉ",),)))
    contexts = [
        {"chunk_id": "a", "text": "Kỳ phụ tối đa 12 tín chỉ."},
        {"chunk_id": "b", "text": "khác"},
        {"chunk_id": "c", "text": "Kỳ chính tối đa 25 tín chỉ."},
    ]

    outcome = run_case("?", lambda _query: contexts, evidence)

    assert outcome["first_hit_rank"] == 1
    assert outcome["matched_term"] == "12 tín chỉ"
    assert outcome["all_groups_rank"] == 3
    assert outcome["coverage"] == {"coverage@1": 0.5, "coverage@4": 1.0, "coverage@10": 1.0}
    assert [item["chunk_id"] for item in outcome["retrieved"]] == ["a", "b", "c"]


def test_aggregate_metrics_adds_all_groups_only_for_v4_cases() -> None:
    from evaluation.retrieval import aggregate_metrics

    base = {"diacritics": "co_dau", "question_type": "multi_hop", "source": "x", "coverage": {}}
    cases = [
        {**base, "id": "a", "first_hit_rank": 1, "all_groups_rank": 3},
        {**base, "id": "b", "first_hit_rank": 2, "all_groups_rank": None},
    ]

    overall = aggregate_metrics(cases)["overall"]
    assert overall["hit@1"] == 0.5
    assert overall["all_groups@1"] == 0.0
    assert overall["all_groups@4"] == 0.5
    assert overall["all_groups@10"] == 0.5

    old = [{key: value for key, value in case.items() if key != "all_groups_rank"} for case in cases]
    assert "all_groups@4" not in aggregate_metrics(old)["overall"]


def _minimal_report(strategy: str | None, fingerprint: str) -> dict:
    corpus = {"fingerprint": fingerprint}
    config = {}
    if strategy is not None:
        corpus["chunk_strategy"] = strategy
        config["chunk_strategy"] = strategy
    return {
        "mode": "hybrid",
        "corpus": corpus,
        "config": config,
        "dataset": {"cases": 1, "sha256": "d"},
        "eval": {"top_k": 10},
        "git": {},
        "metrics": {"overall": {"cases": 1, "hit@1": 0.5}},
    }


def test_compare_explains_fingerprint_difference_by_chunk_strategy(tmp_path, capsys) -> None:
    import json

    from evaluation.retrieval import compare_reports

    legal, fixed, old = tmp_path / "legal.json", tmp_path / "fixed.json", tmp_path / "old.json"
    legal.write_text(json.dumps(_minimal_report("legal", "aaa")), encoding="utf-8")
    fixed.write_text(json.dumps(_minimal_report("fixed", "bbb")), encoding="utf-8")
    old.write_text(json.dumps(_minimal_report(None, "ccc")), encoding="utf-8")

    assert compare_reports(legal, fixed) == 0
    output = capsys.readouterr().out
    assert "chunk_strategy=legal" in output and "chunk_strategy=fixed" in output
    assert "hai bộ đoạn (chunk_strategy) khác nhau" in output

    # Báo cáo cũ (chưa ghi chiến lược) được coi là bộ legal: khác kho thật thì vẫn cảnh báo.
    compare_reports(legal, old)
    assert "kho tài liệu (fingerprint) khác nhau" in capsys.readouterr().out


def test_cli_accepts_chunk_strategy() -> None:
    from evaluation.retrieval import CONFIG_FIELDS, parse_args

    assert parse_args(["--chunk-strategy", "fixed"]).chunk_strategy == "fixed"
    assert parse_args([]).chunk_strategy is None
    assert "chunk_strategy" in CONFIG_FIELDS
    with pytest.raises(SystemExit):
        parse_args(["--chunk-strategy", "khac"])


def test_measuring_fixed_set_on_corpus_without_fixed_chunks_stops_with_clear_error(monkeypatch, capsys) -> None:
    from sqlalchemy import create_engine
    from sqlalchemy.orm import sessionmaker
    from sqlalchemy.pool import StaticPool

    from app.core.config import settings
    from app.db import session as db_session
    from app.db.models import Base
    from evaluation import retrieval

    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    monkeypatch.setattr(db_session, "SessionLocal", sessionmaker(bind=engine))
    monkeypatch.setattr(settings, "chunk_strategy", settings.chunk_strategy)
    monkeypatch.setattr(retrieval, "evaluate_with_dataset", lambda *args: pytest.fail("không được chạy đánh giá"))

    code = retrieval.main(["--chunk-strategy", "fixed"])

    assert code != 0
    output = capsys.readouterr()
    assert "FIXED_CHUNKS_ENABLED" in output.out + output.err


# ---------------------------------------------------------------------------
# Phân rã câu hỏi (2026-12-06-query-decomposition)
# ---------------------------------------------------------------------------
def test_config_fields_include_query_decomposition(monkeypatch: pytest.MonkeyPatch) -> None:
    from app.core.config import settings
    from evaluation.retrieval import CONFIG_FIELDS, snapshot_config

    assert "query_decomposition_enabled" in CONFIG_FIELDS
    assert "query_decomposition_max_queries" in CONFIG_FIELDS

    monkeypatch.setattr(settings, "query_decomposition_enabled", True)
    monkeypatch.setattr(settings, "query_decomposition_max_queries", 4)
    config = snapshot_config()
    assert config["query_decomposition_enabled"] is True
    assert config["query_decomposition_max_queries"] == 4


def test_uses_llm_queries_includes_decomposition(monkeypatch: pytest.MonkeyPatch) -> None:
    from app.core.config import settings
    from evaluation.retrieval import uses_llm_queries

    monkeypatch.setattr(settings, "query_correction_enabled", False)
    monkeypatch.setattr(settings, "query_rewrite_use_llm", False)
    monkeypatch.setattr(settings, "multi_query_use_llm", False)
    monkeypatch.setattr(settings, "query_decomposition_enabled", False)
    assert uses_llm_queries() is False

    monkeypatch.setattr(settings, "query_decomposition_enabled", True)
    # Phân rã câu hỏi gọi LLM nên không đoán trước truy vấn: không làm ấm cache trước.
    assert uses_llm_queries() is True


def test_decomposition_summary_counts_cases_and_latency() -> None:
    from evaluation.retrieval import decomposition_summary

    assert decomposition_summary([]) == {
        "enabled": False,
        "cases": 0,
        "decomposed": 0,
        "mean_sub_queries": 0.0,
        "mean_latency_ms": None,
        "reasons": {},
    }

    cases = [
        {"decomposition": {"decomposed": True, "sub_queries": ["a", "b"], "reason": "decomposed", "elapsed_ms": 120.0}},
        {"decomposition": {"decomposed": False, "sub_queries": [], "reason": "single_intent", "elapsed_ms": 80.0}},
        {"decomposition": {"decomposed": True, "sub_queries": ["a", "b", "c"], "reason": "decomposed", "elapsed_ms": 100.0}},
        {"id": "no-trace"},
    ]

    summary = decomposition_summary(cases)

    assert summary["enabled"] is True
    assert summary["cases"] == 3
    assert summary["decomposed"] == 2
    assert summary["mean_sub_queries"] == 2.5
    assert summary["mean_latency_ms"] == 100.0
    assert summary["reasons"] == {"decomposed": 2, "single_intent": 1}


def test_print_summary_reports_decomposition(tmp_path: Path, capsys) -> None:
    from evaluation.retrieval import print_summary

    report = {
        "mode": "full",
        "eval": {"top_k": 4},
        "dataset": {"cases": 2},
        "elapsed_seconds": 1.0,
        "corpus": {"fingerprint": "abc", "documents": 1, "chunks": 2, "embedded_chunks": 2, "chunk_strategy": "legal"},
        "git": {},
        "embedding": {"model": None},
        "config": {"chunk_strategy": "legal"},
        "metrics": {
            "overall": {},
            "by_diacritics": {},
            "by_question_type": {},
            "by_source": {},
            "section_dominance": {"k": 4, "max_share": 0.0, "top": []},
        },
        "decomposition": {
            "enabled": True,
            "cases": 2,
            "decomposed": 1,
            "mean_sub_queries": 2.0,
            "mean_latency_ms": 95.0,
            "reasons": {"decomposed": 1, "single_intent": 1},
        },
    }

    print_summary(report)

    output = capsys.readouterr().out
    assert "phân rã câu hỏi: 1/2 câu được tách" in output
    assert "trung bình 2.00 truy vấn con" in output
    assert "decomposed=1" in output


def test_full_mode_decomposition_matches_rag_chain(monkeypatch: pytest.MonkeyPatch) -> None:
    """Chế độ full phải chạy cùng pipeline phân rã như ``RagChain.iter_answer_context``.

    Chỉ thay các thành phần nặng (vector store, BM25, retriever, reranker) bằng stub: phần
    điều phối phân rã / trộn round-robin là mã thật của ``evaluation.retrieval``.
    """

    import evaluation.retrieval as eval_retrieval
    from app.core.config import settings
    from app.generation.query_decomposer import QueryDecompositionResult

    monkeypatch.setattr(settings, "query_decomposition_enabled", True)
    monkeypatch.setattr(settings, "reranker_enabled", False)
    monkeypatch.setattr(settings, "hybrid_candidate_multiplier", 1)

    chunks = {
        "ý một": [{"chunk_id": "a1", "text": "t", "score": 0.9, "vector_score": 0.9}],
        "ý hai": [{"chunk_id": "b1", "text": "t", "score": 0.5, "vector_score": 0.5}],
    }
    seen: list[str] = []

    class StubRetriever:
        def __init__(self, **kwargs) -> None:
            pass

        def retrieve(self, query: str, top_k: int, dataset_ids=None) -> list[dict]:
            seen.append(query)
            return [dict(chunk) for chunk in chunks.get(query, [])][:top_k]

    class StubDecomposer:
        def decompose(self, query: str, budget=None) -> QueryDecompositionResult:
            return QueryDecompositionResult(
                sub_queries=["ý một", "ý hai"], decomposed=True, reason="decomposed"
            )

    monkeypatch.setattr("app.vectordb.create_vector_store", lambda: object())
    monkeypatch.setattr("app.retrieval.bm25.BM25Search", lambda: object())
    retriever_module = importlib.import_module("app.retrieval.retriever")
    monkeypatch.setattr(retriever_module, "Retriever", StubRetriever)
    monkeypatch.setattr(
        "app.generation.query_rewriter.VietnameseQueryRewriter.rewrite",
        lambda self, question, history=None, budget=None, correction=None: question,
    )
    monkeypatch.setattr(
        "app.generation.query_decomposer.VietnameseQueryDecomposer", StubDecomposer
    )

    trace: dict = {}
    retrieval_fn = eval_retrieval.build_retrieval_fn("full", top_k=2, embedding_model=object(), trace=trace)
    contexts = retrieval_fn("câu ghép nhiều ý")

    # Đã bỏ qua multi-query: mỗi truy vấn con được truy xuất đúng một lần (song song nên không
    # xét thứ tự gọi).
    assert sorted(seen) == ["ý hai", "ý một"]
    # Trộn round-robin giữ chunk của cả hai ý.
    assert [context["chunk_id"] for context in contexts] == ["a1", "b1"]
    assert trace["decomposition"]["decomposed"] is True
    assert trace["decomposition"]["sub_queries"] == ["ý một", "ý hai"]
    assert isinstance(trace["decomposition"]["elapsed_ms"], float)
