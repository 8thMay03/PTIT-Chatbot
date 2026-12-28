"""Bộ câu và cách chấm câu hỏi chương trình đào tạo."""

import pytest

from evaluation.curriculum import (
    DEFAULT_DATASET,
    answer_items,
    score_case,
    score_items,
    summarize,
)
from evaluation.dataset import EvalCase, load_cases

EXPECTED = [["Giải tích 1"], ["Tiếng Anh (Course 1)"], ["Lịch sử Đảng cộng sản VN", "Lịch sử Đảng cộng sản Việt Nam"]]


def _case(**metadata) -> EvalCase:
    return EvalCase(id="c", query="?", metadata={"expect": "graph", "template": "t", **metadata})


def _outcome(answer: str, template: str | None = "t", matched: bool = True) -> dict:
    graph = {"matched": matched, "route": {"template": template}} if template else {}
    return {"answer": answer, "answered": True, "graph": graph}


def test_dataset_covers_every_template_and_question_style() -> None:
    cases = load_cases(DEFAULT_DATASET).cases

    assert 35 <= len(cases) <= 45
    assert {case.split for case in cases} == {"dev", "test"}
    from app.graph.curriculum_router import TEMPLATES

    for split in ("dev", "test"):
        used = {case.metadata["template"] for case in cases if case.split == split}
        assert set(TEMPLATES) | {"khong"} <= used, split
    assert any(case.query.isascii() for case in cases)  # không dấu
    assert sum(not case.answerable for case in cases) >= 5
    assert any("tiên quyết" in case.query for case in cases)
    # Khóa trong câu khác khóa trong hồ sơ.
    assert any(case.metadata.get("profile_cohort") == "D25" and "D23" in case.query for case in cases)
    for case in cases:
        if case.answerable:
            assert case.metadata.get("expected_items") or case.metadata.get("expected_values"), case.id


def test_items_ignore_headings_notes_and_citations() -> None:
    answer = (
        "Học phần:\n\n**Học kỳ 1** [1]\n- Giải tích 1 (3 tín chỉ)\n- Các học phần để chọn:\n  - Lập trình web (3 tín chỉ) [2][3]\n"
        "- Học kỳ 2: 19 tín chỉ\n\n**Lưu ý**\n- Ngành còn có: chương trình khác."
    )
    assert answer_items(answer) == ["Giải tích 1 (3 tín chỉ)", "Lập trình web (3 tín chỉ)"]


def test_missing_and_extra_items() -> None:
    answer = "- **Giải tích 1**: học kỳ 1\n- Tiếng Anh Course 1 (4 tín chỉ)\n- Vật lý ứng dụng (3 tín chỉ)"
    assert score_items(answer, EXPECTED) == {"missing": ["Lịch sử Đảng cộng sản VN"], "extra": ["Vật lý ứng dụng"]}


def test_alternative_spelling_numbered_list_and_free_text() -> None:
    answer = "1. Môn Giải tích 1\n2) Tiếng Anh (Course 1) - 4 tín chỉ\n* Học phần Lịch sử Đảng cộng sản Việt Nam ở kỳ 5"
    assert score_items(answer, EXPECTED) == {"missing": [], "extra": []}


def test_longest_name_wins_and_optional_is_neither_missing_nor_extra() -> None:
    expected = [["Công nghệ thông tin"], ["Công nghệ thông tin Việt – Nhật"]]
    only_vj = score_items("- Ngành Công nghệ thông tin Việt – Nhật: học kỳ 4", expected)
    assert only_vj == {"missing": ["Công nghệ thông tin"], "extra": []}
    assert score_items("- Fintech", [], [["Fintech"]]) == {"missing": [], "extra": []}


@pytest.mark.parametrize(
    ("template", "matched", "routing"),
    [("t", True, "correct"), ("khác", True, "wrong_template"), ("t", False, "missed"), (None, False, "off")],
)
def test_routing_is_scored_separately(template, matched, routing) -> None:
    score = score_case(_case(expected_values=[["3 tín chỉ"]]), _outcome("Có 3 tín chỉ.", template, matched))
    assert score["correct"] and score["routing"] == routing


def test_unanswerable_question_must_not_be_answered_by_the_graph() -> None:
    case = EvalCase(id="c", query="?", answerable=False, metadata={"expect": "normal_flow"})
    assert score_case(case, _outcome("", matched=False))["correct"]
    wrong = score_case(case, _outcome("Có 3 môn."))
    assert not wrong["correct"] and wrong["routing"] == "false_match"


def test_refusal_counts_as_missing_everything() -> None:
    case = _case(expected_items=EXPECTED)
    score = score_case(case, {"answer": "Không tìm thấy.", "answered": False, "graph": {}})
    assert not score["correct"] and len(score["missing"]) == 3


def test_summary_counts_items() -> None:
    case = _case(expected_items=EXPECTED)
    outcome = _outcome("- Giải tích 1\n- Khác")
    record = {
        "answerable": True,
        "split": "dev",
        "template": "t",
        "has_items": 3,
        "latency_ms": 10,
        "graph_step_ms": 5,
        "score": score_case(case, outcome),
    }
    block = summarize([record])["by_split"]["dev"]
    assert (block["correct"], block["missing_items"], block["extra_items"], block["expected_items"]) == (0, 2, 1, 3)
