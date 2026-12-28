"""Câu trả lời dựng sẵn: mọi luồng hỏi đáp phát đúng câu đó, không gọi LLM viết câu trả lời."""

import pytest

from app.api import routes
from app.api.schemas import ChatRequest
from app.generation.answer_control import ADVISORY
from app.generation.rag_chain import ANSWERED, NO_CONTEXT, PreparedQuery, RagChain
from app.generation.refusal import NO_CONTEXT_ANSWER
from app.generation.retrieval_trace import run_retrieval_test
from app.retrieval.audience import UserContext
from app.suggestions.answering import answer_once
from tests.test_advisory import _fake_session_factory, _prepare, _read_events

CONTEXTS = [
    {
        "chunk_id": f"d{n}::c1",
        "document_id": f"d{n}",
        "source_name": f"ctdt-{n}.md",
        "section_path": f"Chương trình {n} > Học kỳ 2",
        "text": "Toán rời rạc 2 (3 tín chỉ)",
    }
    for n in (1, 2)
]
PREBUILT = "Có 2 chương trình có học phần Toán rời rạc 2:\n- Chương trình 1 [1]\n- Chương trình 2 [2]"
QUESTION = "Chương trình nào có môn Toán rời rạc 2?"


def _prepared(user_context=None) -> PreparedQuery:
    return PreparedQuery(QUESTION, QUESTION, {}, {"allowed": True, "reason": "ok"}, None, user_context)


def _result(prebuilt: str | None = PREBUILT, **overrides) -> dict:
    options = {"contexts": [dict(c) for c in CONTEXTS], "retrieval_debug": {"retrieved_chunks": []}, "strong_context": True}
    return _prepared().result(**{**options, **overrides}, prebuilt_answer=prebuilt)


def _forbid(*args, **kwargs):
    raise AssertionError("Không được gọi LLM viết câu trả lời khi đã có câu dựng sẵn.")


class _PrebuiltChain(RagChain):
    def __init__(self, result: dict) -> None:
        super().__init__(retriever_=object())
        self._result = result

    def iter_retrieve_context(self, question, **kwargs):
        yield {"result": self._result}


def test_result_without_prebuilt_answer_keeps_the_old_flow() -> None:
    assert _result(None)["prebuilt_answer"] is None
    # Lượt không đủ căn cứ không được mang câu dựng sẵn.
    assert _result(strong_context=False)["prebuilt_answer"] is None


def test_non_stream_answer_uses_prebuilt_text(monkeypatch) -> None:
    monkeypatch.setattr("app.generation.rag_chain.answer_with_llm", _forbid)

    result = _PrebuiltChain(_result()).answer(QUESTION)

    assert result["answer"] == PREBUILT
    assert result["answer_status"] == ANSWERED
    assert [source["citation_id"] for source in result["sources"]] == [1, 2]


def test_non_stream_answer_drops_invented_citations(monkeypatch) -> None:
    monkeypatch.setattr("app.generation.rag_chain.answer_with_llm", _forbid)

    result = _PrebuiltChain(_result("Có ở chương trình 1 [1] và nơi khác [9].")).answer(QUESTION)

    assert result["answer"] == "Có ở chương trình 1 [1] và nơi khác."


@pytest.mark.parametrize(
    ("text", "status"), [(PREBUILT, ANSWERED), ("Có ở hai chương trình.", NO_CONTEXT), ("Có [7].", NO_CONTEXT)]
)
def test_suggestion_check_judges_prebuilt_answer_like_an_llm_answer(monkeypatch, text, status) -> None:
    """``answer_once`` là đường chung của /chat và lượt chạy thử câu hỏi gợi ý."""
    monkeypatch.setattr("app.generation.rag_chain.answer_with_llm", _forbid)

    outcome = answer_once(
        QUESTION,
        chain=_PrebuiltChain(_result(text)),
        session_factory=_fake_session_factory,
        no_context_for=lambda *args: NO_CONTEXT_ANSWER,
        sources_info=lambda factory, sources: sources,
    )

    assert outcome.answer_status == status
    assert outcome.answer == (text if status == ANSWERED else NO_CONTEXT_ANSWER)
    assert bool(outcome.sources) is (status == ANSWERED)


async def test_stream_emits_and_saves_prebuilt_answer(monkeypatch) -> None:
    stored: list[dict] = []
    _prepare(monkeypatch, stored, retrieval=_result())
    monkeypatch.setattr(routes, "stream_answer_deltas_with_llm", _forbid)

    events = await _read_events(
        routes.chat_stream(ChatRequest(message=QUESTION), session_factory=_fake_session_factory)
    )

    assert "".join(event["content"] for event in events if event["type"] == "delta") == PREBUILT
    done = events[-1]
    assert (done["type"], done["answer_status"], done["answer"]) == ("done", ANSWERED, PREBUILT)
    assert len(done["sources"]) == 2
    assert stored[-1]["content"] == PREBUILT


async def test_stream_replaces_prebuilt_answer_without_valid_citation(monkeypatch) -> None:
    stored: list[dict] = []
    _prepare(monkeypatch, stored, retrieval=_result("Có ở hai chương trình [8]."))
    monkeypatch.setattr(routes, "stream_answer_deltas_with_llm", _forbid)
    monkeypatch.setattr(routes, "_no_context_answer_for", lambda *args: NO_CONTEXT_ANSWER)

    events = await _read_events(
        routes.chat_stream(ChatRequest(message=QUESTION), session_factory=_fake_session_factory)
    )

    assert [event["content"] for event in events if event["type"] == "replace"] == [NO_CONTEXT_ANSWER]
    assert events[-1]["answer_status"] == NO_CONTEXT
    assert events[-1]["sources"] == []
    assert stored[-1]["content"] == NO_CONTEXT_ANSWER


async def test_stream_appends_advisory_and_caches_prebuilt_answer(monkeypatch) -> None:
    stored: list[dict] = []
    cached: list[tuple] = []
    related: list[list[dict]] = []
    _prepare(monkeypatch, stored)
    profile = UserContext(cohort="D25", major="CN")

    def prepare(question, history=None, budget=None, user_context=None):
        yield {"prepared": _prepared(user_context)}

    def answer_context(prepared, top_k=4, dataset_ids=None, budget=None):
        yield {
            "result": prepared.result(
                contexts=[dict(c) for c in CONTEXTS],
                retrieval_debug={},
                strong_context=True,
                related_pool=[dict(c) for c in CONTEXTS],
                prebuilt_answer=PREBUILT,
            )
        }

    monkeypatch.setattr(routes.rag_chain, "iter_prepare_query", prepare)
    monkeypatch.setattr(routes.rag_chain, "iter_answer_context", answer_context)
    monkeypatch.setattr(routes, "stream_answer_deltas_with_llm", _forbid)
    monkeypatch.setattr(routes, "_user_context", lambda session, user_id: profile)
    monkeypatch.setattr(routes, "_lookup_cached_answer", lambda *args: None)
    monkeypatch.setattr(routes, "_read_cache_epochs", lambda *args: {"g1": 0})
    monkeypatch.setattr(routes, "_store_cached_answer", lambda *args: cached.append(args))
    monkeypatch.setattr(routes, "_pick_related", lambda pool, debug: related.append(pool) or [])
    monkeypatch.setattr(routes.settings, "cache_enabled", True)
    monkeypatch.setattr(routes.settings, "chunk_strategy", "legal")

    # Câu hỏi chạm chủ đề quan trọng nên phải có khuyến cáo (QT5).
    events = await _read_events(
        routes.chat_stream(
            ChatRequest(message=QUESTION + " Học phí thế nào?"), session_factory=_fake_session_factory
        )
    )

    assert events[-1]["answer"] == PREBUILT + ADVISORY
    assert stored[-1]["content"] == PREBUILT + ADVISORY
    assert cached and cached[0][4] == PREBUILT + ADVISORY
    # Câu hỏi liên quan vẫn bốc từ đoạn nguồn của lượt.
    assert [chunk["chunk_id"] for chunk in related[0]] == ["d1::c1", "d2::c1"]


def test_trace_screen_shows_prebuilt_answer_without_llm(monkeypatch) -> None:
    monkeypatch.setattr("app.generation.retrieval_trace.answer_with_llm", _forbid)

    body = run_retrieval_test(
        QUESTION, chain=_PrebuiltChain(_result()), top_k=4, generate=True, no_context_for=lambda debug: NO_CONTEXT_ANSWER
    )

    assert body["answer"] == PREBUILT
    assert body["llm_called"] is False
    assert body["answer_status"] == ANSWERED
