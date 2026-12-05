from sqlalchemy import create_engine, select, update
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.db.models import Base, Chunk, Dataset, Document
from app.db.repositories import _chunk_model
from app.embeddings.models import HashEmbeddingModel
from app.ingestion.pipeline import _chunk_records
from scripts import backfill_chunks

TEXT = "# QUY CHẾ\n\n" + "\n\n".join(
    f"## Điều {n}. Nội dung {n}\n\n"
    + " ".join(f"Khoản {i}. Sinh viên thực hiện nghĩa vụ số {i} của điều {n} theo quy định." for i in range(6))
    for n in range(1, 5)
)


def _factory():
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool, future=True)
    Base.metadata.create_all(engine)
    return sessionmaker(bind=engine, autoflush=False, autocommit=False, future=True)


def _legacy_document(session, doc_id: str, status: str = "active", text: str | None = TEXT, chunks: bool = True) -> None:
    """Tài liệu chia đoạn trước khi có bộ fixed: chỉ bộ legal, offset/section_path NULL, đã có vector."""
    session.add(
        Document(id=doc_id, dataset_id="ds", source_path=f"data/{doc_id}.md", content_hash=doc_id, status=status, parsed_text=text)
    )
    if not chunks:
        return
    records, _payload = _chunk_records(doc_id, f"data/{doc_id}.md", doc_id, TEXT)
    for record in records:
        row = _chunk_model(record)
        row.start_offset = row.end_offset = row.section_path = None
        row.embedding = [0.5] * 8
        row.embedding_signature = "sig-cu"
        session.add(row)


def _seed():
    factory = _factory()
    with factory() as session:
        session.add(Dataset(id="ds", name="DS"))
        session.flush()
        _legacy_document(session, "active-doc")
        _legacy_document(session, "review-doc", status="needs_review")
        _legacy_document(session, "old-doc", status="superseded")
        _legacy_document(session, "processing-doc", status="processing", text=None, chunks=False)
        session.commit()
    return factory


def _snapshot(factory):
    with factory() as session:
        return {
            row.id: (row.chunk_strategy, row.start_offset, row.end_offset, row.section_path, row.embedding_signature, list(row.embedding))
            for row in session.scalars(select(Chunk))
        }


def test_dry_run_reports_without_writing(capsys) -> None:
    factory = _seed()
    before = _snapshot(factory)

    assert backfill_chunks.main([], session_factory=factory, embedding_model=HashEmbeddingModel()) == 0

    assert _snapshot(factory) == before
    output = capsys.readouterr().out
    assert "Dry-run" in output
    assert "Bỏ qua 1 tài liệu: needs_review" in output
    assert "Bỏ qua 1 tài liệu: superseded" in output
    assert "Bỏ qua 1 tài liệu: processing" in output


def test_apply_fills_legal_offsets_and_creates_fixed_set_only_for_active_documents() -> None:
    factory = _seed()
    before = _snapshot(factory)

    assert backfill_chunks.main(["--apply"], session_factory=factory, embedding_model=HashEmbeddingModel()) == 0

    after = _snapshot(factory)
    with factory() as session:
        rows = session.scalars(select(Chunk).where(Chunk.document_id == "active-doc")).all()
        others = session.scalars(select(Chunk).where(Chunk.document_id != "active-doc")).all()
    legal = [row for row in rows if row.chunk_strategy == "legal"]
    fixed = [row for row in rows if row.chunk_strategy == "fixed"]
    assert legal and fixed
    for row in legal:
        assert 0 <= row.start_offset < row.end_offset <= len(TEXT)
        assert row.section_path == row.chunk_metadata["section_path"]
        # Vector của bộ legal giữ nguyên.
        assert after[row.id][4:] == before[row.id][4:]
    for row in fixed:
        assert TEXT[row.start_offset : row.end_offset] == row.text
        assert row.embedding is not None
    # Tài liệu không active không bị đụng tới, không có bộ fixed.
    assert all(row.chunk_strategy == "legal" and row.start_offset is None for row in others)


def test_second_run_writes_nothing(capsys) -> None:
    factory = _seed()
    backfill_chunks.main(["--apply"], session_factory=factory, embedding_model=HashEmbeddingModel())
    first = _snapshot(factory)
    capsys.readouterr()

    backfill_chunks.main(["--apply"], session_factory=factory, embedding_model=HashEmbeddingModel())

    assert _snapshot(factory) == first
    assert "0 đoạn cần ghi offset, 0 đoạn fixed." in capsys.readouterr().out


def test_offsets_are_not_written_when_chunk_text_changed_meanwhile() -> None:
    factory = _seed()
    with factory() as session:
        document = session.get(Document, "active-doc")
        legal = session.scalars(
            select(Chunk).where(Chunk.document_id == "active-doc").order_by(Chunk.chunk_index)
        ).all()
        item = backfill_chunks.plan_offsets(document, legal)
        changed_id = legal[0].id
        session.execute(update(Chunk).where(Chunk.id == changed_id).values(text="Nội dung đã chia lại"))
        written = backfill_chunks.apply_offsets(session, item)
        session.commit()
        assert session.get(Chunk, changed_id).start_offset is None
    assert written == len(item.offset_updates) - 1


def test_document_filter_limits_scope() -> None:
    factory = _seed()
    with factory() as session:
        session.add(Document(id="active-2", dataset_id="ds", source_path="data/a2.md", content_hash="a2", status="active", parsed_text=TEXT))
        records, _ = _chunk_records("active-2", "data/a2.md", "a2", TEXT)
        session.add_all(_chunk_model(record) for record in records)
        session.commit()

    backfill_chunks.main(["--apply", "--document-id", "active-2"], session_factory=factory, embedding_model=HashEmbeddingModel())

    with factory() as session:
        fixed_docs = set(session.scalars(select(Chunk.document_id).where(Chunk.chunk_strategy == "fixed")))
    assert fixed_docs == {"active-2"}
