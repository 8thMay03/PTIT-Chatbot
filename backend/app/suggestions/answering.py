"""Một lượt hỏi không stream và phán trạng thái: dùng chung cho ``POST /chat`` và bộ chạy thử.

"Trả lời được" chỉ có một định nghĩa: câu trả lời qua ``classify_answer`` (QT1, phải trỏ tới
đoạn đã đưa cho LLM), câu không đủ căn cứ nêu phòng ban (QT2), câu ngoài phạm vi (QT7) và khuyến
cáo đối chiếu (QT5) đều đi qua cùng một chỗ, nên chạy thử và hỏi thật không lệch nhau.
"""

from __future__ import annotations

import logging
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

from sqlalchemy.orm import Session

from app.core.config import settings
from app.db.repositories import get_document_citation_info, get_group_contact
from app.generation.answer_control import (
    build_advisory,
    classify_answer,
    no_context_answer,
    select_group_document_id,
)
from app.generation.rag_chain import ANSWERED, INJECTION, NO_CONTEXT, OUT_OF_SCOPE, UserContext
from app.generation.refusal import NO_CONTEXT_ANSWER
from app.llm import LLMBudget

logger = logging.getLogger(__name__)

# Trạng thái của một lượt chạy thử (cột ``suggestion_answers.status``).
CHECK_ANSWERED = "answered"
CHECK_NO_CONTEXT = "no_context"
CHECK_REJECTED = "rejected"
CHECK_ERROR = "error"


@dataclass(frozen=True)
class AnswerOutcome:
    """Kết quả một lượt hỏi đã qua mọi bước phán trạng thái."""

    answer_status: str
    answer: str
    sources: list[dict]
    contexts: list[dict]
    retrieval_debug: dict[str, Any] = field(default_factory=dict)
    rewritten_question: str | None = None
    related_pool: list[dict] = field(default_factory=list)

    @property
    def check_status(self) -> str:
        """Trạng thái chạy thử: câu ngoài phạm vi và câu chèn lệnh gộp thành ``rejected``."""
        if self.answer_status == ANSWERED:
            return CHECK_ANSWERED
        if self.answer_status in {OUT_OF_SCOPE, INJECTION}:
            return CHECK_REJECTED
        if self.answer_status == NO_CONTEXT:
            return CHECK_NO_CONTEXT
        return CHECK_ERROR


def sources_with_document_info(session_factory: Callable[[], Session], sources: list[dict]) -> list[dict]:
    """Gắn tên văn bản, ngày ban hành vào nguồn trích dẫn (Bảng 3)."""
    if not sources:
        return sources
    try:
        with session_factory() as session:
            info = get_document_citation_info(session, [source.get("document_id") for source in sources])
    except Exception as exc:
        # Thiếu tên văn bản không được làm hỏng câu trả lời; nguồn vẫn có tên tệp và Điều/Khoản.
        logger.warning("Không đọc được thông tin văn bản cho nguồn trích dẫn: %s", type(exc).__name__)
        return sources
    return [{**source, **info.get(source.get("document_id") or "", {})} for source in sources]


def no_context_answer_for(session_factory: Callable[[], Session], retrieval_debug: dict | None) -> str:
    """Câu không đủ căn cứ kèm phòng ban của nhóm liên quan thật (QT2, hai ngưỡng).

    Đoán nhóm theo **đoạn đứng đầu danh sách đã xếp hạng lại** (``selected_chunks``), không phải
    danh sách ứng viên thô: đoạn bị xếp hạng lại hay ưu tiên đẩy xuống không được quyết định
    phòng ban. Đoạn đứng đầu dưới ngưỡng chọn nhóm, thiếu điểm vector hoặc không có đoạn nào thì
    dùng nhóm mặc định — không đoán bừa phòng ban từ một đoạn gần như không liên quan.
    """
    selected = (retrieval_debug or {}).get("selected_chunks") or []
    document_id = select_group_document_id(selected, settings.retrieval_min_group_vector_score)
    try:
        with session_factory() as session:
            department, contact = get_group_contact(session, document_id)
    except Exception as exc:
        logger.warning("Không đọc được phòng ban phụ trách cho câu không đủ căn cứ: %s", type(exc).__name__)
        return NO_CONTEXT_ANSWER
    return no_context_answer(department, contact)


def answer_once(
    question: str,
    *,
    chain: Any,
    session_factory: Callable[[], Session],
    history: list[dict[str, str]] | None = None,
    user_context: UserContext | None = None,
    top_k: int | None = None,
    budget: LLMBudget | None = None,
    reasoning_effort: str | None = None,
    no_context_for: Callable[[Callable[[], Session], dict | None], str] | None = None,
    sources_info: Callable[[Callable[[], Session], list[dict]], list[dict]] | None = None,
) -> AnswerOutcome:
    """Hỏi một câu (không stream) rồi phán trạng thái; lỗi của rag chain/LLM được ném lên.

    ``chain`` là đối tượng có ``answer(...)`` như ``RagChain``; ``no_context_for`` và
    ``sources_info`` cho phép route truyền hàm của chính nó (test thay được qua module route).
    """
    no_context_for = no_context_for or no_context_answer_for
    sources_info = sources_info or sources_with_document_info
    options = {"user_context": user_context} if user_context is not None else {}
    result = chain.answer(
        question,
        top_k=top_k if top_k is not None else settings.retrieval_default_top_k,
        history=history or [],
        budget=budget,
        reasoning_effort=reasoning_effort,
        **options,
    )
    answer = result["answer"]
    sources = result["sources"]
    answer_status = result.get("answer_status")
    if answer_status == ANSWERED and result["contexts"]:
        answer_status, replace = classify_answer(answer, result["contexts"])
        if replace:
            answer, sources = no_context_for(session_factory, result["retrieval_debug"]), []
    elif answer_status == NO_CONTEXT and answer == NO_CONTEXT_ANSWER:
        answer = no_context_for(session_factory, result["retrieval_debug"])
    # QT5: khuyến cáo nối bằng code, cùng chuỗi với đường stream (lưu vào tin nhắn luôn).
    advisory = build_advisory(question, result["contexts"], answer_status)
    if advisory:
        answer += advisory
    return AnswerOutcome(
        answer_status=answer_status,
        answer=answer,
        sources=sources_info(session_factory, sources),
        contexts=result["contexts"],
        retrieval_debug=result.get("retrieval_debug") or {},
        rewritten_question=result.get("rewritten_query"),
        related_pool=result.get("related_pool") or [],
    )
