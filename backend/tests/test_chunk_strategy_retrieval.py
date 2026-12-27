"""Truy xuất chỉ dùng bộ đoạn của CHUNK_STRATEGY đang chạy (task 2026-12-05-fixed-chunks-offsets)."""

from types import SimpleNamespace

import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.core import config as config_module
from app.core.config import Settings, settings
from app.db.models import Base, Chunk, Dataset
from app.db.repositories import ChunkRecord, DocumentRecord, replace_document_chunks, save_parsed_document
from app.embeddings.models import HashEmbeddingModel
from app.generation.citations import public_citations
from app.generation.rag_chain import UserContext
from app.retrieval import bm25 as bm25_module
from app.retrieval.bm25 import BM25Search, invalidate_bm25_cache
from app.retrieval.parent_child import collapse_parent_results
from app.vectordb.pgvector_store import PgVectorStore

DATASET_ID = "ds-strategy"
TEXT = (
    "Học phí tín chỉ được thu đầu mỗi học kỳ.\n\nSinh viên đăng ký học phần qua cổng đào tạo."
    "\n\nKý túc xá mở cửa từ sáu giờ sáng."
)


def _factory():
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool, future=True)
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, autoflush=False, autocommit=False, future=True)
    with factory() as session:
        session.add(Dataset(id=DATASET_ID, name="Strategy"))
        session.commit()
    return factory


def _record(doc_id: str, strategy: str, index: int, text: str, start: int) -> ChunkRecord:
    prefix = "fixed" if strategy == "fixed" else "chunk"
    chunk_id = f"{doc_id}::{prefix}-{index}"
    return ChunkRecord(
        id=chunk_id,
        document_id=doc_id,
        chunk_index=index,
        text=text,
        vector_id=chunk_id,
        search_text=text,
        metadata={"source_name": f"{doc_id}.md", "document_id": doc_id, "chunk_id": chunk_id},
        chunk_strategy=strategy,
        start_offset=start,
        end_offset=start + len(text),
    )


def _seed(factory) -> PgVectorStore:
    """Một tài liệu có cả hai bộ đoạn với nội dung giống nhau (chỉ khác chiến lược)."""
    parts = TEXT.split("\n\n")
    starts = [TEXT.index(part) for part in parts]
    with factory() as session:
        record = DocumentRecord(
            id="doc", dataset_id=DATASET_ID, source_path="data/doc.md", title="doc", file_type="md",
            content_hash="h", metadata={}, parsed_text=TEXT,
        )
        stored = save_parsed_document(session, record)
        chunks = [_record("doc", strategy, i, part, starts[i]) for strategy in ("legal", "fixed") for i, part in enumerate(parts)]
        replace_document_chunks(session, stored, chunks)
        session.commit()
        rows = list(session.scalars(select(Chunk)))
        payloads = [{"id": row.id} for row in rows]
        texts = [row.text for row in rows]
    store = PgVectorStore(session_factory=factory)
    store.add(payloads, HashEmbeddingModel().embed(texts))
    invalidate_bm25_cache()
    return store


@pytest.mark.parametrize("strategy", ["legal", "fixed"])
@pytest.mark.parametrize("dataset_ids", [None, [DATASET_ID]])
def test_vector_search_only_returns_current_strategy(monkeypatch, strategy, dataset_ids) -> None:
    factory = _factory()
    store = _seed(factory)
    monkeypatch.setattr(settings, "chunk_strategy", strategy)
    query = HashEmbeddingModel().embed(["Học phí tín chỉ"])[0]

    results = store.search(query, top_k=10, dataset_ids=dataset_ids)

    assert len(results) == 3
    assert {result["chunk_strategy"] for result in results} == {strategy}
    for result in results:
        assert TEXT[result["start_offset"] : result["end_offset"]] == result["text"]


def test_bm25_rebuilds_when_strategy_changes_without_invalidation(monkeypatch) -> None:
    factory = _factory()
    _seed(factory)
    monkeypatch.setattr(bm25_module, "SessionLocal", factory)
    monkeypatch.setattr(settings, "chunk_strategy", "legal")
    search = BM25Search()

    legal = search.search("học phí tín chỉ", top_k=5)
    monkeypatch.setattr(settings, "chunk_strategy", "fixed")
    fixed = search.search("học phí tín chỉ", top_k=5)

    assert legal and all("::chunk-" in item["chunk_id"] for item in legal)
    assert fixed and all("::fixed-" in item["chunk_id"] for item in fixed)
    assert all(item["chunk_strategy"] == "fixed" and item["start_offset"] == 0 for item in fixed[:1])


def test_vector_and_bm25_search_use_legal_set_while_fixed_chunks_disabled(monkeypatch) -> None:
    factory = _factory()
    store = _seed(factory)
    monkeypatch.setattr(bm25_module, "SessionLocal", factory)
    monkeypatch.setattr(settings, "fixed_chunks_enabled", False)
    monkeypatch.setattr(settings, "chunk_strategy", "legal")

    with pytest.raises(config_module.ConfigValidationError):
        config_module.update_runtime_config({"experiment": {"chunk_strategy": "fixed"}})

    vector = store.search(HashEmbeddingModel().embed(["Học phí tín chỉ"])[0], top_k=10)
    keyword = BM25Search().search("học phí tín chỉ", top_k=5)
    assert {item["chunk_strategy"] for item in vector + keyword} == {"legal"}


def test_changing_strategy_in_runtime_config_invalidates_bm25(monkeypatch) -> None:
    monkeypatch.setattr(settings, "fixed_chunks_enabled", True)
    monkeypatch.setattr(settings, "chunk_strategy", "legal")
    before = bm25_module._cache_generation

    config_module.update_runtime_config({"experiment": {"chunk_strategy": "fixed"}})

    assert settings.chunk_strategy == "fixed"
    assert bm25_module._cache_generation > before
    unchanged = bm25_module._cache_generation
    config_module.update_runtime_config({"experiment": {"chunk_strategy": "fixed"}})
    assert bm25_module._cache_generation == unchanged


def test_reset_runtime_config_invalidates_bm25() -> None:
    snapshot = {name: getattr(settings, name) for name in Settings.model_fields}
    before = bm25_module._cache_generation
    try:
        config_module.reset_runtime_config()
        assert bm25_module._cache_generation > before
    finally:
        for name, value in snapshot.items():
            setattr(settings, name, value)


def test_collapse_parent_results_keeps_offsets_of_best_child() -> None:
    base = {"parent_id": "p", "parent_text": "cha", "document_id": "doc", "chunk_strategy": "legal"}
    results = [
        {**base, "chunk_id": "c1", "text": "con 1", "score": 0.4, "start_offset": 10, "end_offset": 20},
        {**base, "chunk_id": "c2", "text": "con 2", "score": 0.9, "start_offset": 30, "end_offset": 45},
    ]

    (item,) = collapse_parent_results(results, top_k=5)

    assert item["evidence_text"] == "con 2"
    assert (item["start_offset"], item["end_offset"]) == (30, 45)


def test_fixed_chunks_of_one_document_are_separate_citations() -> None:
    contexts = [
        {"chunk_id": f"doc::fixed-{i}", "document_id": "doc", "source_name": "doc.md", "heading": "", "section_path": "", "text": f"Nội dung đoạn {i} về học phí."}
        for i in range(3)
    ]

    citations = public_citations(contexts)

    assert [citation["chunk_id"] for citation in citations] == ["doc::fixed-0", "doc::fixed-1", "doc::fixed-2"]


def test_legal_chunks_of_one_section_still_share_a_citation() -> None:
    contexts = [
        {"chunk_id": f"doc::chunk-{i}", "document_id": "doc", "source_name": "doc.md", "heading": "Điều 5", "section_path": "Quy chế > Điều 5", "text": "Nội dung."}
        for i in range(2)
    ]

    assert len(public_citations(contexts)) == 1


@pytest.mark.parametrize(("strategy", "expected"), [("legal", True), ("fixed", False)])
def test_answer_cache_is_bypassed_for_fixed_strategy(monkeypatch, strategy, expected) -> None:
    from app.api.routes import _ChatTurn

    monkeypatch.setattr(settings, "cache_enabled", True)
    monkeypatch.setattr(settings, "chunk_strategy", strategy)
    turn = SimpleNamespace(history=[], user_context=UserContext(cohort="D26", major="CN"))

    assert _ChatTurn.cacheable.fget(turn) is expected
