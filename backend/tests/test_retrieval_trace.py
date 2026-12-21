"""Màn Thử câu hỏi: RAG cải tiến và RAG cơ bản trên cùng chỉ mục, kèm vết từng bước."""

from app.generation import retrieval_trace
from app.generation.retrieval_trace import run_retrieval_test

CONTEXT = {
    "chunk_id": "c1",
    "document_id": "d1",
    "source_name": "Quy chế đào tạo",
    "section_path": "Điều 33",
    "text": "Sinh viên bị cảnh báo học tập khi điểm trung bình học kỳ dưới 1,0.",
    "vector_score": 0.61,
}


class _Retriever:
    def __init__(self) -> None:
        self.calls: list[dict] = []

    def retrieve(self, query, top_k=4, dataset_ids=None, audience=None, mode=None):
        self.calls.append({"query": query, "top_k": top_k, "dataset_ids": dataset_ids, "mode": mode})
        return [dict(CONTEXT)]


class _Chain:
    """Pipeline cải tiến giả: phát hai bước rồi kết quả với ``strong`` cho trước."""

    def __init__(self, *, strong: bool = True, allowed: bool = True) -> None:
        self.retriever = _Retriever()
        self.strong = strong
        self.allowed = allowed
        self.iter_calls = 0

    def iter_retrieve_context(self, question, top_k=4, dataset_ids=None, trace=False):
        self.iter_calls += 1
        self.trace = trace
        yield {"step": "query_rewrite", "detail": {}, "elapsed_ms": 12}
        yield {"step": "rerank", "detail": {}, "elapsed_ms": 30}
        debug = {
            "rewritten_query": "sinh viên bị cảnh báo học tập khi nào",
            "retrieved_chunks": [{"rank": 1, "chunk_id": "c9"}, {"rank": 2, "chunk_id": "c1"}],
            "selected_chunks": [{"rank": 1, "chunk_id": "c1"}],
            "guardrail": {"allowed": self.allowed, "reason": None if self.allowed else "out_of_scope"},
        }
        yield {
            "result": {
                "contexts": [dict(CONTEXT)] if self.allowed else [],
                "retrieval_debug": debug,
                "strong_context": self.strong and self.allowed,
                "guardrail_allowed": self.allowed,
                "answer_status": None if self.allowed else "out_of_scope",
            }
        }


def _no_context(debug: dict) -> str:
    return "Chưa tìm thấy thông tin này trong tài liệu. Liên hệ Phòng Giáo vụ."


def _llm(monkeypatch, answer: str | Exception) -> list[str]:
    calls: list[str] = []

    def fake(question, contexts, **_):
        calls.append(question)
        if isinstance(answer, Exception):
            raise answer
        return answer

    monkeypatch.setattr(retrieval_trace, "answer_with_llm", fake)
    return calls


def test_improved_returns_step_timings_and_before_after_lists_without_llm() -> None:
    chain = _Chain()

    body = run_retrieval_test("sv bi canh bao hoc tap khi nao", chain=chain, top_k=5, no_context_for=_no_context)

    assert body["pipeline"] == "improved"
    assert body["timings"] == [
        {"step": "query_rewrite", "elapsed_ms": 12},
        {"step": "rerank", "elapsed_ms": 30},
    ]
    assert [chunk["chunk_id"] for chunk in body["retrieval_debug"]["retrieved_chunks"]] == ["c9", "c1"]
    assert [chunk["chunk_id"] for chunk in body["retrieval_debug"]["selected_chunks"]] == ["c1"]
    assert body["total_ms"] == body["retrieval_ms"]
    assert "answer" not in body


def test_basic_uses_raw_question_vector_only_and_always_calls_llm(monkeypatch) -> None:
    chain = _Chain(strong=False)
    calls = _llm(monkeypatch, "Không rõ.")

    body = run_retrieval_test(
        "sv bi canh bao hoc tap khi nao",
        chain=chain,
        pipeline="basic",
        top_k=5,
        dataset_ids=["ds-1"],
        generate=True,
        no_context_for=_no_context,
    )

    assert chain.iter_calls == 0
    assert chain.retriever.calls == [
        {"query": "sv bi canh bao hoc tap khi nao", "top_k": 5, "dataset_ids": ["ds-1"], "mode": "vector"}
    ]
    assert body["retrieval_debug"]["retrieved_chunks"] == body["retrieval_debug"]["selected_chunks"]
    assert [step["step"] for step in body["timings"]] == ["retrieve"]
    # Không có cổng lẫn bước kiểm trích dẫn: câu không trích dẫn vẫn kèm mọi nguồn đã truy xuất.
    assert calls == ["sv bi canh bao hoc tap khi nao"]
    assert body["answer"] == "Không rõ."
    assert body["answer_status"] == "unchecked"
    assert [source["source_name"] for source in body["sources"]] == ["Quy chế đào tạo"]
    assert body["total_ms"] == body["retrieval_ms"] + body["generate_ms"]


def test_improved_gate_refusal_skips_llm(monkeypatch) -> None:
    calls = _llm(monkeypatch, "không được gọi")

    body = run_retrieval_test("phí gửi xe", chain=_Chain(strong=False), top_k=5, generate=True, no_context_for=_no_context)

    assert calls == []
    assert body["answer_status"] == "no_context"
    assert body["answer"] == _no_context({})
    assert body["sources"] == []
    assert body["llm_called"] is False


def test_improved_answer_without_valid_citation_is_replaced(monkeypatch) -> None:
    _llm(monkeypatch, "Sinh viên bị cảnh báo khi điểm thấp.")

    body = run_retrieval_test("cảnh báo học tập", chain=_Chain(), top_k=5, generate=True, no_context_for=_no_context)

    assert body["answer_status"] == "no_context"
    assert body["answer"] == _no_context({})
    assert body["sources"] == []


def test_improved_cited_answer_keeps_sources(monkeypatch) -> None:
    _llm(monkeypatch, "Khi điểm trung bình học kỳ dưới 1,0 [1].")

    body = run_retrieval_test("cảnh báo học tập", chain=_Chain(), top_k=5, generate=True, no_context_for=_no_context)

    assert body["answer_status"] == "answered"
    assert body["answer"] == "Khi điểm trung bình học kỳ dưới 1,0 [1]."
    assert [source["citation_id"] for source in body["sources"]] == [1]


def test_guardrail_block_returns_refusal_without_llm(monkeypatch) -> None:
    calls = _llm(monkeypatch, "không được gọi")

    body = run_retrieval_test("thời tiết", chain=_Chain(allowed=False), top_k=5, generate=True, no_context_for=_no_context)

    assert calls == []
    assert body["answer_status"] == "out_of_scope"
    assert body["answer"]
    assert body["sources"] == []


def test_llm_error_keeps_trace_and_reports_error(monkeypatch) -> None:
    _llm(monkeypatch, RuntimeError("upstream down"))

    body = run_retrieval_test("cảnh báo học tập", chain=_Chain(), top_k=5, generate=True, no_context_for=_no_context)

    assert body["answer"] is None
    assert "RuntimeError" in body["answer_error"]
    assert body["retrieval_debug"]["selected_chunks"]


def _events(**options) -> list[dict]:
    from app.generation.retrieval_trace import iter_retrieval_test

    return list(iter_retrieval_test("cảnh báo học tập", top_k=5, no_context_for=_no_context, **options))


def test_stream_improved_emits_steps_in_pipeline_order_then_result(monkeypatch) -> None:
    _llm(monkeypatch, "Khi điểm trung bình học kỳ dưới 1,0 [1].")
    chain = _Chain()

    events = _events(chain=chain, generate=True)

    assert chain.trace is True
    assert [event.get("step", event["type"]) for event in events] == [
        "query_rewrite",
        "rerank",
        "gate",
        "generate",
        "result",
    ]
    assert events[1]["elapsed_ms"] == 30
    assert events[2]["detail"]["strong_context"] is True
    assert events[3]["detail"]["answer_status"] == "answered"
    assert events[3]["elapsed_ms"] == events[-1]["generate_ms"]
    # Kết quả cuối giống hệt bản không stream.
    final = {key: value for key, value in events[-1].items() if key != "type"}
    assert final["answer"] == "Khi điểm trung bình học kỳ dưới 1,0 [1]."
    assert final["timings"] == [{"step": "query_rewrite", "elapsed_ms": 12}, {"step": "rerank", "elapsed_ms": 30}]


def test_stream_basic_emits_retrieve_with_chunks_then_generate(monkeypatch) -> None:
    _llm(monkeypatch, "Không rõ.")

    events = _events(chain=_Chain(), pipeline="basic", generate=True)

    assert [event.get("step", event["type"]) for event in events] == ["retrieve", "generate", "result"]
    detail = events[0]["detail"]
    assert [chunk["chunk_id"] for chunk in detail["retrieved_chunks"]] == ["c1"]
    assert detail["selected_chunks"] == detail["retrieved_chunks"]


def test_stream_guardrail_block_has_no_gate_step() -> None:
    events = _events(chain=_Chain(allowed=False))

    assert [event.get("step", event["type"]) for event in events] == ["query_rewrite", "rerank", "result"]
