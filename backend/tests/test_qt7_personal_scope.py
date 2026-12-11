"""QT7 ở hai endpoint chat: câu đòi dữ liệu cá nhân / nhờ giao dịch bị chặn sớm.

Mỗi ca khẳng định bốn thứ cùng lúc: câu từ chối mới, ``answer_status`` vẫn là
``out_of_scope``, lý do chặn nằm trong ``retrieval_debug.guardrail`` của tin nhắn người
dùng, và retriever cùng LLM không được gọi (danh sách lời gọi rỗng).
"""

from __future__ import annotations

import json

import pytest
from sqlalchemy import select

from app.api import routes
from app.core.config import settings
from app.db.models import AnswerCache, Message
from app.generation.rag_chain import RagChain
from app.guardrails import OUT_OF_SCOPE_ANSWER, PERSONAL_DATA_REFUSAL, ScopeDecision, check_scope
from app.guardrails.normalization import strip_accents
from app.llm import BaseLLMProvider
from tests.conftest import student_client_for

BLOCKED = [
    ("điểm của em kỳ này bao nhiêu", "personal_data"),
    ("diem cua em ky nay", "personal_data"),
    ("lịch thi của mình tuần sau", "personal_data"),
    ("em còn nợ bao nhiêu học phí", "personal_data"),
    ("đăng ký học phần giúp em", "transaction"),
    ("nộp đơn hộ em", "transaction"),
    ("thanh toán học phí cho em", "transaction"),
]

PASSING = [
    "điểm rèn luyện được tính thế nào",
    "học phí một tín chỉ là bao nhiêu",
    "diem ren luyen tinh the nao",
    "lịch thi học kỳ này của trường",
]


class BoomRetriever:
    """Retriever nổ nếu bị gọi: ca bị chặn không được truy xuất."""

    def __init__(self) -> None:
        self.calls: list[str] = []

    def retrieve(self, question: str, top_k: int, dataset_ids: list[str] | None = None) -> list[dict]:
        self.calls.append(question)
        raise AssertionError("Không được truy xuất cho câu đã bị guardrail chặn")


class BoomLLM(BaseLLMProvider):
    """Provider nổ nếu bị gọi: ca bị chặn không được gọi LLM."""

    def __init__(self) -> None:
        super().__init__(model_name="boom")
        self.calls: list[list] = []

    def is_configured(self) -> bool:
        return True

    def generate(self, messages, **kwargs) -> str:
        self.calls.append(messages)
        raise AssertionError("Không được gọi LLM cho câu đã bị guardrail chặn")

    def generate_stream(self, messages, **kwargs):
        self.calls.append(messages)
        raise AssertionError("Không được gọi LLM cho câu đã bị guardrail chặn")
        yield "unreachable"


@pytest.fixture
def recorded_chain(monkeypatch):
    """Chuỗi thật với retriever/LLM ghi lời gọi, thay singleton của route."""
    retriever = BoomRetriever()
    llm = BoomLLM()
    chain = RagChain(retriever_=retriever, llm_provider=llm)

    def boom_provider():
        raise AssertionError("Không được lấy provider LLM cho câu đã bị guardrail chặn")

    monkeypatch.setattr(routes, "rag_chain", chain)
    monkeypatch.setattr("app.generation.llm.get_llm_provider", boom_provider)
    # Bước sửa câu và viết lại bằng LLM cũng không được chạy trước khi guardrail trả lời.
    monkeypatch.setattr(settings, "query_rewrite_use_llm", False)
    monkeypatch.setattr(settings, "multi_query_use_llm", False)
    monkeypatch.setattr(settings, "query_correction_enabled", False)
    return chain, retriever, llm


def _messages(factory) -> list[Message]:
    with factory() as session:
        return list(session.scalars(select(Message).order_by(Message.created_at, Message.id)))


def _stream_events(response) -> list[dict]:
    return [json.loads(line) for line in response.text.splitlines() if line.strip()]


def _student(api_db, code: str = "B21DCCN701"):
    client, _ = student_client_for(api_db, student_code=code, cohort="D21", major="CN")
    return client


@pytest.mark.parametrize(("question", "reason"), BLOCKED)
def test_prepare_query_blocks_personal_and_transaction_questions(question: str, reason: str) -> None:
    prepared = RagChain(retriever_=BoomRetriever()).prepare_query(question)

    assert prepared.allowed is False
    assert prepared.answer_status == "out_of_scope"
    assert prepared.guardrail == {"allowed": False, "reason": reason}


@pytest.mark.parametrize("question", PASSING)
def test_control_questions_still_reach_retrieval(question: str) -> None:
    prepared = RagChain(retriever_=BoomRetriever()).prepare_query(question)

    assert prepared.allowed is True
    assert prepared.answer_status is None
    assert prepared.guardrail == {"allowed": True, "reason": "passed"}


@pytest.mark.parametrize(("question", "reason"), BLOCKED)
def test_answer_returns_the_new_refusal_and_skips_retriever_and_llm(
    question: str, reason: str
) -> None:
    retriever = BoomRetriever()
    llm = BoomLLM()
    result = RagChain(retriever_=retriever, llm_provider=llm).answer(question)

    assert result["answer"] == PERSONAL_DATA_REFUSAL
    assert result["answer"] != OUT_OF_SCOPE_ANSWER
    assert result["answer_status"] == "out_of_scope"
    assert result["sources"] == []
    assert result["contexts"] == []
    assert result["retrieval_debug"]["guardrail"] == {"allowed": False, "reason": reason}
    assert retriever.calls == []
    assert llm.calls == []


def test_previous_blocked_reasons_keep_the_old_refusal() -> None:
    result = RagChain(retriever_=BoomRetriever()).answer("Viết mã Python cho tôi")

    assert result["answer"] == OUT_OF_SCOPE_ANSWER
    assert result["answer_status"] == "out_of_scope"


@pytest.mark.parametrize("question", BLOCKED)
def test_chat_route_returns_the_new_refusal_without_retrieval_or_cache(
    api_db, recorded_chain, question
) -> None:
    chain, retriever, llm = recorded_chain
    client = _student(api_db)

    response = client.post("/api/chat", json={"message": question[0]})

    assert response.status_code == 200
    assert response.json()["answer"] == PERSONAL_DATA_REFUSAL
    assert response.json()["sources"] == []
    assert retriever.calls == []
    assert llm.calls == []

    user_message, assistant_message = _messages(api_db)[-2:]
    assert user_message.role == "user"
    assert user_message.message_metadata["retrieval_debug"]["guardrail"] == {
        "allowed": False,
        "reason": question[1],
    }
    assert assistant_message.role == "assistant"
    assert assistant_message.answer_status == "out_of_scope"
    assert assistant_message.content == PERSONAL_DATA_REFUSAL
    assert assistant_message.message_metadata["sources"] == []
    with api_db() as session:
        assert list(session.scalars(select(AnswerCache))) == []


@pytest.mark.parametrize("question", BLOCKED)
def test_chat_stream_emits_the_new_refusal_and_persists_the_reason(
    api_db, recorded_chain, question
) -> None:
    chain, retriever, llm = recorded_chain
    client = _student(api_db)

    response = client.post("/api/chat/stream", json={"message": question[0]})

    events = _stream_events(response)
    steps = [event["step"] for event in events if event["type"] == "step"]
    assert "retrieve" not in steps
    assert not any(event["type"] == "replace" for event in events)
    done = events[-1]
    assert done["type"] == "done"
    assert done["answer"] == PERSONAL_DATA_REFUSAL
    assert done["answer_status"] == "out_of_scope"
    assert done["sources"] == []
    # Câu bị chặn trả ngay, không stream từng đoạn thô nào khác.
    assert [event["content"] for event in events if event["type"] == "delta"] == [PERSONAL_DATA_REFUSAL]
    assert retriever.calls == []
    assert llm.calls == []

    user_message, assistant_message = _messages(api_db)[-2:]
    assert user_message.message_metadata["retrieval_debug"]["guardrail"] == {
        "allowed": False,
        "reason": question[1],
    }
    assert assistant_message.answer_status == "out_of_scope"
    assert assistant_message.content == PERSONAL_DATA_REFUSAL
    with api_db() as session:
        assert list(session.scalars(select(AnswerCache))) == []


@pytest.mark.parametrize("question", PASSING)
def test_control_questions_are_not_blocked_at_route_level(question: str) -> None:
    # Hợp đồng ở tầng guardrail: câu chung không bị chặn, nên route còn đường trả lời.
    assert check_scope(question) == ScopeDecision(True, "passed")
    assert check_scope(strip_accents(question)) == ScopeDecision(True, "passed")
    assert RagChain(retriever_=BoomRetriever()).prepare_query(question).allowed is True
