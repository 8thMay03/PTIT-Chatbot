from contextlib import contextmanager
from types import SimpleNamespace

import pytest

from app.api.schemas import ChatRequest
from app.api import routes
from app.db.repositories import limit_history
from app.generation.answer_control import ADVISORY
from app.llm import CONTENT_DELTA, StreamDelta


@contextmanager
def _fake_session_factory():
    """Session factory giả: route mở `with session_factory() as session` cho từng pha."""
    yield SimpleNamespace(commit=lambda: None)


def test_limit_history_keeps_newest_messages_within_both_limits() -> None:
    messages = [
        {"role": "user", "content": "old question"},
        {"role": "assistant", "content": "old answer"},
        {"role": "user", "content": "new question"},
        {"role": "assistant", "content": "new answer"},
    ]

    history = limit_history(messages, max_messages=3, max_chars=22)

    assert history == [
        {"role": "user", "content": "new question"},
        {"role": "assistant", "content": "new answer"},
    ]


def test_limit_history_can_be_disabled_with_zero_budget() -> None:
    assert limit_history([{"role": "user", "content": "question"}], 0, 100) == []


def test_chat_persists_retrieval_debug_on_user_message(monkeypatch) -> None:
    retrieval_debug = {
        "rewritten_query": "điều kiện tốt nghiệp",
        "retrieved_chunks": [{"rank": 1, "chunk_id": "chunk-1", "score": 0.8}],
        "strong_context": True,
    }
    stored_messages = []

    monkeypatch.setattr(routes.settings, "conversation_memory_enabled", False)
    monkeypatch.setattr(
        routes,
        "ensure_conversation",
        lambda session, conversation_id, user_id, title: SimpleNamespace(id="conversation-1"),
    )
    monkeypatch.setattr(
        routes.rag_chain,
        "answer",
        lambda message, top_k, history, budget=None, reasoning_effort=None, user_context=None: {
            "answer": "Câu trả lời [1]",
            "sources": [],
            "contexts": [],
            "retrieval_debug": retrieval_debug,
        },
    )

    def fake_add_message(session, conversation_id, role, content, metadata=None, **columns):
        stored_messages.append({"id": f"{role}-message", "role": role, "content": content, "metadata": metadata})
        return SimpleNamespace(id=f"{role}-message")

    def fake_update_message_metadata(session, message_id, patch):
        message = next(item for item in stored_messages if item["id"] == message_id)
        message["metadata"] = {**(message["metadata"] or {}), **patch}

    monkeypatch.setattr(routes, "add_message", fake_add_message)
    monkeypatch.setattr(routes, "add_message_sources", lambda *args: None)
    monkeypatch.setattr(routes, "update_message_metadata", fake_update_message_metadata)

    routes.chat(ChatRequest(message="Điều kiện tốt nghiệp?"), session_factory=_fake_session_factory)

    assert stored_messages[0] == {
        "id": "user-message",
        "role": "user",
        "content": "Điều kiện tốt nghiệp?",
        "metadata": {"retrieval_debug": retrieval_debug},
    }


@pytest.mark.asyncio
async def test_chat_stream_delivers_ndjson_events(monkeypatch) -> None:
    import json

    retrieval_debug = {
        "rewritten_query": "học phí",
        "retrieved_chunks": [],
        "strong_context": True,
    }
    monkeypatch.setattr(routes.settings, "conversation_memory_enabled", False)
    monkeypatch.setattr(
        routes,
        "ensure_conversation",
        lambda session, conversation_id, user_id, title: SimpleNamespace(id="conversation-stream-1"),
    )
    def fake_iter_retrieve(message, top_k, history=None, budget=None):
        yield {
            "result": {
                "contexts": [
                    {
                        "source_name": "handbook.md",
                        "heading": "Học phí",
                        "section_path": "Học phí",
                        "text": "Nội dung học phí.",
                    }
                ],
                "retrieval_debug": retrieval_debug,
                "strong_context": True,
                "guardrail_allowed": True,
            }
        }

    monkeypatch.setattr(routes.rag_chain, "iter_retrieve_context", fake_iter_retrieve)
    monkeypatch.setattr(
        routes,
        "stream_answer_deltas_with_llm",
        lambda question, contexts, history=None, provider=None, budget=None, reasoning_effort=None, user_context=None: iter(
            [
                StreamDelta(kind=CONTENT_DELTA, text="Học "),
                StreamDelta(kind=CONTENT_DELTA, text="phí "),
                StreamDelta(kind=CONTENT_DELTA, text="PTIT [1]"),
            ]
        ),
    )
    monkeypatch.setattr(routes, "add_message", lambda *args, **kwargs: SimpleNamespace(id="msg-1"))
    monkeypatch.setattr(routes, "add_message_sources", lambda *args: None)
    monkeypatch.setattr(routes, "update_message_metadata", lambda *args: None)

    response = routes.chat_stream(ChatRequest(message="Học phí?"), session_factory=_fake_session_factory)
    events = []
    async for line in response.body_iterator:
        if line.strip():
            events.append(json.loads(line))

    types = [event["type"] for event in events]
    # Bước retrieval bị mock bỏ qua nên chỉ còn event step "generate".
    # QT5: câu hỏi chạm chủ đề học phí nên khuyến cáo là delta nội dung cuối, trước `done`.
    assert types == ["start", "step", "delta", "delta", "delta", "delta", "done"]
    assert "".join(event["content"] for event in events if event["type"] == "delta") == (
        "Học phí PTIT [1]" + ADVISORY
    )
    done_event = next(event for event in events if event["type"] == "done")
    assert done_event["answer"] == "Học phí PTIT [1]" + ADVISORY
    assert len(done_event["sources"]) == 1


