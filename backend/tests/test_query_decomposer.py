"""Bộ tách câu hỏi nhiều ý (query decomposition) và hàm trộn kết quả round-robin.

- Cờ ``QUERY_DECOMPOSITION_ENABLED`` tắt: trả ``[query]``, không gọi LLM.
- Dùng "mô hình xử lý truy vấn" và ``generate_query_step`` (mang mức suy luận), tôn trọng
  ``LLMBudget.optional_step``.
- Câu đơn ý không tách; đầu ra nhiều dòng được chuẩn hóa, khử trùng lặp, cắt tối đa
  ``QUERY_DECOMPOSITION_MAX_QUERIES``.
- Fail-open: LLM lỗi, chưa cấu hình, hết budget hay trả đầu ra không dùng được thì ``[query]``.
"""

from __future__ import annotations

import pytest

from app.core.config import settings
from app.generation import llm as generation_llm
from app.generation.query_decomposer import (
    REASON_DECOMPOSED,
    REASON_DISABLED,
    REASON_INVALID_OUTPUT,
    REASON_LLM_ERROR,
    REASON_NOT_CONFIGURED,
    REASON_SINGLE_INTENT,
    REASON_SKIPPED_BUDGET,
    VietnameseQueryDecomposer,
    parse_decomposition,
)
from app.llm import LLMBudget
from app.retrieval.multi_query import merge_decomposed_results

QUESTION = "Điểm học phần 4,5 có được tính là học phần tích lũy không, và tương ứng bao nhiêu trên thang điểm 4?"


@pytest.fixture(autouse=True)
def _restore_settings():
    snapshot = settings.model_dump()
    generation_llm._rejected_query_efforts.clear()
    yield
    for field, value in snapshot.items():
        setattr(settings, field, value)
    generation_llm._rejected_query_efforts.clear()


@pytest.fixture
def decomposition_enabled(monkeypatch):
    monkeypatch.setattr(settings, "query_decomposition_enabled", True)
    monkeypatch.setattr(settings, "query_decomposition_max_queries", 3)
    monkeypatch.setattr(settings, "query_llm_reasoning_effort", "none")


class RecordingLLM:
    """LLM giả: trả ``reply`` cố định, ghi lại kwargs và số lần gọi."""

    timeout = 30.0

    def __init__(self, reply: str) -> None:
        self.reply = reply
        self.calls: list[dict] = []

    def is_configured(self) -> bool:
        return True

    def generate(self, messages, **kwargs) -> str:
        self.calls.append({"messages": messages, **kwargs})
        return self.reply


class UnconfiguredLLM(RecordingLLM):
    def is_configured(self) -> bool:
        return False


class ExplodingLLM(RecordingLLM):
    def generate(self, messages, **kwargs) -> str:
        self.calls.append(kwargs)
        raise RuntimeError("upstream 500")


# ==========================================
# Tắt cờ
# ==========================================
def test_disabled_flag_skips_llm(monkeypatch) -> None:
    monkeypatch.setattr(settings, "query_decomposition_enabled", False)
    llm = RecordingLLM("một dòng\nhai dòng")

    result = VietnameseQueryDecomposer(llm_provider=llm).decompose(QUESTION)

    assert result.decomposed is False
    assert result.reason == REASON_DISABLED
    assert result.sub_queries == [QUESTION]
    assert llm.calls == []


# ==========================================
# Tách thành công
# ==========================================
def test_multi_intent_question_is_decomposed(decomposition_enabled) -> None:
    llm = RecordingLLM(
        "Điều kiện điểm học phần 4,5 được tính là học phần tích lũy\n"
        "Điểm học phần 4,5 tương ứng bao nhiêu trên thang điểm 4"
    )

    result = VietnameseQueryDecomposer(llm_provider=llm).decompose(QUESTION)

    assert result.decomposed is True
    assert result.reason == REASON_DECOMPOSED
    assert result.sub_queries == [
        "Điều kiện điểm học phần 4,5 được tính là học phần tích lũy",
        "Điểm học phần 4,5 tương ứng bao nhiêu trên thang điểm 4",
    ]
    assert result.llm_output.startswith("Điều kiện điểm học phần")
    assert len(llm.calls) == 1


def test_step_uses_query_llm_effort_and_generation_settings(decomposition_enabled) -> None:
    llm = RecordingLLM("ý một\ný hai")

    VietnameseQueryDecomposer(llm_provider=llm).decompose(QUESTION)

    call = llm.calls[0]
    assert call["reasoning_effort"] == "none"
    assert call["temperature"] == 0.0
    assert call["max_tokens"] >= 220
    # Few-shot có cả câu nên tách và câu phải giữ nguyên.
    roles = [message["role"] for message in call["messages"]]
    assert roles[0] == "system"
    assert roles[-1] == "user"
    assert call["messages"][-1]["content"] == QUESTION
    assert "assistant" in roles


def test_default_provider_uses_query_llm_provider(decomposition_enabled, monkeypatch) -> None:
    """Không truyền llm_provider thì dùng get_query_llm_provider(), không dùng model chat."""
    llm = RecordingLLM("ý một\ný hai")
    monkeypatch.setattr("app.generation.query_decomposer.get_query_llm_provider", lambda: llm)

    result = VietnameseQueryDecomposer().decompose(QUESTION)

    assert result.decomposed is True
    assert result.sub_queries == ["ý một", "ý hai"]
    assert len(llm.calls) == 1


@pytest.mark.parametrize("max_queries", [2, 3, 5])
def test_sub_queries_are_truncated_to_max_queries(decomposition_enabled, monkeypatch, max_queries) -> None:
    monkeypatch.setattr(settings, "query_decomposition_max_queries", max_queries)
    llm = RecordingLLM("\n".join(f"truy vấn con {index}" for index in range(1, 6)))

    result = VietnameseQueryDecomposer(llm_provider=llm).decompose(QUESTION)

    assert result.decomposed is True
    assert len(result.sub_queries) == max_queries


def test_labels_bullets_and_duplicates_are_cleaned(decomposition_enabled) -> None:
    llm = RecordingLLM(
        "Truy vấn 1: Điều kiện tính học phần tích lũy\n"
        "- Điểm 4,5 trên thang điểm 4\n"
        "2. điểm 4,5 trên thang điểm 4\n"
        "3) Điều kiện tính học phần tích lũy"
    )

    result = VietnameseQueryDecomposer(llm_provider=llm).decompose(QUESTION)

    assert result.decomposed is True
    assert result.sub_queries == [
        "Điều kiện tính học phần tích lũy",
        "Điểm 4,5 trên thang điểm 4",
    ]


def test_original_question_line_is_not_a_sub_query(decomposition_enabled) -> None:
    llm = RecordingLLM(
        f"{QUESTION}\n"
        "Điều kiện điểm học phần 4,5 được tính là học phần tích lũy\n"
        "Điểm 4,5 tương ứng bao nhiêu trên thang điểm 4"
    )

    result = VietnameseQueryDecomposer(llm_provider=llm).decompose(QUESTION)

    assert result.decomposed is True
    assert result.sub_queries == [
        "Điều kiện điểm học phần 4,5 được tính là học phần tích lũy",
        "Điểm 4,5 tương ứng bao nhiêu trên thang điểm 4",
    ]


# ==========================================
# Không tách câu đơn ý
# ==========================================
def test_single_intent_output_keeps_original_question(decomposition_enabled) -> None:
    question = "Học phí một tín chỉ là bao nhiêu?"
    llm = RecordingLLM(question)

    result = VietnameseQueryDecomposer(llm_provider=llm).decompose(question)

    assert result.decomposed is False
    assert result.reason == REASON_SINGLE_INTENT
    assert result.sub_queries == [question]


def test_one_sub_query_is_still_undecided(decomposition_enabled) -> None:
    llm = RecordingLLM("Điều kiện tính học phần tích lũy")

    result = VietnameseQueryDecomposer(llm_provider=llm).decompose(QUESTION)

    assert result.decomposed is False
    assert result.reason == REASON_SINGLE_INTENT
    assert result.sub_queries == [QUESTION]


def test_empty_output_is_single_intent(decomposition_enabled) -> None:
    llm = RecordingLLM("   \n \n")

    result = VietnameseQueryDecomposer(llm_provider=llm).decompose(QUESTION)

    assert result.decomposed is False
    assert result.reason in (REASON_SINGLE_INTENT, REASON_INVALID_OUTPUT)
    assert result.sub_queries == [QUESTION]


# ==========================================
# Fail-open
# ==========================================
def test_not_configured_llm_keeps_original_question(decomposition_enabled) -> None:
    llm = UnconfiguredLLM("ý một\ný hai")

    result = VietnameseQueryDecomposer(llm_provider=llm).decompose(QUESTION)

    assert result.decomposed is False
    assert result.reason == REASON_NOT_CONFIGURED
    assert result.sub_queries == [QUESTION]
    assert llm.calls == []


def test_llm_error_keeps_original_question(decomposition_enabled) -> None:
    result = VietnameseQueryDecomposer(llm_provider=ExplodingLLM("")).decompose(QUESTION)

    assert result.decomposed is False
    assert result.reason == REASON_LLM_ERROR
    assert result.sub_queries == [QUESTION]


def test_expired_budget_skips_llm(decomposition_enabled) -> None:
    llm = RecordingLLM("ý một\ný hai")
    budget = LLMBudget(0.0)

    result = VietnameseQueryDecomposer(llm_provider=llm).decompose(QUESTION, budget=budget)

    assert result.decomposed is False
    assert result.reason == REASON_SKIPPED_BUDGET
    assert result.sub_queries == [QUESTION]
    assert llm.calls == []


def test_llm_errors_in_turn_are_not_retried(decomposition_enabled) -> None:
    llm = RecordingLLM("ý một\ný hai")
    budget = LLMBudget(60.0)
    budget.degraded = True

    result = VietnameseQueryDecomposer(llm_provider=llm).decompose(QUESTION, budget=budget)

    assert result.reason == REASON_SKIPPED_BUDGET
    assert llm.calls == []


def test_overlong_output_is_rejected(decomposition_enabled) -> None:
    llm = RecordingLLM("x" * 5000)

    result = VietnameseQueryDecomposer(llm_provider=llm).decompose(QUESTION)

    assert result.decomposed is False
    assert result.reason == REASON_INVALID_OUTPUT
    assert result.sub_queries == [QUESTION]


# ==========================================
# parse_decomposition thuần
# ==========================================
def test_parse_decomposition_normalizes_whitespace() -> None:
    result = parse_decomposition("Học phí bao nhiêu và hạn đóng là khi nào?", "  học   phí   bao nhiêu  \n hạn đóng học phí là khi nào ", 3)

    assert result.decomposed is True
    assert result.sub_queries == ["học phí bao nhiêu", "hạn đóng học phí là khi nào"]


# ==========================================
# Trộn kết quả round-robin
# ==========================================
def _chunk(chunk_id: str, score: float, **scores) -> dict:
    return {"chunk_id": chunk_id, "text": f"text-{chunk_id}", "score": score, **scores}


def test_merge_alternates_between_sub_queries() -> None:
    first = [_chunk("a1", 0.9), _chunk("a2", 0.8), _chunk("a3", 0.7)]
    second = [_chunk("b1", 0.95), _chunk("b2", 0.6)]

    merged = merge_decomposed_results([first, second], top_k=4)

    assert [item["chunk_id"] for item in merged] == ["a1", "b1", "a2", "b2"]


def test_merge_deduplicates_and_keeps_best_scores() -> None:
    first = [_chunk("shared", 0.5, vector_score=0.4, bm25_norm_score=0.3, rerank_score=0.2)]
    second = [_chunk("shared", 0.9, vector_score=0.55, bm25_norm_score=0.45, rerank_score=0.7), _chunk("only-b", 0.4)]

    merged = merge_decomposed_results([first, second], top_k=4)

    assert [item["chunk_id"] for item in merged] == ["shared", "only-b"]
    shared = merged[0]
    # Giữ max mọi loại điểm để assess_context nhận tín hiệu mạnh nhất.
    assert shared["vector_score"] == 0.55
    assert shared["bm25_norm_score"] == 0.45
    assert shared["rerank_score"] == 0.7
    assert shared["score"] == 0.9
    assert shared["query_hits"] == 2


def test_merge_uses_parent_id_as_key() -> None:
    first = [{"chunk_id": "child-1", "parent_id": "parent-1", "text": "t1", "score": 0.9, "vector_score": 0.8}]
    second = [{"chunk_id": "child-2", "parent_id": "parent-1", "text": "t2", "score": 0.7, "vector_score": 0.85}]

    merged = merge_decomposed_results([first, second], top_k=4)

    assert len(merged) == 1
    assert merged[0]["vector_score"] == 0.85
    assert merged[0]["query_hits"] == 2


def test_merge_keeps_first_round_robin_copy_and_max_scores() -> None:
    """Bản đại diện là bản xuất hiện đầu tiên; điểm vẫn là max (R-11)."""
    first = [{"chunk_id": "x", "text": "from-A", "score": 0.2, "vector_score": 0.2, "rerank_score": 0.2}]
    second = [{"chunk_id": "x", "text": "from-B", "score": 0.8, "vector_score": 0.8, "rerank_score": 0.9}]

    merged = merge_decomposed_results([first, second], top_k=4)

    assert len(merged) == 1
    assert merged[0]["text"] == "from-A"
    assert merged[0]["score"] == 0.8
    assert merged[0]["vector_score"] == 0.8
    assert merged[0]["rerank_score"] == 0.9


def test_merge_respects_top_k_and_empty_input() -> None:
    first = [_chunk(f"a{index}", 0.9 - index / 100) for index in range(5)]

    assert len(merge_decomposed_results([first], top_k=2)) == 2
    assert merge_decomposed_results([], top_k=4) == []
    assert merge_decomposed_results([[], []], top_k=4) == []
