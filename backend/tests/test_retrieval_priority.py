"""Thứ tự ưu tiên đoạn: văn bản chính thức là khóa phụ, đối tượng áp dụng là khóa chính."""

from __future__ import annotations

from datetime import date

import pytest

from app.core.config import settings
from app.retrieval.audience import prioritize
from app.retrieval.priority import official_loader, order_contexts


def _chunk(chunk_id: str, **extra) -> dict:
    return {"chunk_id": chunk_id, "document_id": extra.pop("document_id", f"doc-{chunk_id}"), **extra}


def ids(contexts: list[dict]) -> list[str]:
    return [item["chunk_id"] for item in contexts]


def test_official_chunks_go_before_unofficial_at_equal_relevance() -> None:
    contexts = [_chunk("a", is_official=False), _chunk("b", is_official=True)]

    assert ids(order_contexts(contexts, official=True, audience=False)) == ["b", "a"]


def test_official_sort_is_stable_within_each_group() -> None:
    contexts = [
        _chunk("u1", is_official=False),
        _chunk("o1", is_official=True),
        _chunk("u2", is_official=False),
        _chunk("o2", is_official=True),
    ]

    assert ids(order_contexts(contexts, official=True, audience=False)) == ["o1", "o2", "u1", "u2"]


def test_missing_official_flag_counts_as_official() -> None:
    """Kho cũ và fake store trong test không có cờ: ưu tiên phải là no-op."""
    contexts = [_chunk("no-flag"), _chunk("official", is_official=True)]

    assert order_contexts(contexts, official=True, audience=False) == contexts


def test_unofficial_chunks_are_never_dropped() -> None:
    contexts = [_chunk("a", is_official=False), _chunk("b", is_official=True)]

    assert set(ids(order_contexts(contexts, official=True, audience=False))) == {"a", "b"}


def test_turning_everything_off_returns_the_same_list() -> None:
    contexts = [_chunk("a", is_official=False), _chunk("b", is_official=True)]

    assert order_contexts(contexts, official=False, audience=False) is contexts


def test_audience_priority_wins_over_official_priority() -> None:
    """Đoạn chính thức nhưng sai khóa phải đứng SAU đoạn không chính thức đúng khóa.

    Đây là ràng buộc cốt lõi: đối tượng áp dụng quyết định quy định có hiệu lực với người hỏi,
    còn "chính thức" chỉ là mức tin cậy của nguồn.
    """
    contexts = [
        _chunk("official-wrong", is_official=True, audience_match="mismatch"),
        _chunk("unofficial-right", is_official=False, audience_match="match"),
    ]

    assert ids(order_contexts(contexts, official=True, audience=True)) == [
        "unofficial-right",
        "official-wrong",
    ]


def test_both_priorities_compose_without_dropping_chunks() -> None:
    contexts = [
        _chunk("unofficial-mismatch", is_official=False, audience_match="mismatch"),
        _chunk("official-mismatch", is_official=True, audience_match="mismatch"),
        _chunk("unofficial-match", is_official=False, audience_match="match"),
        _chunk("official-match", is_official=True, audience_match="match"),
    ]

    ordered = ids(order_contexts(contexts, official=True, audience=True))

    assert len(ordered) == 4
    assert ordered[:2] == ["official-match", "unofficial-match"]
    assert set(ordered[2:]) == {"official-mismatch", "unofficial-mismatch"}


def test_empty_list_is_returned_untouched() -> None:
    assert order_contexts([], official=True, audience=True) == []


def test_official_loader_attaches_flags_from_one_batch_lookup() -> None:
    calls: list[list[str]] = []

    def fetch(document_ids: list[str]) -> dict[str, bool]:
        calls.append(document_ids)
        return {"doc-a": False, "doc-b": True}

    contexts = [_chunk("a", document_id="doc-a"), _chunk("b", document_id="doc-b")]

    official_loader(fetch)(contexts)

    assert calls == [["doc-a", "doc-b"]]
    assert [item["is_official"] for item in contexts] == [False, True]


def test_official_loader_leaves_unknown_documents_unlabelled() -> None:
    contexts = [_chunk("a", document_id="doc-missing")]

    official_loader(lambda ids: {})(contexts)

    assert "is_official" not in contexts[0]


@pytest.mark.parametrize("enabled", [True, False])
def test_audience_prioritize_follows_the_official_flag(monkeypatch, enabled) -> None:
    """`audience.prioritize` là đường duy nhất rag_chain dùng: phải theo cờ cấu hình."""
    monkeypatch.setattr(settings, "official_priority_enabled", enabled)
    # Thứ tự vào cố ý để đoạn không chính thức đứng trước, nên cờ bật/tắt phải đổi kết quả.
    contexts = [
        _chunk("unofficial", is_official=False, audience_match="general"),
        _chunk("official", is_official=True, audience_match="general"),
    ]

    assert ids(prioritize(contexts)) == (["official", "unofficial"] if enabled else ["unofficial", "official"])


def test_audience_prioritize_sinks_mismatch_below_official_groups(monkeypatch) -> None:
    monkeypatch.setattr(settings, "official_priority_enabled", True)
    contexts = [
        _chunk("mismatch", is_official=True, audience_match="mismatch"),
        _chunk("unofficial-general", is_official=False, audience_match="general"),
    ]

    assert ids(prioritize(contexts)) == ["unofficial-general", "mismatch"]


class _StubStore:
    """Vector store giả: trả đúng danh sách đoạn, chỉ cần `session_factory` để gắn cờ chính thức."""

    collection_name = "stub"

    def __init__(self, session_factory, results: list[dict]) -> None:
        self.session_factory = session_factory
        self._results = results

    def search(self, query_embedding, top_k, dataset_ids=None, **kwargs):
        return [dict(item) for item in self._results]

    def reset(self) -> None:
        pass

    def add(self, chunks, embeddings) -> None:
        pass

    def delete(self, ids) -> None:
        pass


def test_retriever_attaches_official_flags_from_the_database(monkeypatch) -> None:
    """Cờ chính thức phải đến được context dict, và đổi thứ tự khi hai đoạn cùng mức liên quan."""
    from sqlalchemy import create_engine
    from sqlalchemy.orm import sessionmaker
    from sqlalchemy.pool import StaticPool

    from app.db.models import Base, Dataset, Document
    from app.retrieval.retriever import Retriever

    engine = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool, future=True
    )
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, autoflush=False, autocommit=False, future=True)
    with factory() as session:
        session.add(Dataset(id="ds", name="Nhom"))
        session.add_all(
            [
                Document(
                    id="doc-unofficial",
                    dataset_id="ds",
                    source_path="data/a.md",
                    title="Thông báo",
                    content_hash="a",
                    is_official=False,
                    issued_date=date(2026, 1, 1),
                ),
                Document(
                    id="doc-official",
                    dataset_id="ds",
                    source_path="data/b.md",
                    title="Quy chế",
                    content_hash="b",
                    is_official=True,
                    issued_date=date(2026, 1, 1),
                ),
            ]
        )
        session.commit()
    results = [
        {"chunk_id": "u", "document_id": "doc-unofficial", "chunk_index": 0, "text": "thông báo"},
        {"chunk_id": "o", "document_id": "doc-official", "chunk_index": 1, "text": "quy chế"},
    ]
    monkeypatch.setattr(settings, "retrieval_mode", "vector")
    monkeypatch.setattr(settings, "official_priority_enabled", True)
    retriever = Retriever(vector_store=_StubStore(factory, results), keyword_search=None)

    contexts = retriever.retrieve("học phí", top_k=2)

    assert [item["chunk_id"] for item in contexts] == ["o", "u"]
    assert [item["is_official"] for item in contexts] == [True, False]


def test_retriever_keeps_order_when_the_flag_is_off(monkeypatch) -> None:
    from sqlalchemy import create_engine
    from sqlalchemy.orm import sessionmaker
    from sqlalchemy.pool import StaticPool

    from app.db.models import Base, Dataset, Document
    from app.retrieval.retriever import Retriever

    engine = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool, future=True
    )
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, autoflush=False, autocommit=False, future=True)
    with factory() as session:
        session.add(Dataset(id="ds", name="Nhom"))
        session.add_all(
            [
                Document(
                    id="doc-unofficial",
                    dataset_id="ds",
                    source_path="data/a.md",
                    title="Thông báo",
                    content_hash="a",
                    is_official=False,
                    issued_date=date(2026, 1, 1),
                ),
                Document(
                    id="doc-official",
                    dataset_id="ds",
                    source_path="data/b.md",
                    title="Quy chế",
                    content_hash="b",
                    is_official=True,
                    issued_date=date(2026, 1, 1),
                ),
            ]
        )
        session.commit()
    results = [
        {"chunk_id": "u", "document_id": "doc-unofficial", "chunk_index": 0, "text": "thông báo"},
        {"chunk_id": "o", "document_id": "doc-official", "chunk_index": 1, "text": "quy chế"},
    ]
    monkeypatch.setattr(settings, "retrieval_mode", "vector")
    monkeypatch.setattr(settings, "official_priority_enabled", False)
    retriever = Retriever(vector_store=_StubStore(factory, results), keyword_search=None)

    assert [item["chunk_id"] for item in retriever.retrieve("học phí", top_k=2)] == ["u", "o"]
