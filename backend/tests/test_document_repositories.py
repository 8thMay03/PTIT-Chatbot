from dataclasses import replace

from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session

from app.db.models import Base, Chunk, Conversation, Dataset, Document, MessageSource
from app.db.repositories import (
    ChunkRecord,
    DocumentRecord,
    add_message,
    add_message_sources,
    delete_document,
    get_edited_markdown,
    list_documents,
    replace_document_chunks,
    save_parsed_document,
    serialize_document,
)


def _session() -> Session:
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    session = Session(engine)
    session.add(Dataset(id="ds-test", name="Test"))
    session.flush()
    return session


def _document(doc_id: str = "doc-1", title: str = "Handbook") -> tuple[DocumentRecord, list[ChunkRecord]]:
    record = DocumentRecord(
        id=doc_id,
        dataset_id="ds-test",
        source_path="data/handbook.md",
        title=title,
        file_type="md",
        content_hash="abc",
        metadata={"size_bytes": 12},
        parsed_text="# Handbook\nNội dung tài liệu",
    )
    chunks = [
        ChunkRecord(
            id=f"{doc_id}-chunk-0",
            document_id=doc_id,
            chunk_index=0,
            text="Nội dung tài liệu",
            vector_id=f"{doc_id}-chunk-0",
            token_count=3,
        )
    ]
    return record, chunks


def _index(session: Session, record: DocumentRecord, chunks: list[ChunkRecord]) -> Document:
    document = save_parsed_document(session, record)
    replace_document_chunks(session, document, chunks)
    session.commit()
    return document


def test_save_parsed_document_stores_text_without_chunks() -> None:
    session = _session()
    record, _chunks = _document()

    document = save_parsed_document(session, record)
    session.commit()

    assert document.status == "needs_review"
    assert document.parsed_text == record.parsed_text
    assert document.parsed_at is not None
    assert list_documents(session)[0][1] == 0


def test_replace_document_chunks_activates_and_replaces() -> None:
    session = _session()
    record, chunks = _document()
    document = _index(session, record, chunks)
    assert document.status == "active"

    updated_chunks = [
        ChunkRecord(id="doc-1-chunk-0", document_id="doc-1", chunk_index=0, text="Nội dung mới", vector_id="doc-1-chunk-0"),
        ChunkRecord(id="doc-1-chunk-1", document_id="doc-1", chunk_index=1, text="Đoạn thứ hai", vector_id="doc-1-chunk-1"),
    ]
    replace_document_chunks(session, document, updated_chunks)
    session.commit()

    documents = list_documents(session)
    assert len(documents) == 1
    assert documents[0][0].id == "doc-1"
    assert documents[0][1] == 2
    assert session.get(Chunk, "doc-1-chunk-1").text == "Đoạn thứ hai"


def test_reparse_keeps_chunks_and_status_follows_content() -> None:
    session = _session()
    record, chunks = _document()
    _index(session, record, chunks)

    # Same text again: the chunks still match it.
    same = save_parsed_document(session, record)
    session.commit()
    assert same.status == "active"

    changed = save_parsed_document(session, replace(record, content_hash="def", parsed_text="# Mới"))
    session.commit()
    assert changed.status == "needs_review"
    assert changed.parsed_text == "# Mới"
    # Old chunks keep serving retrieval until the chunk step replaces them.
    assert session.get(Chunk, "doc-1-chunk-0") is not None

    # Back to the indexed text is still "needs_review": the chunks were not rebuilt in between.
    restored = save_parsed_document(session, record)
    session.commit()
    assert restored.status == "needs_review"


def test_edited_markdown_and_serialized_flag() -> None:
    session = _session()
    record, _chunks = _document()
    save_parsed_document(session, record)
    edited, _ = _document("doc-2")
    edited = replace(
        edited,
        source_path="data/edited.md",
        metadata={"markdown_edited": True},
        parsed_text="# Sửa tay",
    )
    document = save_parsed_document(session, edited)
    session.commit()

    assert get_edited_markdown(session) == {"data/edited.md": "# Sửa tay"}
    assert serialize_document(document, 0)["markdown_edited"] is True
    assert serialize_document(session.get(Document, "doc-1"), 0)["markdown_edited"] is False


def test_delete_document_removes_chunks() -> None:
    session = _session()
    record, chunks = _document()
    _index(session, record, chunks)

    deleted = delete_document(session, "doc-1")
    session.commit()

    assert deleted is not None
    assert session.get(Document, "doc-1") is None
    assert session.scalars(select(Chunk)).all() == []


def test_inactive_document_statuses_are_not_overwritten_on_reparse_or_rechunk() -> None:
    session = _session()
    for doc_id, inactive_status in (("doc-sup", "superseded"), ("doc-del", "deleted")):
        record, chunks = _document(doc_id)
        record = replace(record, source_path=f"data/{doc_id}.md")
        doc = _index(session, record, chunks)
        doc.status = inactive_status
        session.commit()

        reparsed = save_parsed_document(
            session, replace(record, content_hash=f"changed-{doc_id}", parsed_text="# Sửa lại")
        )
        session.commit()
        assert reparsed.status == inactive_status

        replace_document_chunks(session, reparsed, chunks)
        session.commit()
        assert session.get(Document, doc_id).status == inactive_status


def test_add_message_sources_shares_citation_no_for_same_section() -> None:
    session = _session()
    record, _ = _document("doc-cit")
    chunks = [
        ChunkRecord(id="c-d5-1", document_id="doc-cit", chunk_index=0, text="Điều 5 phần 1", vector_id="v1"),
        ChunkRecord(id="c-d5-2", document_id="doc-cit", chunk_index=1, text="Điều 5 phần 2", vector_id="v2"),
        ChunkRecord(id="c-d7", document_id="doc-cit", chunk_index=2, text="Điều 7 nội dung", vector_id="v3"),
    ]
    _index(session, record, chunks)
    conv = Conversation(id="conv-cit", user_id=None, title="Test")
    session.add(conv)
    session.flush()
    msg = add_message(session, conv.id, "assistant", "Xem [1] và [2].")
    contexts = [
        {
            "chunk_id": "c-d5-1",
            "source_name": "qc.md",
            "heading": "Điều 5. Đăng ký",
            "section_path": "Điều 5. Đăng ký",
            "legal_article": "Điều 5. Đăng ký",
            "legal_clauses": ["1"],
            "text": "Điều 5 phần 1",
            "score": 0.9,
        },
        {
            "chunk_id": "c-d5-2",
            "source_name": "qc.md",
            "heading": "Điều 5. Đăng ký",
            "section_path": "Điều 5. Đăng ký",
            "legal_article": "Điều 5. Đăng ký",
            "legal_clauses": ["1"],
            "text": "Điều 5 phần 2",
            "score": 0.85,
        },
        {
            "chunk_id": "c-d7",
            "source_name": "qc.md",
            "heading": "Điều 7. Nghỉ học",
            "section_path": "Điều 7. Nghỉ học",
            "legal_article": "Điều 7. Nghỉ học",
            "legal_clauses": [],
            "text": "Điều 7 nội dung",
            "score": 0.8,
        },
    ]
    add_message_sources(session, msg.id, contexts)
    session.commit()

    rows = list(
        session.scalars(
            select(MessageSource)
            .where(MessageSource.message_id == msg.id)
            .order_by(MessageSource.score.desc())
        )
    )
    assert [row.citation_no for row in rows] == [1, 1, 2]
