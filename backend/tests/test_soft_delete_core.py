"""Xóa mềm tài liệu (ADR 0001): đoạn của tài liệu ``deleted`` không được dùng trả lời câu mới.

Chỉ kiểm hành vi nhìn thấy từ bên ngoài: kết quả truy xuất và ràng buộc lược đồ. Không kiểm
chi tiết truy vấn hay danh sách trạng thái nội bộ.
"""

from __future__ import annotations

from datetime import date

from sqlalchemy import create_engine, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.db.models import Base, Chunk, Dataset, Document
from app.db.repositories import (
    ChunkRecord,
    DocumentRecord,
    replace_document_chunks,
    save_parsed_document,
)
from app.embeddings.models import HashEmbeddingModel
from app.retrieval.bm25 import BM25Search, invalidate_bm25_cache
from app.retrieval.validity import INACTIVE_DOCUMENT_STATUSES, is_document_valid
from app.vectordb.pgvector_store import PgVectorStore

DOC_ID = "doc-xoa-mem"
DELETED_TEXT = "học bổng khuyến khích học tập mức cao"
OTHER_TEXT = "thư viện mở cửa buổi sáng"
GROUP_ID = "ds-a1"


def test_deleted_is_an_inactive_status_and_validity_follows() -> None:
    """`deleted` phải nằm trong danh sách trạng thái không còn hiệu lực (dòng lõi của ADR 0001)."""
    assert set(INACTIVE_DOCUMENT_STATUSES) == {"superseded", "deleted"}
    assert not is_document_valid("deleted", None)
    assert is_document_valid("active", None)


def test_supersedes_index_excludes_deleted_replacements() -> None:
    """Bản thay đã xóa mềm không chiếm suất của chỉ mục duy nhất `supersedes_id` (migration 0016)."""
    index = next(item for item in Document.__table__.indexes if item.name == "uq_documents_supersedes")
    assert str(index.dialect_options["postgresql"]["where"]) == "supersedes_id IS NOT NULL AND status <> 'deleted'"


def _factory():
    engine = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool, future=True
    )
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, autoflush=False, autocommit=False, future=True)
    with factory() as session:
        session.add(Dataset(id=GROUP_ID, name="A1"))
        session.commit()
    return factory


def _seed(factory) -> PgVectorStore:
    embedding = HashEmbeddingModel()
    # BM25 cho IDF > 0 cần đủ tài liệu đang hiệu lực sau khi xóa mềm (N=2 cho IDF = 0).
    docs = [
        (DOC_ID, DELETED_TEXT),
        ("doc-khac", OTHER_TEXT),
        ("doc-thu-ba", "quy chế đào tạo tín chỉ"),
        ("doc-thu-tu", "ký túc xá nội trú sinh viên"),
    ]
    with factory() as session:
        for doc_id, text in docs:
            stored = save_parsed_document(
                session,
                DocumentRecord(
                    id=doc_id,
                    dataset_id=GROUP_ID,
                    source_path=f"data/{doc_id}.md",
                    title=doc_id,
                    file_type="md",
                    content_hash=f"h-{doc_id}",
                    metadata={"size_bytes": len(text)},
                    parsed_text=text,
                ),
            )
            replace_document_chunks(
                session,
                stored,
                [
                    ChunkRecord(
                        id=f"{doc_id}::0",
                        document_id=doc_id,
                        chunk_index=0,
                        text=text,
                        vector_id=f"{doc_id}::0",
                        search_text=text,
                        metadata={
                            "source": f"data/{doc_id}.md",
                            "source_name": f"{doc_id}.md",
                            "document_id": doc_id,
                        },
                    )
                ],
            )
        session.commit()
        payloads = [
            {"id": chunk.id, "text": chunk.text, "search_text": chunk.search_text, "metadata": chunk.chunk_metadata}
            for chunk in session.scalars(select(Chunk))
        ]
    store = PgVectorStore(session_factory=factory)
    store.add(payloads, embedding.embed([payload["search_text"] for payload in payloads]))
    invalidate_bm25_cache()
    return store


def _set_status(factory, status: str) -> None:
    """Đổi trạng thái như đường xóa mềm của admin: chỉ ghi DB, KHÔNG hủy chỉ mục BM25.

    Test cố ý không hủy chỉ mục: QT3 đòi tài liệu đã xóa không bao giờ được trả lời câu mới,
    kể cả trước lần dựng lại chỉ mục kế tiếp.
    """
    with factory() as session:
        document = session.get(Document, DOC_ID)
        document.status = status
        session.commit()


def test_deleted_document_is_not_retrieved_by_bm25(monkeypatch) -> None:
    factory = _factory()
    _seed(factory)
    import app.retrieval.bm25 as bm25_module

    monkeypatch.setattr(bm25_module, "SessionLocal", factory)
    search = BM25Search()

    assert any(result["document_id"] == DOC_ID for result in search.search("học bổng", top_k=5))

    _set_status(factory, "deleted")

    assert not any(result["document_id"] == DOC_ID for result in search.search("học bổng", top_k=5))
    # Đoạn của tài liệu còn lại vẫn truy xuất được.
    assert any(result["document_id"] == "doc-khac" for result in search.search("thư viện", top_k=5))


def test_deleted_document_comes_back_when_status_is_restored() -> None:
    factory = _factory()
    store = _seed(factory)
    embedding = HashEmbeddingModel()
    query = embedding.embed(["học bổng"])[0]

    assert any(result["document_id"] == DOC_ID for result in store.search(query, top_k=5))

    _set_status(factory, "deleted")
    assert not any(result["document_id"] == DOC_ID for result in store.search(query, top_k=5))

    _set_status(factory, "active")
    assert any(result["document_id"] == DOC_ID for result in store.search(query, top_k=5))


def test_two_deleted_replacements_share_a_superseded_document() -> None:
    """Ràng buộc duy nhất của ``supersedes_id`` bỏ qua bản thay đã xóa mềm."""
    factory = _factory()
    with factory() as session:
        original = save_parsed_document(
            session,
            DocumentRecord(
                id="doc-cu",
                dataset_id=GROUP_ID,
                source_path="data/doc-cu.md",
                title="Bản cũ",
                file_type="md",
                content_hash="h-cu",
                metadata={"size_bytes": 1},
                parsed_text="nội dung cũ",
            ),
        )
        session.commit()
        for index, status in enumerate(("deleted", "deleted")):
            replacement = Document(
                id=f"doc-thay-{index}",
                dataset_id=GROUP_ID,
                source_path=f"data/doc-thay-{index}.md",
                title=f"Bản thay {index}",
                file_type="md",
                content_hash=f"h-thay-{index}",
                status=status,
                supersedes_id=original.id,
                issued_date=date(2026, 1, 1),
            )
            session.add(replacement)
        session.commit()


def test_active_replacement_still_cannot_duplicate() -> None:
    """Chỉ bản thay đã xóa mềm mới được trùng; bản thay đang hiệu lực vẫn duy nhất."""
    factory = _factory()
    with factory() as session:
        original = save_parsed_document(
            session,
            DocumentRecord(
                id="doc-cu-2",
                dataset_id=GROUP_ID,
                source_path="data/doc-cu-2.md",
                title="Bản cũ 2",
                file_type="md",
                content_hash="h-cu-2",
                metadata={"size_bytes": 1},
                parsed_text="nội dung cũ 2",
            ),
        )
        session.commit()
        for index in range(2):
            session.add(
                Document(
                    id=f"doc-hieu-luc-{index}",
                    dataset_id=GROUP_ID,
                    source_path=f"data/doc-hieu-luc-{index}.md",
                    title=f"Bản thay hiệu lực {index}",
                    file_type="md",
                    content_hash=f"h-hieu-luc-{index}",
                    status="active",
                    supersedes_id=original.id,
                    issued_date=date(2026, 1, 1),
                )
            )
            try:
                session.commit()
            except IntegrityError:
                session.rollback()
                return
    raise AssertionError("Hai bản thay đang hiệu lực cùng supersedes_id phải bị từ chối")
