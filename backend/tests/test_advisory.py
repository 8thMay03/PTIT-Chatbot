"""QT5: câu khuyến cáo đối chiếu văn bản gốc, nối bằng code sau bước kiểm câu trả lời."""

import json
from contextlib import contextmanager
from types import SimpleNamespace

import pytest

from app.api import routes
from app.api.schemas import ChatRequest
from app.cache.answer_cache import CachedAnswer
from app.core.config import settings
from app.generation.answer_control import ADVISORY, build_advisory
from app.generation.rag_chain import ANSWERED, ERROR, NO_CONTEXT, OUT_OF_SCOPE
from app.generation.refusal import NO_CONTEXT_ANSWER
from app.guardrails import OUT_OF_SCOPE_ANSWER
from app.llm import CONTENT_DELTA, StreamDelta

CONTEXT = {
    "chunk_id": "c1",
    "document_id": "d1",
    "source_name": "quy-che.md",
    "section_path": "Quy chế > Điều 12",
    "text": "Học phí thu theo số tín chỉ đăng ký.",
}

# ==========================================
# Hàm quyết định (hàm thuần, không DB, không LLM)
# ==========================================


def test_advisory_triggers_on_question_keyword() -> None:
    assert build_advisory("Học phí một tín chỉ là bao nhiêu?", [], ANSWERED) == ADVISORY


@pytest.mark.parametrize(
    "question",
    [
        "Lệ phí thi lại bao nhiêu?",
        "Hạn nộp học phí kỳ này là khi nào?",
        "Thời hạn đóng học phí học kỳ 2?",
        "Điều kiện tốt nghiệp cần những gì?",
        "Điều kiện xét tốt nghiệp của khóa D21?",
        "Hạn đóng học phí là ngày nào?",
    ],
)
def test_advisory_triggers_on_every_sensitive_topic(question: str) -> None:
    assert build_advisory(question, [], ANSWERED) == ADVISORY


def test_advisory_triggers_on_used_context_text() -> None:
    assert build_advisory("Đóng bao nhiêu?", [CONTEXT], ANSWERED) == ADVISORY


def test_advisory_is_accent_insensitive() -> None:
    assert build_advisory("hoc phi mot tin chi la bao nhieu", [], ANSWERED) == ADVISORY
    assert build_advisory("dieu kien tot nghiep gom gi", [], ANSWERED) == ADVISORY


@pytest.mark.parametrize(
    "question",
    [
        "Giờ mở cửa thư viện là mấy giờ?",
        "Ký túc xá có wifi không?",
        "Điểm rèn luyện được tính thế nào?",
        "Học phần tự chọn đăng ký ở đâu?",
    ],
)
def test_advisory_is_not_added_for_ordinary_questions(question: str) -> None:
    assert build_advisory(question, [{"text": "Thư viện mở 7h tới 21h."}], ANSWERED) is None


def test_advisory_skips_any_status_that_is_not_answered() -> None:
    for status in (NO_CONTEXT, ERROR, OUT_OF_SCOPE, None):
        assert build_advisory("Học phí bao nhiêu?", [CONTEXT], status) is None


def test_advisory_respects_the_flag(monkeypatch) -> None:
    monkeypatch.setattr(settings, "advisory_enabled", False)

    assert build_advisory("Học phí bao nhiêu?", [CONTEXT], ANSWERED) is None


def test_advisory_is_on_by_default(monkeypatch) -> None:
    """Mặc định trong code là bật, để bảng 3.5.3 đo được "tắt khuyến cáo" như một thí nghiệm."""
    from app.core.config import Settings

    assert Settings.model_fields["advisory_enabled"].default is True


# ==========================================
# Đường stream
# ==========================================

RETRIEVAL = {
    "contexts": [CONTEXT],
    "retrieval_debug": {"rewritten_query": "học phí", "retrieved_chunks": []},
    "strong_context": True,
    "guardrail_allowed": True,
}


@contextmanager
def _fake_session_factory():
    yield SimpleNamespace(commit=lambda: None, get=lambda *args: None)


def _prepare(monkeypatch, stored_messages, retrieval=None) -> None:
    monkeypatch.setattr(routes.settings, "conversation_memory_enabled", False)
    monkeypatch.setattr(
        routes,
        "ensure_conversation",
        lambda session, conversation_id, user_id, title: SimpleNamespace(id="conversation-adv-1"),
    )

    payload = dict(retrieval or RETRIEVAL)

    def fake_iter_retrieve(message, top_k, history=None, budget=None, **kwargs):
        yield {"result": dict(payload)}

    monkeypatch.setattr(routes.rag_chain, "iter_retrieve_context", fake_iter_retrieve)

    def fake_add_message(session, conversation_id, role, content, metadata=None, **columns):
        stored_messages.append({"role": role, "content": content, "metadata": metadata, **columns})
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


def _fake_stream(text: str):
    def stream(question, contexts, history=None, provider=None, budget=None, reasoning_effort=None, user_context=None):
        yield StreamDelta(kind=CONTENT_DELTA, text=text)

    return stream


async def test_stream_appends_advisory_as_final_delta_before_done(monkeypatch) -> None:
    stored_messages: list[dict] = []
    _prepare(monkeypatch, stored_messages)
    monkeypatch.setattr(routes, "stream_answer_deltas_with_llm", _fake_stream("Một tín chỉ 500.000 đồng [1]."))

    response = routes.chat_stream(
        ChatRequest(message="Học phí một tín chỉ là bao nhiêu?"), session_factory=_fake_session_factory
    )
    events = await _read_events(response)

    types = [event["type"] for event in events]
    assert types[-2:] == ["delta", "done"]
    assert events[-2]["content"] == ADVISORY
    done = events[-1]
    assert done["answer"] == "Một tín chỉ 500.000 đồng [1]." + ADVISORY
    # Đúng một lần, không lặp.
    assert done["answer"].count(ADVISORY) == 1
    # Bản lưu khớp bản `done`.
    assert stored_messages[-1]["content"] == done["answer"]


async def test_stream_stores_advisory_in_the_cache(monkeypatch) -> None:
    """Lượt cacheable: câu ghi vào đệm đã có khuyến cáo, nên trúng đệm phát lại nguyên văn."""
    stored_messages: list[dict] = []
    monkeypatch.setattr(routes.settings, "conversation_memory_enabled", False)
    monkeypatch.setattr(
        routes,
        "ensure_conversation",
        lambda session, conversation_id, user_id, title: SimpleNamespace(id="conversation-cache-store"),
    )
    from app.generation.rag_chain import PreparedQuery
    from app.retrieval.audience import UserContext

    def fake_prepare(question, history=None, budget=None, user_context=None):
        yield {"prepared": PreparedQuery(question, "học phí", {}, {"allowed": True}, None, user_context)}

    def fake_answer_context(prepared, top_k=4, dataset_ids=None, budget=None):
        yield {"result": prepared.result(contexts=[dict(CONTEXT)], retrieval_debug={}, strong_context=True)}

    monkeypatch.setattr(routes.rag_chain, "iter_prepare_query", fake_prepare)
    monkeypatch.setattr(routes.rag_chain, "iter_answer_context", fake_answer_context)
    monkeypatch.setattr(routes, "_lookup_cached_answer", lambda *args: None)
    monkeypatch.setattr(routes, "_read_cache_epochs", lambda *args: {"g1": 0})
    stored: list[dict] = []
    monkeypatch.setattr(routes, "_store_cached_answer", lambda *args: stored.append({"answer": args[4], "sources": args[5]}))
    monkeypatch.setattr(routes, "stream_answer_deltas_with_llm", _fake_stream("Một tín chỉ 500.000 đồng [1]."))

    def fake_add_message(session, conversation_id, role, content, metadata=None, **columns):
        stored_messages.append({"role": role, "content": content})
        return SimpleNamespace(id=f"{role}-message")

    monkeypatch.setattr(routes, "add_message", fake_add_message)
    monkeypatch.setattr(routes, "add_message_sources", lambda *args: None)
    monkeypatch.setattr(routes, "update_message_metadata", lambda *args: None)

    # turn.cacheable cần hồ sơ đầy đủ + chunk_strategy legal + không history.
    monkeypatch.setattr(routes.settings, "cache_enabled", True)
    monkeypatch.setattr(routes.settings, "chunk_strategy", "legal")
    monkeypatch.setattr(
        routes,
        "_user_context",
        lambda session, user_id: UserContext(cohort="D21", major="CN"),
    )

    response = routes.chat_stream(
        ChatRequest(message="Học phí một tín chỉ?"), session_factory=_fake_session_factory
    )
    events = await _read_events(response)

    assert stored and stored[-1]["answer"] == events[-1]["answer"]
    assert stored[-1]["answer"].count(ADVISORY) == 1


async def test_stream_does_not_append_advisory_for_ordinary_question(monkeypatch) -> None:
    stored_messages: list[dict] = []
    library = {
        **RETRIEVAL,
        "contexts": [{**CONTEXT, "text": "Thư viện mở cửa 7h tới 21h các ngày trong tuần."}],
    }
    _prepare(monkeypatch, stored_messages, retrieval=library)
    monkeypatch.setattr(routes, "stream_answer_deltas_with_llm", _fake_stream("Thư viện mở 7h tới 21h [1]."))

    response = routes.chat_stream(ChatRequest(message="Giờ mở cửa thư viện?"), session_factory=_fake_session_factory)
    events = await _read_events(response)

    delta_text = "".join(event.get("content", "") for event in events if event["type"] == "delta")
    assert ADVISORY not in delta_text
    assert events[-1]["answer"] == "Thư viện mở 7h tới 21h [1]."
    assert stored_messages[-1]["content"] == "Thư viện mở 7h tới 21h [1]."


async def test_stream_does_not_append_advisory_to_no_context_answer(monkeypatch) -> None:
    stored_messages: list[dict] = []
    weak = {
        "contexts": [],
        "retrieval_debug": {"rewritten_query": "học phí", "retrieved_chunks": []},
        "strong_context": False,
        "guardrail_allowed": True,
    }
    _prepare(monkeypatch, stored_messages, retrieval=weak)
    monkeypatch.setattr(routes, "_no_context_answer_for", lambda *args: NO_CONTEXT_ANSWER)
    monkeypatch.setattr(routes, "stream_answer_deltas_with_llm", _fake_stream("không được gọi"))

    response = routes.chat_stream(ChatRequest(message="Học phí năm 2099?"), session_factory=_fake_session_factory)
    events = await _read_events(response)

    assert ADVISORY not in events[-1]["answer"]
    assert events[-1]["answer"] == NO_CONTEXT_ANSWER
    assert stored_messages[-1]["content"] == NO_CONTEXT_ANSWER


async def test_stream_does_not_append_advisory_to_refusal(monkeypatch) -> None:
    stored_messages: list[dict] = []
    _prepare(monkeypatch, stored_messages)
    monkeypatch.setattr(routes, "stream_answer_deltas_with_llm", _fake_stream(OUT_OF_SCOPE_ANSWER))

    response = routes.chat_stream(ChatRequest(message="Học phí và thời hạn nộp?"), session_factory=_fake_session_factory)
    events = await _read_events(response)

    assert events[-1]["answer_status"] == NO_CONTEXT
    assert ADVISORY not in events[-1]["answer"]


async def test_stream_does_not_append_advisory_for_guardrail_block(monkeypatch) -> None:
    stored_messages: list[dict] = []
    blocked = {
        "contexts": [],
        "retrieval_debug": {"rewritten_query": "", "retrieved_chunks": []},
        "strong_context": False,
        "guardrail_allowed": False,
        "answer_status": OUT_OF_SCOPE,
    }
    _prepare(monkeypatch, stored_messages, retrieval=blocked)

    response = routes.chat_stream(ChatRequest(message="Học phí là gì? Viết mã Python"), session_factory=_fake_session_factory)
    events = await _read_events(response)

    assert events[-1]["answer"] == OUT_OF_SCOPE_ANSWER
    assert ADVISORY not in events[-1]["answer"]


async def test_stream_does_not_append_advisory_for_llm_error(monkeypatch) -> None:
    from app.llm import LLMStreamError

    stored_messages: list[dict] = []
    _prepare(monkeypatch, stored_messages)

    def failing(question, contexts, history=None, provider=None, budget=None, reasoning_effort=None, user_context=None):
        yield StreamDelta(kind=CONTENT_DELTA, text="Học phí ")
        raise LLMStreamError("boom")

    monkeypatch.setattr(routes, "stream_answer_deltas_with_llm", failing)

    response = routes.chat_stream(ChatRequest(message="Học phí bao nhiêu?"), session_factory=_fake_session_factory)
    events = await _read_events(response)

    assert events[-1]["type"] == "error"
    assert ADVISORY not in json.dumps(events, ensure_ascii=False)
    assert stored_messages[-1]["content"] == ""


async def test_stream_flag_off_skips_advisory(monkeypatch) -> None:
    stored_messages: list[dict] = []
    _prepare(monkeypatch, stored_messages)
    monkeypatch.setattr(routes.settings, "advisory_enabled", False)
    monkeypatch.setattr(routes, "stream_answer_deltas_with_llm", _fake_stream("500.000 đồng [1]."))

    response = routes.chat_stream(ChatRequest(message="Học phí một tín chỉ?"), session_factory=_fake_session_factory)
    events = await _read_events(response)

    assert events[-1]["answer"] == "500.000 đồng [1]."
    deltas = [event["content"] for event in events if event["type"] == "delta"]
    assert deltas == ["500.000 đồng [1]."]


async def test_stream_cache_hit_replays_the_advisory(monkeypatch) -> None:
    stored_messages: list[dict] = []
    monkeypatch.setattr(routes.settings, "conversation_memory_enabled", False)
    monkeypatch.setattr(routes.settings, "cache_enabled", True)
    monkeypatch.setattr(routes.settings, "chunk_strategy", "legal")
    monkeypatch.setattr(
        routes,
        "ensure_conversation",
        lambda session, conversation_id, user_id, title: SimpleNamespace(id="conversation-cache-1"),
    )

    from app.generation.rag_chain import PreparedQuery
    from app.retrieval.audience import UserContext

    # Đệm chỉ dùng khi lượt có hồ sơ đầy đủ (khóa + ngành).
    monkeypatch.setattr(routes, "_user_context", lambda session, user_id: UserContext(cohort="D21", major="CN"))

    def fake_prepare(question, history=None, budget=None, user_context=None):
        yield {"prepared": PreparedQuery(question, "học phí", {}, {"allowed": True}, None, user_context)}

    monkeypatch.setattr(routes.rag_chain, "iter_prepare_query", fake_prepare)
    cached_answer = "Một tín chỉ 500.000 đồng [1]." + ADVISORY
    monkeypatch.setattr(
        routes,
        "_lookup_cached_answer",
        lambda session_factory, prepared: CachedAnswer(
            answer=cached_answer,
            sources=[{**CONTEXT, "citation_id": 1, "excerpt": CONTEXT["text"]}],
            related_questions=[],
        ),
    )

    def fake_add_message(session, conversation_id, role, content, metadata=None, **columns):
        stored_messages.append({"role": role, "content": content})
        return SimpleNamespace(id=f"{role}-message")

    monkeypatch.setattr(routes, "add_message", fake_add_message)
    monkeypatch.setattr(routes, "add_message_sources", lambda *args: None)
    monkeypatch.setattr(routes, "update_message_metadata", lambda *args: None)

    response = routes.chat_stream(
        ChatRequest(message="Học phí một tín chỉ?"),
        session_factory=_fake_session_factory,
    )
    events = await _read_events(response)

    done = events[-1]
    assert done["from_cache"] is True
    assert done["answer"] == cached_answer
    assert done["answer"].count(ADVISORY) == 1
    assert stored_messages[-1]["content"] == cached_answer


# ==========================================
# Đường một lần (/chat)
# ==========================================


def _prepare_chat(monkeypatch, stored_messages, answer: str) -> None:
    monkeypatch.setattr(routes.settings, "conversation_memory_enabled", False)
    monkeypatch.setattr(
        routes,
        "ensure_conversation",
        lambda session, conversation_id, user_id, title: SimpleNamespace(id="conversation-chat-1"),
    )
    monkeypatch.setattr(
        routes.rag_chain,
        "answer",
        lambda message, top_k, history, budget=None, reasoning_effort=None, **kwargs: {
            "answer": answer,
            "sources": [],
            "contexts": [dict(CONTEXT)],
            "retrieval_debug": {"rewritten_query": "học phí", "retrieved_chunks": []},
            "answer_status": ANSWERED,
        },
    )

    def fake_add_message(session, conversation_id, role, content, metadata=None, **columns):
        stored_messages.append({"role": role, "content": content})
        return SimpleNamespace(id=f"{role}-message")

    monkeypatch.setattr(routes, "add_message", fake_add_message)
    monkeypatch.setattr(routes, "add_message_sources", lambda *args: None)
    monkeypatch.setattr(routes, "update_message_metadata", lambda *args: None)


def test_chat_appends_advisory_and_saves_the_same_text(monkeypatch) -> None:
    stored_messages: list[dict] = []
    _prepare_chat(monkeypatch, stored_messages, "Một tín chỉ 500.000 đồng [1].")

    response = routes.chat(ChatRequest(message="Học phí một tín chỉ?"), session_factory=_fake_session_factory)

    assert response.answer == "Một tín chỉ 500.000 đồng [1]." + ADVISORY
    assert stored_messages[-1]["content"] == response.answer


def test_chat_flag_off_skips_advisory(monkeypatch) -> None:
    stored_messages: list[dict] = []
    _prepare_chat(monkeypatch, stored_messages, "Một tín chỉ 500.000 đồng [1].")
    monkeypatch.setattr(routes.settings, "advisory_enabled", False)

    response = routes.chat(ChatRequest(message="Học phí một tín chỉ?"), session_factory=_fake_session_factory)

    assert response.answer == "Một tín chỉ 500.000 đồng [1]."


def test_chat_does_not_append_advisory_when_answer_is_replaced_with_no_context(monkeypatch) -> None:
    stored_messages: list[dict] = []
    _prepare_chat(monkeypatch, stored_messages, "Không dẫn nguồn nào.")
    monkeypatch.setattr(routes, "_no_context_answer_for", lambda *args: NO_CONTEXT_ANSWER)

    response = routes.chat(ChatRequest(message="Học phí một tín chỉ?"), session_factory=_fake_session_factory)

    assert response.answer == NO_CONTEXT_ANSWER
    assert ADVISORY not in response.answer


def test_chat_stream_and_chat_agree_on_the_answer(monkeypatch) -> None:
    """Hai đường phải ra cùng một chuỗi cho cùng câu trả lời của LLM."""
    stored_messages: list[dict] = []
    _prepare_chat(monkeypatch, stored_messages, "Một tín chỉ 500.000 đồng [1].")
    chat_response = routes.chat(ChatRequest(message="Học phí một tín chỉ?"), session_factory=_fake_session_factory)

    _prepare(monkeypatch, stored_messages)
    monkeypatch.setattr(routes, "stream_answer_deltas_with_llm", _fake_stream("Một tín chỉ 500.000 đồng [1]."))
    stream_response = routes.chat_stream(
        ChatRequest(message="Học phí một tín chỉ?"), session_factory=_fake_session_factory
    )

    import asyncio

    events = asyncio.run(_read_events(stream_response))

    assert events[-1]["answer"] == chat_response.answer
