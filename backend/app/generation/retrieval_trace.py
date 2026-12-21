"""Màn Thử câu hỏi: chạy một câu qua RAG cải tiến hoặc RAG cơ bản và trả vết từng bước.

- **Cải tiến** (``improved``): đúng pipeline của chat với cấu hình đã lưu — kiểm tra phạm vi, sửa
  và viết lại câu, truy xuất lai BM25 + vector, xếp hạng lại, cổng đủ căn cứ, kiểm trích dẫn.
- **Cơ bản** (``basic``): câu giữ nguyên → nhúng → top-k cosine → LLM. Không viết lại, không BM25,
  không xếp hạng lại, không cổng, không kiểm trích dẫn; dùng để so sánh trên cùng chỉ mục.

Vết gồm các đoạn trước/sau xếp hạng lại (``retrieval_debug``), thời gian từng bước, và nếu bật
sinh câu trả lời thì câu trả lời, trạng thái, nguồn trích dẫn và thời gian của LLM. Không ghi
hội thoại, không đọc/ghi bộ nhớ đệm.
"""

from __future__ import annotations

import logging
import time
from collections.abc import Callable
from typing import Any, Literal

from app.generation.answer_control import classify_answer
from app.generation.citations import public_citations
from app.generation.llm import answer_with_llm
from app.generation.rag_chain import ANSWERED, NO_CONTEXT, RagChain, _debug_chunk
from app.guardrails import refusal_answer
from app.llm import describe_error

logger = logging.getLogger(__name__)

Pipeline = Literal["improved", "basic"]
BASIC: Pipeline = "basic"
IMPROVED: Pipeline = "improved"
# RAG cơ bản đưa thẳng top-k cho LLM, không có bước kiểm nào nên trạng thái không phải "answered".
UNCHECKED = "unchecked"


def run_retrieval_test(
    question: str,
    *,
    chain: RagChain,
    pipeline: Pipeline = IMPROVED,
    top_k: int,
    dataset_ids: list[str] | None = None,
    generate: bool = False,
    no_context_for: Callable[[dict], str],
) -> dict[str, Any]:
    """``no_context_for(retrieval_debug)`` dựng câu không đủ căn cứ như chat (kèm phòng ban)."""
    started = time.perf_counter()
    if pipeline == BASIC:
        result, timings = _basic_retrieve(chain, question, top_k, dataset_ids)
    else:
        result, timings = _improved_retrieve(chain, question, top_k, dataset_ids)
    retrieval_ms = _elapsed_ms(started)
    response: dict[str, Any] = {
        "query": question,
        "pipeline": pipeline,
        "contexts": result.get("contexts", []),
        "retrieval_debug": result.get("retrieval_debug", {}),
        "strong_context": result.get("strong_context", False),
        "timings": timings,
        "retrieval_ms": retrieval_ms,
    }
    generate_ms = 0
    if generate:
        generate_started = time.perf_counter()
        response.update(_generate(question, pipeline, result, no_context_for))
        generate_ms = _elapsed_ms(generate_started)
        response["generate_ms"] = generate_ms
    response["total_ms"] = retrieval_ms + generate_ms
    return response


def _improved_retrieve(
    chain: RagChain, question: str, top_k: int, dataset_ids: list[str] | None
) -> tuple[dict, list[dict]]:
    timings: list[dict] = []
    result: dict = {}
    for event in chain.iter_retrieve_context(question, top_k=top_k, dataset_ids=dataset_ids):
        if "result" in event:
            result = event["result"]
        else:
            timings.append({"step": event["step"], "elapsed_ms": event["elapsed_ms"]})
    return result, timings


def _basic_retrieve(
    chain: RagChain, question: str, top_k: int, dataset_ids: list[str] | None
) -> tuple[dict, list[dict]]:
    started = time.perf_counter()
    # Không có đích đối tượng → retriever chỉ cắt top-k theo cosine (ưu tiên văn bản chính thức,
    # nếu bật, chỉ đổi thứ tự trong top-k). Chế độ vector ghi đè cho riêng lượt này.
    contexts = chain.retriever.retrieve(question, top_k=top_k, dataset_ids=dataset_ids, mode="vector")
    chunks = [_debug_chunk(context, rank) for rank, context in enumerate(contexts, start=1)]
    retrieval_debug = {
        "original_query": question,
        "rewritten_query": question,
        "retrieval_queries": [question],
        "requested_top_k": top_k,
        "candidate_count": len(contexts),
        "dataset_ids": dataset_ids,
        # Không xếp hạng lại: danh sách truy xuất cũng là danh sách đưa cho LLM.
        "retrieved_chunks": chunks,
        "selected_chunks": chunks,
        "strong_context": True,
    }
    result = {
        "contexts": contexts,
        "retrieval_debug": retrieval_debug,
        # Không có cổng: RAG cơ bản luôn gọi LLM.
        "strong_context": True,
        "guardrail_allowed": True,
        "answer_status": None,
    }
    return result, [{"step": "retrieve", "elapsed_ms": _elapsed_ms(started)}]


def _generate(
    question: str,
    pipeline: Pipeline,
    result: dict,
    no_context_for: Callable[[dict], str],
) -> dict[str, Any]:
    retrieval_debug = result.get("retrieval_debug") or {}
    contexts = result.get("contexts") or []
    if not result.get("guardrail_allowed", True):
        reason = (retrieval_debug.get("guardrail") or {}).get("reason")
        return _outcome(refusal_answer(reason), result.get("answer_status"), [], llm_called=False)
    if not result.get("strong_context"):
        return _outcome(no_context_for(retrieval_debug), NO_CONTEXT, [], llm_called=False)
    try:
        answer = answer_with_llm(question, contexts)
    except Exception as exc:  # noqa: BLE001 - lỗi LLM hiện cho admin, vết truy xuất vẫn trả về
        logger.warning("Thử câu hỏi: LLM lỗi khi sinh câu trả lời: %s", describe_error(exc))
        return {"answer": None, "answer_status": None, "sources": [], "llm_called": True, "answer_error": describe_error(exc)}
    if pipeline == BASIC:
        return _outcome(answer, UNCHECKED, public_citations(contexts), llm_called=True)
    status, replace = classify_answer(answer, contexts)
    if replace:
        answer = no_context_for(retrieval_debug)
    sources = public_citations(contexts) if status == ANSWERED else []
    return _outcome(answer, status, sources, llm_called=True)


def _outcome(answer: str, status: str | None, sources: list[dict], *, llm_called: bool) -> dict[str, Any]:
    return {"answer": answer, "answer_status": status, "sources": sources, "llm_called": llm_called}


def _elapsed_ms(started: float) -> int:
    return round((time.perf_counter() - started) * 1000)
