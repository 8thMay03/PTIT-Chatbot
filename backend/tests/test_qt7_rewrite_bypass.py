"""Không có đường vòng qua guardrail bằng từ viết tắt.

Bộ viết lại mở rộng từ viết tắt **sau** bước kiểm soát đầu vào, nên câu gốc có thể chưa bộc lộ
đối tượng cá nhân: "đrl của em" chỉ thành "điểm rèn luyện của em" sau khi viết lại. Nếu chỉ kiểm
câu gốc thì mở rộng viết tắt trở thành đường vòng để câu phải từ chối thành câu trả lời được.

Bài học: bất cứ bước nào **sinh ra văn bản mới rồi đưa vào truy xuất** cũng phải kiểm lại.
"""

from __future__ import annotations

import pytest

from app.core.config import settings
from app.generation.rag_chain import RagChain


class BoomRetriever:
    """Nổ nếu bị gọi: câu bị chặn không được truy xuất."""

    def retrieve(self, question: str, top_k: int = 4, dataset_ids=None, **kwargs) -> list[dict]:  # noqa: ANN001, ANN003
        raise AssertionError("Không được truy xuất cho câu đã bị guardrail chặn")


@pytest.fixture(autouse=True)
def no_llm_steps(monkeypatch):
    """Tắt các bước gọi LLM trước truy xuất để test tất định (không cần mạng)."""
    monkeypatch.setattr(settings, "query_correction_enabled", False)
    monkeypatch.setattr(settings, "query_rewrite_use_llm", False)
    monkeypatch.setattr(settings, "multi_query_use_llm", False)


# Viết tắt mở rộng thành đối tượng cá nhân, đi cùng điểm neo sở hữu.
ABBREVIATION_BYPASS = [
    "đrl của em",
    "đrl cua em",
    "ĐRL của tôi",
    "đrl của mình",
]


@pytest.mark.parametrize("question", ABBREVIATION_BYPASS)
def test_abbreviation_expansion_cannot_bypass_the_guardrail(question: str) -> None:
    prepared = RagChain(retriever_=BoomRetriever()).prepare_query(question)

    assert prepared.allowed is False, question
    assert prepared.guardrail["reason"] == "personal_data"
    # Lý do chặn ghi rõ là do câu **đã viết lại**, để đọc log biết chặn ở bước nào.
    assert prepared.guardrail.get("stage") == "rewritten"
    assert prepared.rewritten_query == ""


# Câu hỏi quy định chung: viết tắt mở rộng nhưng **không** có điểm neo sở hữu → phải trả lời.
ABBREVIATION_STILL_ANSWERED = [
    "đrl là gì",
    "đrl được tính thế nào",
    "ktx ở đâu",
    "học phí một tín chỉ là bao nhiêu",
    "điểm rèn luyện được tính thế nào",
]


@pytest.mark.parametrize("question", ABBREVIATION_STILL_ANSWERED)
def test_general_question_survives_the_rewrite_recheck(question: str) -> None:
    prepared = RagChain(retriever_=BoomRetriever()).prepare_query(question)

    assert prepared.allowed is True, question


def test_unchanged_rewrite_is_not_rechecked() -> None:
    """Câu không có gì để viết lại thì không tốn thêm một lượt kiểm soát."""
    prepared = RagChain(retriever_=BoomRetriever()).prepare_query("học phí một tín chỉ là bao nhiêu")

    assert prepared.allowed is True
    assert "stage" not in prepared.guardrail
