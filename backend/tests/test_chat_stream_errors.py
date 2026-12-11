import json
from contextlib import contextmanager
from types import SimpleNamespace

import pytest

from app.api import routes
from app.api.schemas import ChatRequest
from app.generation.refusal import NO_CONTEXT_ANSWER
from app.llm import CONTENT_DELTA, LLMStreamError, REASONING_DELTA, StreamDelta

EXTRACTIVE_FALLBACK = (
    "Mô hình ngôn ngữ đang tạm thời gặp sự cố nên mình trả về các đoạn liên quan nhất:\n"
    "- Nội dung học phí. [1]"
)

RETRIEVAL = {
    "contexts": [
        {
            "source_name": "handbook.md",
            "heading": "Học phí",
            "section_path": "Học phí",
            "text": "Nội dung học phí.",
        }
    ],
    "retrieval_debug": {
        "rewritten_query": "học phí",
        "retrieved_chunks": [],
        "strong_context": True,
    },
    "strong_context": True,
    "guardrail_allowed": True,
}


@contextmanager
def _fake_session_factory():
    """Session factory giả: route mở `with session_factory() as session` cho từng pha."""
    yield SimpleNamespace(commit=lambda: None)


def _prepare(monkeypatch, stored_messages) -> None:
    monkeypatch.setattr(routes.settings, "conversation_memory_enabled", False)
    monkeypatch.setattr(
        routes,
        "ensure_conversation",
        lambda session, conversation_id, user_id, title: SimpleNamespace(id="conversation-err-1"),
    )

    def fake_iter_retrieve(message, top_k, history=None, budget=None):
        yield {"result": dict(RETRIEVAL)}

    monkeypatch.setattr(routes.rag_chain, "iter_retrieve_context", fake_iter_retrieve)

    def fake_add_message(session, conversation_id, role, content, metadata=None, **columns):
        stored_messages.append({"role": role, "content": content, "metadata": metadata})
        return SimpleNamespace(id=f"{role}-message")

    monkeypatch.setattr(routes, "add_message", fake_add_message)
    monkeypatch.setattr(routes, "add_message_sources", lambda *args: None)
    monkeypatch.setattr(routes, "update_message_metadata", lambda *args: None)


async def _read_events(response) -> list[dict]:
    events = []
    async for line in response.body_iterator:
        if line.strip():
            events.append(json.loads(line))
    return events


async def test_stream_providers_error_before_first_token_emits_error_and_saves_error(monkeypatch) -> None:
    stored_messages: list[dict] = []
    _prepare(monkeypatch, stored_messages)
    stored_columns: list[dict] = []

    def capture_add_message(session, conversation_id, role, content, metadata=None, **columns):
        stored_messages.append({"role": role, "content": content, "metadata": metadata, **columns})
        stored_columns.append({"role": role, **columns})
        return SimpleNamespace(id=f"{role}-message")

    monkeypatch.setattr(routes, "add_message", capture_add_message)

    def fake_stream(question, contexts, history=None, provider=None, budget=None, reasoning_effort=None, user_context=None):
        if False:
            yield StreamDelta(kind=CONTENT_DELTA, text="")
        raise LLMStreamError("LLM streaming failed: HTTPStatusError (HTTP 503)", status_code=503)

    monkeypatch.setattr(routes, "stream_answer_deltas_with_llm", fake_stream)
    cache_calls: list[tuple] = []
    monkeypatch.setattr(routes, "_store_cached_answer", lambda *args, **kwargs: cache_calls.append(args))

    response = routes.chat_stream(ChatRequest(message="Học phí?"), session_factory=_fake_session_factory)
    events = await _read_events(response)

    assert [event["type"] for event in events] == ["start", "step", "error"]
    assert not any(event["type"] == "done" for event in events)
    assert cache_calls == []
    assistant = stored_messages[-1]
    assert assistant["role"] == "assistant"
    assert assistant["content"] == ""
    assert assistant["answer_status"] == "error"
    assert assistant["metadata"]["sources"] == []
    assert assistant["metadata"]["error"]["type"] == "llm_stream"


async def test_stream_forwards_reasoning_effort_to_generation(monkeypatch) -> None:
    stored_messages: list[dict] = []
    _prepare(monkeypatch, stored_messages)
    received: list[str | None] = []

    def fake_stream(question, contexts, history=None, provider=None, budget=None, reasoning_effort=None, user_context=None):
        received.append(reasoning_effort)
        yield StreamDelta(kind=CONTENT_DELTA, text="Học phí [1]")

    monkeypatch.setattr(routes, "stream_answer_deltas_with_llm", fake_stream)

    for effort in ("high", None):
        response = routes.chat_stream(
            ChatRequest(message="Học phí?", reasoning_effort=effort), session_factory=_fake_session_factory
        )
        await _read_events(response)

    assert received == ["high", None]


def test_chat_request_rejects_unknown_reasoning_effort() -> None:
    with pytest.raises(ValueError):
        ChatRequest(message="Học phí?", reasoning_effort="max")


async def test_stream_providers_error_after_tokens_emits_error_event_without_fallback(monkeypatch) -> None:
    stored_messages: list[dict] = []
    _prepare(monkeypatch, stored_messages)

    def fake_stream(question, contexts, history=None, provider=None, budget=None, reasoning_effort=None, user_context=None):
        yield StreamDelta(kind=CONTENT_DELTA, text="Học ")
        yield StreamDelta(kind=CONTENT_DELTA, text="phí ")
        raise LLMStreamError("LLM streaming failed: boom")

    monkeypatch.setattr(routes, "stream_answer_deltas_with_llm", fake_stream)

    response = routes.chat_stream(ChatRequest(message="Học phí?"), session_factory=_fake_session_factory)
    events = await _read_events(response)

    types = [event["type"] for event in events]
    assert types == ["start", "step", "delta", "delta", "error"]
    assert not any(EXTRACTIVE_FALLBACK in event.get("content", "") for event in events)

    error_event = events[-1]
    # BE-12: thông điệp chung kèm mã tham chiếu, không chứa text exception.
    assert error_event["message"] == routes.CHAT_LLM_STREAM_ERROR_DETAIL.format(
        request_id=error_event["request_id"]
    )
    assert "boom" not in json.dumps(events, ensure_ascii=False)

    assistant = stored_messages[-1]
    assert assistant["role"] == "assistant"
    # Không nối thêm câu trả lời dự phòng và không lưu phần text dở dang.
    assert assistant["content"] == ""
    assert assistant["metadata"]["error"] == {
        "type": "llm_stream",
        "request_id": error_event["request_id"],
        "error_class": "LLMStreamError",
    }
    assert "sources" in assistant["metadata"]


async def test_stream_emits_step_events_and_persists_timeline(monkeypatch) -> None:
    stored_messages: list[dict] = []
    _prepare(monkeypatch, stored_messages)

    def fake_iter_retrieve(message, top_k, history=None, budget=None):
        yield {"step": "query_rewrite", "detail": {"rewritten_query": "học phí"}, "elapsed_ms": 3}
        yield {"step": "retrieve", "detail": {"candidate_count": 5}, "elapsed_ms": 12}
        yield {"result": dict(RETRIEVAL)}

    monkeypatch.setattr(routes.rag_chain, "iter_retrieve_context", fake_iter_retrieve)
    monkeypatch.setattr(
        routes,
        "stream_answer_deltas_with_llm",
        lambda question, contexts, history=None, provider=None, budget=None, reasoning_effort=None, user_context=None: iter(
            [StreamDelta(kind=CONTENT_DELTA, text="Trả lời [1]")]
        ),
    )

    response = routes.chat_stream(ChatRequest(message="Học phí?"), session_factory=_fake_session_factory)
    events = await _read_events(response)

    step_events = [event for event in events if event["type"] == "step"]
    assert [(event["step"], event["status"]) for event in step_events] == [
        ("query_rewrite", "done"),
        ("retrieve", "done"),
        ("generate", "start"),
    ]
    assert all(isinstance(event["elapsed_ms"], int) for event in step_events)

    done_event = next(event for event in events if event["type"] == "done")
    persisted_steps = done_event["steps"]
    assert [entry["step"] for entry in persisted_steps] == ["query_rewrite", "retrieve", "generate"]
    # Bước generate được ghi lại với status done và elapsed_ms thực tế.
    assert persisted_steps[-1]["status"] == "done"
    assert persisted_steps[-1]["elapsed_ms"] >= 0

    assistant = stored_messages[-1]
    assert assistant["metadata"]["steps"] == persisted_steps


async def test_stream_emits_reasoning_events_and_persists_reasoning(monkeypatch) -> None:
    stored_messages: list[dict] = []
    _prepare(monkeypatch, stored_messages)
    monkeypatch.setattr(routes.settings, "llm_reasoning_stream_enabled", True)

    def fake_stream(question, contexts, history=None, provider=None, budget=None, reasoning_effort=None, user_context=None):
        yield StreamDelta(kind=REASONING_DELTA, text="Người dùng hỏi học phí, ")
        yield StreamDelta(kind=REASONING_DELTA, text="tìm trong kho điều học phí.")
        yield StreamDelta(kind=CONTENT_DELTA, text="Trả lời [1]")

    monkeypatch.setattr(routes, "stream_answer_deltas_with_llm", fake_stream)

    response = routes.chat_stream(ChatRequest(message="Học phí?"), session_factory=_fake_session_factory)
    events = await _read_events(response)

    reasoning_events = [event for event in events if event["type"] == "reasoning"]
    assert "".join(event["content"] for event in reasoning_events) == (
        "Người dùng hỏi học phí, tìm trong kho điều học phí."
    )
    # Reasoning phát trước phần câu trả lời.
    assert events.index(reasoning_events[-1]) < next(
        i for i, event in enumerate(events) if event["type"] == "delta"
    )

    done_event = next(event for event in events if event["type"] == "done")
    assert done_event["reasoning"] == "Người dùng hỏi học phí, tìm trong kho điều học phí."

    assistant = stored_messages[-1]
    assert assistant["metadata"]["reasoning"] == "Người dùng hỏi học phí, tìm trong kho điều học phí."


async def test_stream_hides_reasoning_when_disabled(monkeypatch) -> None:
    stored_messages: list[dict] = []
    _prepare(monkeypatch, stored_messages)
    monkeypatch.setattr(routes.settings, "llm_reasoning_stream_enabled", False)

    def fake_stream(question, contexts, history=None, provider=None, budget=None, reasoning_effort=None, user_context=None):
        yield StreamDelta(kind=REASONING_DELTA, text="Suy luận bí mật")
        yield StreamDelta(kind=CONTENT_DELTA, text="Trả lời [1]")

    monkeypatch.setattr(routes, "stream_answer_deltas_with_llm", fake_stream)

    response = routes.chat_stream(ChatRequest(message="Học phí?"), session_factory=_fake_session_factory)
    events = await _read_events(response)

    assert not any(event["type"] == "reasoning" for event in events)
    done_event = next(event for event in events if event["type"] == "done")
    assert done_event["reasoning"] is None
    assistant = stored_messages[-1]
    assert "reasoning" not in assistant["metadata"]


async def _stream_answer(monkeypatch, llm_answer: str) -> tuple[dict, dict]:
    stored_messages: list[dict] = []
    _prepare(monkeypatch, stored_messages)

    def fake_stream(question, contexts, history=None, provider=None, budget=None, reasoning_effort=None, user_context=None):
        yield StreamDelta(kind=CONTENT_DELTA, text=llm_answer)

    monkeypatch.setattr(routes, "stream_answer_deltas_with_llm", fake_stream)
    response = routes.chat_stream(ChatRequest(message="Học phí?"), session_factory=_fake_session_factory)
    events = await _read_events(response)
    assert events[-1]["type"] == "done"
    return events[-1], stored_messages[-1]


async def test_stream_replaces_answer_without_valid_citation(monkeypatch) -> None:
    # QT1: không còn mã trích dẫn hợp lệ → thay câu đã hiển thị bằng câu không đủ căn cứ.
    done_event, assistant = await _stream_answer(monkeypatch, "Tài liệu chưa đề cập mức phạt [9].")

    assert done_event["answer"] == NO_CONTEXT_ANSWER
    assert done_event["answer_status"] == "no_context"
    assert done_event["sources"] == []
    assert assistant["content"] == NO_CONTEXT_ANSWER
    assert assistant["metadata"]["sources"] == []


async def test_stream_emits_replace_event_before_done(monkeypatch) -> None:
    stored_messages: list[dict] = []
    _prepare(monkeypatch, stored_messages)

    def fake_stream(question, contexts, history=None, provider=None, budget=None, reasoning_effort=None, user_context=None):
        yield StreamDelta(kind=CONTENT_DELTA, text="Câu trả lời không dẫn nguồn.")

    monkeypatch.setattr(routes, "stream_answer_deltas_with_llm", fake_stream)
    response = routes.chat_stream(ChatRequest(message="Học phí?"), session_factory=_fake_session_factory)
    events = await _read_events(response)

    assert [event["type"] for event in events][-2:] == ["replace", "done"]
    assert events[-2]["content"] == NO_CONTEXT_ANSWER


async def test_stream_cited_answer_is_answered(monkeypatch) -> None:
    done_event, _ = await _stream_answer(monkeypatch, "Học phí thu theo tín chỉ [1].")

    assert done_event["answer_status"] == "answered"
    assert [source["citation_id"] for source in done_event["sources"]] == [1]


async def test_stream_refusal_has_no_citation_and_no_sources(monkeypatch) -> None:
    done_event, assistant = await _stream_answer(
        monkeypatch, "**Xin lỗi, chưa tìm thấy thông tin này trong tài liệu** [1]."
    )

    assert done_event["answer"] == "**Xin lỗi, chưa tìm thấy thông tin này trong tài liệu**."
    assert done_event["sources"] == []
    assert assistant["content"] == done_event["answer"]
    assert assistant["metadata"]["sources"] == []
