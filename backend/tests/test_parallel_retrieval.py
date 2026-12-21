"""Truy xuất song song (RETRIEVAL_PARALLEL_ENABLED): nhánh vector chạy cùng lúc với BM25, các
biến thể multi-query/ý phân rã chạy cùng lúc với nhau; kết quả giữ nguyên như khi chạy tuần tự.

Fake chờ nhau ở một ``threading.Barrier``: chạy tuần tự thì lượt đầu chờ hết hạn và ném
``BrokenBarrierError``, nên test chỉ qua được khi các lượt thực sự chồng lên nhau.
"""

from __future__ import annotations

import threading
import time

import pytest

from app.core.config import settings
from app.generation.query_rewriter import VietnameseQueryRewriter
from app.generation.rag_chain import RagChain
from app.retrieval.retriever import Retriever

BARRIER_TIMEOUT = 2.0


class FakeEmbedding:
    def embed_query(self, texts: list[str]) -> list[list[float]]:
        return [[0.1, 0.2] for _ in texts]


class BarrierVectorStore:
    def __init__(self, results: list[dict], barrier: threading.Barrier | None) -> None:
        self.results = results
        self.barrier = barrier

    def search(self, embedding, top_k, dataset_ids=None, **kwargs):
        if self.barrier is not None:
            self.barrier.wait()
        return [dict(result) for result in self.results][:top_k]


class BarrierKeyword:
    def __init__(self, results: list[dict], barrier: threading.Barrier | None) -> None:
        self.results = results
        self.barrier = barrier

    def search(self, query, top_k, dataset_ids=None):
        if self.barrier is not None:
            self.barrier.wait()
        return [dict(result) for result in self.results][:top_k]


class FailingKeyword:
    def search(self, query, top_k, dataset_ids=None):
        raise RuntimeError("bm25 hỏng")


def _chunk(chunk_id: str, **extra) -> dict:
    return {
        "chunk_id": chunk_id,
        "document_id": "d1",
        "chunk_index": 0,
        "source_name": "d1.md",
        "text": f"Nội dung {chunk_id}.",
        **extra,
    }


VECTOR_RESULTS = [_chunk("v1", score=0.9), _chunk("shared", score=0.8)]
KEYWORD_RESULTS = [_chunk("shared", score=4.0, bm25_norm_score=0.6), _chunk("k1", score=3.0, bm25_norm_score=0.4)]


def _retriever(barrier: threading.Barrier | None, keyword=None) -> Retriever:
    return Retriever(
        embedding_model=FakeEmbedding(),
        vector_store=BarrierVectorStore(VECTOR_RESULTS, barrier),
        keyword_search=keyword or BarrierKeyword(KEYWORD_RESULTS, barrier),
    )


@pytest.fixture
def hybrid(monkeypatch):
    monkeypatch.setattr(settings, "retrieval_mode", "hybrid")
    monkeypatch.setattr(settings, "audience_priority_enabled", False)


def test_hybrid_runs_vector_and_bm25_concurrently(monkeypatch, hybrid) -> None:
    monkeypatch.setattr(settings, "retrieval_parallel_enabled", True)
    parallel = _retriever(threading.Barrier(2, timeout=BARRIER_TIMEOUT)).retrieve("học phí", top_k=3)

    monkeypatch.setattr(settings, "retrieval_parallel_enabled", False)
    sequential = _retriever(None).retrieve("học phí", top_k=3)

    assert [context["chunk_id"] for context in parallel] == ["shared", "v1", "k1"]
    assert parallel == sequential


def test_parallel_hybrid_raises_bm25_errors(monkeypatch, hybrid) -> None:
    monkeypatch.setattr(settings, "retrieval_parallel_enabled", True)

    with pytest.raises(RuntimeError, match="bm25 hỏng"):
        _retriever(None, keyword=FailingKeyword()).retrieve("học phí")


class EchoRewriter(VietnameseQueryRewriter):
    def rewrite(self, question, history=None, budget=None, correction=None) -> str:
        return question


class FixedMultiQueryGenerator:
    def __init__(self, queries: list[str]) -> None:
        self.queries = queries

    def generate(self, query, budget=None) -> list[str]:
        return list(self.queries)


class FixedDecomposer:
    def __init__(self, sub_queries: list[str]) -> None:
        self.sub_queries = sub_queries

    def decompose(self, query: str, budget=None):
        from app.generation.query_decomposer import QueryDecompositionResult

        return QueryDecompositionResult(sub_queries=self.sub_queries, decomposed=True, reason="decomposed")


class BarrierRetriever:
    """Mỗi truy vấn một đoạn riêng; truy vấn đầu xong **sau cùng** để lộ lỗi trộn sai thứ tự."""

    def __init__(self, queries: list[str], barrier: threading.Barrier | None) -> None:
        self.queries = queries
        self.barrier = barrier

    def retrieve(self, question, top_k=4, dataset_ids=None, **options):
        if self.barrier is not None:
            self.barrier.wait()
            if question == self.queries[0]:
                time.sleep(0.05)
        position = self.queries.index(question)
        return [_chunk(f"{position}-{rank}", score=1.0 - rank / 10) for rank in range(top_k)]


QUERIES = ["học phí K20", "mức học phí", "đóng học phí"]


def _quiet(monkeypatch) -> None:
    monkeypatch.setattr(settings, "guardrail_scope_enabled", False)
    monkeypatch.setattr(settings, "query_correction_enabled", False)
    monkeypatch.setattr(settings, "reranker_enabled", False)


def _context_ids(chain: RagChain) -> list[str]:
    result = chain.retrieve_context("học phí", top_k=4)
    return [context["chunk_id"] for context in result["contexts"]]


def test_multi_query_variants_retrieve_concurrently_in_query_order(monkeypatch) -> None:
    _quiet(monkeypatch)
    monkeypatch.setattr(settings, "query_decomposition_enabled", False)

    def chain(barrier):
        return RagChain(
            retriever_=BarrierRetriever(QUERIES, barrier),
            query_rewriter=EchoRewriter(),
            multi_query_generator=FixedMultiQueryGenerator(QUERIES),
            reranker=None,
        )

    monkeypatch.setattr(settings, "retrieval_parallel_enabled", True)
    parallel = _context_ids(chain(threading.Barrier(len(QUERIES), timeout=BARRIER_TIMEOUT)))
    monkeypatch.setattr(settings, "retrieval_parallel_enabled", False)
    sequential = _context_ids(chain(None))

    assert parallel == sequential


def test_decomposed_intents_retrieve_concurrently_in_query_order(monkeypatch) -> None:
    _quiet(monkeypatch)
    monkeypatch.setattr(settings, "query_decomposition_enabled", True)

    def chain(barrier):
        return RagChain(
            retriever_=BarrierRetriever(QUERIES, barrier),
            query_rewriter=EchoRewriter(),
            reranker=None,
            query_decomposer=FixedDecomposer(QUERIES),
        )

    monkeypatch.setattr(settings, "retrieval_parallel_enabled", True)
    parallel = _context_ids(chain(threading.Barrier(len(QUERIES), timeout=BARRIER_TIMEOUT)))
    monkeypatch.setattr(settings, "retrieval_parallel_enabled", False)
    sequential = _context_ids(chain(None))

    # Round-robin theo thứ tự ý: ý đầu (xong sau cùng) vẫn đứng đầu.
    assert parallel[0].startswith("0-")
    assert parallel == sequential
