"""Unit test cho phần chấm điểm của scripts.eval_retrieval.

Toàn bộ test thuần, không cần mạng, không cần OPENAI_API_KEY, không cần DB:
module chỉ import thư viện chuẩn ở top-level.
"""

import importlib
from pathlib import Path

import pytest

from scripts.eval_dataset import EvidenceGroup
from scripts.eval_retrieval import UNKNOWN_GROUP

FIXTURES = Path(__file__).parent / "fixtures"


def _load_module(monkeypatch: pytest.MonkeyPatch):
    """Nạp lại module trong môi trường không có key để chứng minh không phụ thuộc."""

    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.delenv("OPENAI_COMPATIBLE_API_KEY", raising=False)
    module = importlib.import_module("scripts.eval_retrieval")
    return importlib.reload(module)


def test_module_imports_without_api_key(monkeypatch: pytest.MonkeyPatch) -> None:
    module = _load_module(monkeypatch)
    assert hasattr(module, "compute_metrics")
    assert hasattr(module, "run_case")


def test_normalize_text_strips_html_and_folds_case() -> None:
    from scripts.eval_retrieval import normalize_text

    assert normalize_text("<b>Học&nbsp;Phí</b>") == "học phí"
    assert normalize_text("  ĐẠI   học\n\nPTIT  ") == "đại học ptit"
    assert normalize_text("") == ""


def test_normalize_text_keeps_text_after_literal_less_than() -> None:
    from scripts.eval_retrieval import normalize_text

    # Ô bảng TOEIC trong Sổ tay D26: "<225" không phải thẻ HTML, không được nuốt phần sau.
    cell = "|A1 (<225)\\*|A2 (225)\\*|\n|Course 3 Plus<br/>(2 tín chỉ)|"
    assert "course 3 plus (2 tín chỉ)" in normalize_text(cell)
    assert normalize_text("điểm < 4,0 là F") == "điểm < 4,0 là f"


def test_normalize_text_applies_nfkc_compatibility() -> None:
    from scripts.eval_retrieval import normalize_text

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
    from scripts.eval_dataset import first_hit, group_ranks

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
    from scripts.eval_retrieval import compute_metrics

    ranks = [1, None, 4, 10, None, 2]
    metrics = compute_metrics(ranks)
    assert metrics["cases"] == 6
    # Giá trị được làm tròn 6 chữ số thập phân trong báo cáo.
    assert metrics["hit@1"] == pytest.approx(1 / 6, abs=1e-6)
    assert metrics["hit@4"] == pytest.approx(3 / 6, abs=1e-6)
    assert metrics["hit@10"] == pytest.approx(4 / 6, abs=1e-6)
    assert metrics["mrr"] == pytest.approx((1 + 0 + 0.25 + 0.1 + 0 + 0.5) / 6, abs=1e-6)


def test_compute_metrics_empty_and_edge_values() -> None:
    from scripts.eval_retrieval import compute_metrics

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
    from scripts.eval_dataset import coverage_by_k, group_ranks
    from scripts.eval_retrieval import METRIC_KS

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
    from scripts.eval_retrieval import compute_coverage_metrics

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
    from scripts.eval_retrieval import diacritics_group

    assert diacritics_group("Học phí là bao nhiêu?") == "co_dau"
    assert diacritics_group("cho minh hoi thu tuc nhap hoc?") == "khong_dau"
    assert diacritics_group("tuition fee") == "khong_dau"


def test_aggregate_metrics_groups_and_overall() -> None:
    from scripts.eval_retrieval import aggregate_metrics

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
    from scripts.eval_retrieval import aggregate_metrics, section_dominance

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
    from scripts.eval_retrieval import report_dominance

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
    from scripts.eval_retrieval import collect_metric_rows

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
    from scripts.eval_retrieval import CachedEmbeddingModel

    base = CachedEmbeddingModel.cache_key("openai", "m1", "text")
    assert base == CachedEmbeddingModel.cache_key("openai", "m1", "text")
    assert base != CachedEmbeddingModel.cache_key("openai", "m2", "text")
    assert base != CachedEmbeddingModel.cache_key("openai", "m1", "text khác")


def test_load_dataset_reads_v2_and_rejects_other_formats(tmp_path) -> None:
    import json

    from scripts.eval_retrieval import load_dataset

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
    from scripts.eval_dataset import load_cases
    from scripts.eval_retrieval import select_cases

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
    from scripts.eval_retrieval import run_case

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
    from scripts.eval_retrieval import aggregate_metrics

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

    from scripts.eval_retrieval import compare_reports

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
    from scripts.eval_retrieval import CONFIG_FIELDS, parse_args

    assert parse_args(["--chunk-strategy", "fixed"]).chunk_strategy == "fixed"
    assert parse_args([]).chunk_strategy is None
    assert "chunk_strategy" in CONFIG_FIELDS
    with pytest.raises(SystemExit):
        parse_args(["--chunk-strategy", "khac"])
