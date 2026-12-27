"""Ticket 04: chưa cấu hình LLM thì báo lỗi như khi LLM lỗi, không trả đoạn thô.

Ba tầng được kiểm: bộ sinh câu trả lời ném lỗi, hai route chat lưu ``answer_status=error``
và không ghi bộ nhớ đệm, và module sinh câu trả lời không còn mã của nhánh dự phòng.
"""

from __future__ import annotations

import json

import pytest
from sqlalchemy import select

from app.api import routes
from app.core.config import settings
from app.db.models import AnswerCache, Message, MessageSource
from app.generation import llm as llm_module
from app.generation.rag_chain import RagChain
from app.llm import BaseLLMProvider, CONTENT_DELTA, LLMProviderError, LLMStreamError, StreamDelta
from tests.conftest import student_client_for

RAW_CHUNK = "##### Điều 6. Học phí\n> Theo từng tín chỉ\n- Đóng đầu kỳ"


class StrongRetriever:
    def retrieve(
        self, question: str, top_k: int, dataset_ids: list[str] | None = None, audience=None, **kwargs
    ) -> list[dict]:
        return [
            {
                "source_name": "handbook.md",
                "heading": "Điều 6",
                "section_path": "Điều 6",
                "chunk_id": "chunk-fee",
                "document_id": "doc-fee",
                "text": RAW_CHUNK,
                "vector_score": 0.9,
                "bm25_score": 5.0,
                "bm25_norm_score": 0.6,
            }
        ]


class ToggleProvider(BaseLLMProvider):
    """Provider bật/tắt được: ``configured`` quyết định nhánh chưa cấu hình."""

    def __init__(self, state: dict) -> None:
        super().__init__(model_name="toggle")
        self.state = state

    def is_configured(self) -> bool:
        return self.state["configured"]

    def generate(self, messages, temperature=0.0, max_tokens=None, budget=None, **kwargs) -> str:
        return "Học phí thu theo tín chỉ [1]."

    def generate_stream(self, messages, temperature=0.2, max_tokens=None, budget=None, **kwargs):
        yield "Học phí thu theo tín chỉ [1]."


def _contexts() -> list[dict]:
    return [{"source_name": "handbook.md", "heading": "Điều 6", "section_path": "Điều 6", "text": RAW_CHUNK}]


def _stream_events(response) -> list[dict]:
    return [json.loads(line) for line in response.text.splitlines() if line.strip()]


def _messages(factory) -> list[Message]:
    with factory() as session:
        return list(session.scalars(select(Message).order_by(Message.created_at, Message.id)))


def _sources(factory) -> list:
    with factory() as session:
        return list(session.scalars(select(MessageSource)))


# ==========================================
# Bộ sinh câu trả lời: chưa cấu hình thì ném lỗi
# ==========================================
def test_answer_with_llm_raises_when_provider_is_not_configured() -> None:
    provider = ToggleProvider({"configured": False})

    with pytest.raises(LLMProviderError):
        llm_module.answer_with_llm("Học phí?", _contexts(), provider=provider)


def test_stream_answer_raises_a_stream_error_without_emitting_anything() -> None:
    provider = ToggleProvider({"configured": False})

    deltas: list[StreamDelta] = []
    with pytest.raises(LLMStreamError):
        for delta in llm_module.stream_answer_deltas_with_llm("Học phí?", _contexts(), provider=provider):
            deltas.append(delta)

    assert deltas == []


def test_not_configured_error_does_not_expose_provider_details() -> None:
    provider = ToggleProvider({"configured": False})

    with pytest.raises(LLMStreamError) as stream_error:
        list(llm_module.stream_answer_deltas_with_llm("Học phí?", _contexts(), provider=provider))
    with pytest.raises(LLMProviderError) as answer_error:
        llm_module.answer_with_llm("Học phí?", _contexts(), provider=provider)

    for message in (str(stream_error.value), str(answer_error.value)):
        assert "toggle" not in message
        assert RAW_CHUNK not in message


def test_no_context_question_still_returns_the_no_context_answer() -> None:
    # Không có ngữ cảnh là câu không đủ căn cứ, không phải lỗi cấu hình.
    assert llm_module.answer_with_llm("Học phí?", []) == llm_module.NO_CONTEXT_ANSWER
    assert list(llm_module.stream_answer_deltas_with_llm("Học phí?", [])) == [
        StreamDelta(kind=CONTENT_DELTA, text=llm_module.NO_CONTEXT_ANSWER)
    ]


def test_extractive_fallback_code_is_gone() -> None:
    for name in ("FALLBACK_NOT_CONFIGURED", "_FALLBACK_INTROS", "_extractive_answer", "is_extractive_fallback"):
        assert not hasattr(llm_module, name), name
    assert not hasattr(routes, "is_extractive_fallback")


# ==========================================
# Hai route chat
# ==========================================
@pytest.fixture
def chat_app(api_db, monkeypatch):
    state = {"configured": False}
    provider = ToggleProvider(state)
    monkeypatch.setattr(routes, "rag_chain", RagChain(retriever_=StrongRetriever()))
    monkeypatch.setattr("app.generation.llm.get_llm_provider", lambda: provider)
    monkeypatch.setattr(settings, "guardrail_scope_enabled", False)
    monkeypatch.setattr(settings, "reranker_enabled", False)
    monkeypatch.setattr(settings, "query_rewrite_use_llm", False)
    monkeypatch.setattr(settings, "multi_query_use_llm", False)
    monkeypatch.setattr(settings, "query_correction_enabled", False)
    monkeypatch.setattr(settings, "cache_enabled", True)
    client, _ = student_client_for(api_db, student_code="B21DCCN704", cohort="D21", major="CN")
    return client, state


def test_chat_returns_503_with_error_status_and_no_cache(chat_app, api_db) -> None:
    client, _state = chat_app

    response = client.post("/api/chat", json={"message": "Học phí một tín chỉ là bao nhiêu?"})

    assert response.status_code == 503
    request_id = response.headers["X-Request-ID"]
    assert response.json() == {"detail": routes.CHAT_INTERNAL_ERROR_DETAIL.format(request_id=request_id)}
    assert "Chưa cấu hình" not in response.text
    assert "Điều 6" not in response.text

    assistant = _messages(api_db)[-1]
    assert assistant.role == "assistant"
    assert assistant.content == ""
    assert assistant.answer_status == "error"
    assert assistant.message_metadata["error"]["type"] == "answer"
    assert _sources(api_db) == []
    with api_db() as session:
        assert list(session.scalars(select(AnswerCache))) == []

def test_chat_stream_emits_error_event_without_raw_chunks_and_no_cache(chat_app, api_db) -> None:
    client, _state = chat_app

    response = client.post("/api/chat/stream", json={"message": "Học phí một tín chỉ là bao nhiêu?"})

    events = _stream_events(response)
    types = [event["type"] for event in events]
    assert types[-1] == "error"
    assert "done" not in types
    assert not any(event["type"] == "delta" for event in events)
    assert "Điều 6" not in response.text
    assert events[-1]["request_id"] == response.headers["X-Request-ID"]

    assistant = _messages(api_db)[-1]
    assert assistant.content == ""
    assert assistant.answer_status == "error"
    assert assistant.message_metadata["error"]["type"] == "llm_stream"
    assert assistant.message_metadata["sources"] == []
    with api_db() as session:
        assert list(session.scalars(select(AnswerCache))) == []


def test_second_call_answers_normally_after_the_llm_is_configured(chat_app, api_db) -> None:
    from app.generation.answer_control import ADVISORY

    client, state = chat_app

    assert client.post("/api/chat", json={"message": "Học phí một tín chỉ là bao nhiêu?"}).status_code == 503

    state["configured"] = True
    response = client.post("/api/chat", json={"message": "Học phí một tín chỉ là bao nhiêu?"})

    assert response.status_code == 200
    # QT5: câu hỏi chạm chủ đề học phí nên câu trả lời có thêm khuyến cáo đối chiếu.
    assert response.json()["answer"] == "Học phí thu theo tín chỉ [1]." + ADVISORY
    assert _messages(api_db)[-1].answer_status == "answered"


def test_configured_provider_failure_keeps_the_existing_error_behaviour(chat_app, monkeypatch) -> None:
    client, state = chat_app
    state["configured"] = True

    def failing_generate(self, messages, **kwargs) -> str:
        raise RuntimeError("overloaded")

    monkeypatch.setattr(ToggleProvider, "generate", failing_generate)

    response = client.post("/api/chat", json={"message": "Học phí một tín chỉ là bao nhiêu?"})

    assert response.status_code == 503
    assert "overloaded" not in response.text
