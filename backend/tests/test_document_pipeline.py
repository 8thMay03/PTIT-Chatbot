import shutil
from pathlib import Path

import pytest
from sqlalchemy import create_engine, event, select
from sqlalchemy.orm import Session, sessionmaker, undefer
from sqlalchemy.pool import StaticPool

import app.parsers as parsers
from app.core.config import settings
from app.db.models import Base, Chunk, Dataset, Document
from app.embeddings.models import HashEmbeddingModel
from app.ingestion import uploads
from app.ingestion.pipeline import DocumentStateError, IngestionPipeline, _chunk_records
from app.ingestion.uploads import read_preview
from app.parsers import DocumentParseError, build_registry, docling, llamaparse


class RecordingVectorStore:
    collection_name = "test_documents"

    def __init__(self) -> None:
        self.added: list[str] = []
        self.payloads: list[dict] = []
        self.deleted: list[str] = []
        self.reset_calls = 0

    def reset(self) -> None:
        self.reset_calls += 1
        self.added.clear()

    def add(self, chunks: list[dict], embeddings: list[list[float]]) -> None:
        self.added.extend(item["id"] for item in chunks)
        self.payloads.extend(chunks)

    def delete(self, ids: list[str]) -> None:
        self.deleted.extend(ids)

    def search(self, query_embedding: list[float], top_k: int, dataset_ids: list[str] | None = None) -> list[dict]:
        return []


DATASET_ID = "ds-test"


def _patch_sessions(monkeypatch, engine) -> None:
    TestSession = sessionmaker(bind=engine, autoflush=False, autocommit=False, future=True)
    monkeypatch.setattr("app.ingestion.pipeline.SessionLocal", TestSession)
    monkeypatch.setattr("app.ingestion.pipeline.init_db", lambda: None)
    monkeypatch.setattr("app.ingestion.pipeline.invalidate_bm25_cache", lambda: None)


def _memory_engine():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
        future=True,
    )

    @event.listens_for(engine, "connect")
    def _fk(dbapi_connection, connection_record) -> None:  # noqa: ARG001
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

    Base.metadata.create_all(engine)
    # Dataset cho FK documents.dataset_id: mọi tài liệu phải thuộc một dataset.
    with sessionmaker(bind=engine)() as session:
        session.add(Dataset(id=DATASET_ID, name="Test"))
        session.commit()
    return engine


def _parse_and_chunk(pipeline: IngestionPipeline, path: Path, **kwargs) -> dict:
    if "document_id" not in kwargs:
        kwargs["dataset_id"] = DATASET_ID
    parsed = pipeline.parse_path(path, **kwargs)
    return pipeline.chunk_document(parsed["id"])


def _dataset_source(filename: str) -> Path:
    """Đường dẫn file nguồn mới sau multi-dataset (DOCUMENTS_PATH/datasets/<id>/)."""
    return settings.documents_path / "datasets" / DATASET_ID / filename


def _upload_and_chunk(pipeline: IngestionPipeline, filename: str, content: bytes, **kwargs) -> dict:
    parsed = pipeline.parse_upload(filename, content, dataset_id=DATASET_ID, **kwargs)
    return pipeline.chunk_document(parsed["id"])


def test_parse_then_chunk_upserts_document_and_vectors(tmp_path: Path, monkeypatch) -> None:
    engine = _memory_engine()
    _patch_sessions(monkeypatch, engine)
    store = RecordingVectorStore()
    pipeline = IngestionPipeline(embedding_model=HashEmbeddingModel(), vector_store=store)
    source = tmp_path / "quy-che.md"
    source.write_text("# Học phí\nSinh viên đóng học phí theo quy định.", encoding="utf-8")

    first = _parse_and_chunk(pipeline, source)
    second = _parse_and_chunk(pipeline, source)

    assert first["title"] == "quy-che"
    assert first["status"] == "active"
    assert first["chunk_count"] >= 1
    assert second["id"] == first["id"]
    assert store.deleted
    with sessionmaker(bind=engine)() as session:
        assert session.get(Document, first["id"]) is not None


def test_delete_ingested_document_removes_db_file_and_vectors(tmp_path: Path, monkeypatch) -> None:
    engine = _memory_engine()
    _patch_sessions(monkeypatch, engine)
    monkeypatch.setattr("app.core.config.settings.documents_path", tmp_path)
    monkeypatch.setattr("app.ingestion.uploads.settings.documents_path", tmp_path)
    monkeypatch.setattr("app.ingestion.uploads.PROJECT_ROOT", tmp_path)
    store = RecordingVectorStore()
    pipeline = IngestionPipeline(embedding_model=HashEmbeddingModel(), vector_store=store)
    source = tmp_path / "faq.md"
    source.write_text("Câu hỏi thường gặp về học phí.", encoding="utf-8")

    item = _parse_and_chunk(pipeline, source)
    result = pipeline.delete_ingested_document(item["id"])

    assert result == {"id": item["id"], "deleted": True}
    assert not source.exists()
    assert store.deleted
    with sessionmaker(bind=engine)() as session:
        assert session.get(Document, item["id"]) is None


def test_delete_ingested_document_blocks_superseded_and_active_parse_job(tmp_path: Path, monkeypatch) -> None:
    from app.ingestion.jobs import parse_jobs
    from app.ingestion.pipeline import DocumentStateError

    engine = _memory_engine()
    _patch_sessions(monkeypatch, engine)
    monkeypatch.setattr("app.core.config.settings.documents_path", tmp_path)
    monkeypatch.setattr("app.ingestion.uploads.settings.documents_path", tmp_path)
    monkeypatch.setattr("app.ingestion.uploads.PROJECT_ROOT", tmp_path)
    pipeline = IngestionPipeline(embedding_model=HashEmbeddingModel(), vector_store=RecordingVectorStore())
    source = tmp_path / "faq.md"
    source.write_text("Nội dung hợp lệ.", encoding="utf-8")
    item = _parse_and_chunk(pipeline, source)

    with sessionmaker(bind=engine)() as session:
        doc = session.get(Document, item["id"])
        doc.status = "superseded"
        session.commit()

    with pytest.raises(DocumentStateError, match="thay thế"):
        pipeline.delete_ingested_document(item["id"])

    with sessionmaker(bind=engine)() as session:
        doc = session.get(Document, item["id"])
        doc.status = "active"
        session.commit()

    monkeypatch.setattr(parse_jobs, "active_for_document", lambda doc_id: object() if doc_id == item["id"] else None)
    with pytest.raises(DocumentStateError, match="trích xuất"):
        pipeline.delete_ingested_document(item["id"])


@pytest.mark.parametrize(
    ("sync_source_path", "explicit_id"),
    [(False, True), (True, True), (True, False)],
)
def test_reparse_moved_document_preserves_identity(
    tmp_path: Path, monkeypatch, sync_source_path: bool, explicit_id: bool
) -> None:
    engine = _memory_engine()
    _patch_sessions(monkeypatch, engine)
    store = RecordingVectorStore()
    pipeline = IngestionPipeline(embedding_model=HashEmbeddingModel(), vector_store=store)
    source = tmp_path / "quy-che.md"
    source.write_text("# Học phí\nNội dung cũ.", encoding="utf-8")
    first = _parse_and_chunk(pipeline, source)
    old_vector_ids = list(store.added)
    with sessionmaker(bind=engine)() as session:
        created_at = session.get(Document, first["id"]).created_at

    moved = tmp_path / "raw" / source.name
    moved.parent.mkdir()
    source.rename(moved)
    moved.write_text("# Học phí\nNội dung mới sau khi chuyển thư mục.", encoding="utf-8")
    if sync_source_path:
        # GET document detail may repair source_path before the user reparses.
        with sessionmaker(bind=engine)() as session:
            session.get(Document, first["id"]).source_path = moved.as_posix()
            session.commit()

    store.added.clear()
    store.payloads.clear()
    kwargs = {"document_id": first["id"]} if explicit_id else {}
    result = _parse_and_chunk(pipeline, moved, **kwargs)

    assert result["id"] == first["id"]
    assert result["source_path"] == moved.as_posix()
    assert set(store.deleted) == set(old_vector_ids)
    # Chunk ID mới dựa trên document_id nên ổn định khi chuyển file (multi-dataset).
    assert set(store.added) == set(old_vector_ids)
    with sessionmaker(bind=engine)() as session:
        documents = session.scalars(select(Document)).all()
        assert len(documents) == 1
        assert documents[0].id == first["id"]
        assert documents[0].created_at == created_at
        assert documents[0].document_metadata["source"] == moved.as_posix()
        chunks = session.scalars(select(Chunk)).all()
        # chunk_count chỉ tính bộ legal; bộ fixed được ghi song song.
        assert len([chunk for chunk in chunks if chunk.chunk_strategy == "legal"]) == result["chunk_count"] > 0
        assert {chunk.vector_id for chunk in chunks} == set(store.added)
        assert all(chunk.document_id == first["id"] for chunk in chunks)
        assert all("Nội dung mới" in chunk.text for chunk in chunks)
        assert all(chunk.chunk_metadata["document_id"] == first["id"] for chunk in chunks)
        assert all(chunk.chunk_metadata["source"] == moved.as_posix() for chunk in chunks)
    assert all(item["metadata"]["document_id"] == first["id"] for item in store.payloads)


@pytest.fixture
def upload_pipeline(tmp_path: Path, monkeypatch):
    engine = _memory_engine()
    _patch_sessions(monkeypatch, engine)
    monkeypatch.setattr(settings, "documents_path", tmp_path / "data")
    monkeypatch.setattr(settings, "converted_documents_path", tmp_path / "cache")
    parsed_paths = []

    def convert(path):
        parsed_paths.append(path)
        return "# Policy\n\n" + path.read_bytes().decode("utf-8", errors="replace")

    monkeypatch.setattr(docling, "convert_with_docling", convert)
    store = RecordingVectorStore()
    pipeline = IngestionPipeline(embedding_model=HashEmbeddingModel(), vector_store=store)
    return pipeline, engine, store, parsed_paths


def _stored_records(engine):
    with sessionmaker(bind=engine)() as session:
        return (
            session.execute(
                select(
                    Document.id,
                    Document.source_path,
                    Document.content_hash,
                    Document.status,
                    Document.parsed_text,
                    Document.document_metadata,
                ).order_by(Document.id)
            ).all(),
            session.execute(
                select(Chunk.id, Chunk.document_id, Chunk.text, Chunk.chunk_metadata).order_by(Chunk.id)
            ).all(),
        )


@pytest.mark.parametrize("replace_existing", [False, True])
@pytest.mark.parametrize("failure", ["conversion", "flush", "publish", "commit"])
def test_failed_upload_preserves_source_and_index(upload_pipeline, monkeypatch, replace_existing, failure):
    pipeline, engine, store, parsed_paths = upload_pipeline
    original = b"%PDF original source"
    if replace_existing:
        _upload_and_chunk(pipeline, "policy.pdf", original)
    source = _dataset_source("policy.pdf")
    before = _stored_records(engine)
    old_vectors = list(store.added)

    def fail(*args, **kwargs):
        if failure == "conversion":
            parsed_paths.append(args[0])
            raise DocumentParseError("injected conversion failure")
        raise RuntimeError("injected failure")

    if failure == "conversion":
        monkeypatch.setattr(docling, "convert_with_docling", fail)
    elif failure == "publish":
        monkeypatch.setattr(uploads, "copy2", fail)
    else:
        class FailingSession(Session):
            def flush(self, *args, **kwargs):
                super().flush(*args, **kwargs)
                if failure == "flush":
                    fail()

            def commit(self):
                fail()

        monkeypatch.setattr("app.ingestion.pipeline.SessionLocal", sessionmaker(bind=engine, class_=FailingSession))

    with pytest.raises(RuntimeError, match="injected"):
        pipeline.parse_upload("policy.pdf", b"%PDF broken replacement", dataset_id=DATASET_ID)

    assert source.exists() is replace_existing
    if replace_existing:
        assert source.read_bytes() == original
    assert _stored_records(engine) == before
    assert store.added == old_vectors
    assert store.deleted == []
    assert store.reset_calls == 0
    # Upload mới nằm trong datasets/default/; thư mục datasets có thể đã tồn tại.
    assert source.exists() is replace_existing
    assert all(not path.exists() for path in parsed_paths if path != source)


@pytest.mark.parametrize(("filename", "signature"), [("policy.pdf", b"%PDF"), ("policy.docx", b"PK\x03\x04")])
def test_upload_replacement_publishes_final_source_and_metadata(upload_pipeline, filename, signature):
    pipeline, engine, store, parsed_paths = upload_pipeline
    source = _dataset_source(filename)
    first = _upload_and_chunk(pipeline, filename, signature + b" original")
    replacement = signature + b" updated content with a different size"

    second = pipeline.parse_upload(filename, replacement, dataset_id=DATASET_ID)
    assert second["status"] == "needs_review"
    # The previous chunks keep serving until the replacement is chunked.
    assert second["chunk_count"] == first["chunk_count"]
    assert store.deleted == []
    second = pipeline.chunk_document(second["id"])

    assert second["id"] == first["id"]
    assert source.read_bytes() == replacement
    assert second["size_bytes"] == len(replacement)
    assert second["source_path"] == source.as_posix()
    assert second["file_name"] == filename
    assert list(source.parent.iterdir()) == [source]
    assert len(parsed_paths) == 2
    assert all(not path.exists() for path in parsed_paths)
    with sessionmaker(bind=engine)() as session:
        document = session.get(Document, first["id"])
        assert document.document_metadata["size_bytes"] == len(replacement)
        assert document.document_metadata["source"] == source.as_posix()
        chunks = session.scalars(select(Chunk)).all()
        assert chunks and all("updated content" in chunk.text for chunk in chunks)
        assert all(chunk.chunk_metadata["source"] == source.as_posix() for chunk in chunks)
    assert store.deleted
    assert all(item["metadata"]["source"] == source.as_posix() for item in store.payloads)


def test_rebuild_parse_failure_preserves_entire_index(upload_pipeline, monkeypatch):
    pipeline, engine, store, _parsed_paths = upload_pipeline
    _upload_and_chunk(pipeline, "broken.pdf", b"%PDF previously valid")
    _upload_and_chunk(pipeline, "ok.md", b"# Original\nOld text")
    before = _stored_records(engine)
    old_vectors = list(store.added)
    _dataset_source("broken.pdf").write_bytes(b"%PDF now broken")
    _dataset_source("ok.md").write_text("# Changed\nNew text", encoding="utf-8")

    def fail(path):
        raise DocumentParseError("conversion unavailable")

    monkeypatch.setattr(docling, "convert_with_docling", fail)
    embedding_calls = []
    monkeypatch.setattr(pipeline.embedding_model, "embed", lambda texts: embedding_calls.append(texts) or [])

    with pytest.raises(DocumentParseError, match="broken.pdf"):
        pipeline.ingest_documents()

    assert _stored_records(engine) == before
    assert store.added == old_vectors
    assert store.deleted == []
    assert store.reset_calls == 0
    assert embedding_calls == []


def test_rebuild_valid_documents_replaces_index(upload_pipeline):
    pipeline, engine, store, _parsed_paths = upload_pipeline
    pipeline.parse_upload("policy.pdf", b"%PDF policy", dataset_id=DATASET_ID)
    pipeline.parse_upload("ok.md", b"# Original\nOld text", dataset_id=DATASET_ID)
    _dataset_source("ok.md").write_text("# Changed\nNew text", encoding="utf-8")

    result = pipeline.ingest_documents()

    assert result["documents"] == 2
    assert result["chunks"] > 0
    assert store.reset_calls == 1
    with sessionmaker(bind=engine)() as session:
        documents = session.scalars(select(Document)).all()
        assert len(documents) == 2
        assert {document.status for document in documents} == {"active"}
        assert all(document.parsed_text and document.parsed_at for document in documents)
        assert any("New text" in chunk.text for chunk in session.scalars(select(Chunk)).all())


def test_upload_parses_with_selected_parser_and_stores_it(upload_pipeline, monkeypatch):
    pipeline, engine, _store, docling_paths = upload_pipeline
    monkeypatch.setattr(settings, "llamaparse_enabled", True)
    monkeypatch.setattr(settings, "llama_cloud_api_key", "llx-test-key")
    monkeypatch.setattr(parsers, "registry", build_registry())
    monkeypatch.setattr(llamaparse, "convert_with_llamaparse", lambda path, **_: "# LlamaParse\n\nNội dung từ LlamaParse")

    pipeline.parse_upload("chosen.pdf", b"%PDF chosen", parser_name="llamaparse", dataset_id=DATASET_ID)

    with sessionmaker(bind=engine)() as session:
        document = session.scalars(select(Document).options(undefer(Document.parsed_text))).one()
    assert document.document_metadata["parser"] == "llamaparse"
    assert "Nội dung từ LlamaParse" in document.parsed_text
    assert docling_paths == []
    with pytest.raises(DocumentParseError, match="không hỗ trợ"):
        pipeline.parse_upload("notes.md", b"# Notes", parser_name="llamaparse", dataset_id=DATASET_ID)

    # A pinned tier is stored with the parser so later reads and bulk re-parses reuse it.
    pipeline.parse_upload("agentic.pdf", b"%PDF agentic", parser_name="llamaparse:agentic", dataset_id=DATASET_ID)
    with sessionmaker(bind=engine)() as session:
        stored = {
            Path(source).name: metadata["parser"]
            for source, metadata in session.execute(select(Document.source_path, Document.document_metadata))
        }
    assert stored["agentic.pdf"] == "llamaparse:agentic"


def test_parser_choice_is_stored_and_kept_by_preview_and_full_reload(upload_pipeline, monkeypatch):
    pipeline, engine, _store, docling_paths = upload_pipeline
    monkeypatch.setattr(settings, "llamaparse_enabled", True)
    monkeypatch.setattr(settings, "llama_cloud_api_key", "llx-test-key")
    monkeypatch.setattr(parsers, "registry", build_registry())
    remote_calls = []

    def convert(path, **_):
        remote_calls.append(path.name)
        return "# LlamaParse\n\nNội dung từ LlamaParse"

    monkeypatch.setattr(llamaparse, "convert_with_llamaparse", convert)
    chosen = pipeline.parse_upload("chosen.pdf", b"%PDF chosen", dataset_id=DATASET_ID)
    pipeline.parse_upload("other.pdf", b"%PDF other", dataset_id=DATASET_ID)
    chosen_path = _dataset_source("chosen.pdf")

    pipeline.parse_path(chosen_path, document_id=chosen["id"], parser_name="llamaparse")

    def stored_parsers():
        with sessionmaker(bind=engine)() as session:
            rows = session.execute(select(Document.source_path, Document.document_metadata)).all()
        return {Path(source).name: metadata["parser"] for source, metadata in rows}

    assert stored_parsers() == {"chosen.pdf": "llamaparse", "other.pdf": "docling"}
    # tmp_path lies outside the project root that resolve_source_path accepts.
    monkeypatch.setattr(uploads, "resolve_source_path", lambda source_path: chosen_path)
    assert "Nội dung từ LlamaParse" in read_preview(chosen["source_path"], parser_name="llamaparse")
    assert "Nội dung từ LlamaParse" not in read_preview(chosen["source_path"])

    pipeline.ingest_documents()

    assert stored_parsers() == {"chosen.pdf": "llamaparse", "other.pdf": "docling"}
    with sessionmaker(bind=engine)() as session:
        texts = {
            Path(chunk.chunk_metadata["source"]).name: chunk.text for chunk in session.scalars(select(Chunk)).all()
        }
    assert "Nội dung từ LlamaParse" in texts["chosen.pdf"]
    assert "Nội dung từ LlamaParse" not in texts["other.pdf"]
    # Reload and preview read the cache: one remote parse, no re-conversion.
    assert remote_calls == ["chosen.pdf"]
    assert [path.name for path in docling_paths] == ["chosen.pdf", "other.pdf"]


def _fail_embedding(texts):
    raise AssertionError("the parse step must not embed")


def _document_row(engine, document_id: str) -> Document:
    with sessionmaker(bind=engine, expire_on_commit=False)() as session:
        return session.get(Document, document_id, options=[undefer(Document.parsed_text)])


def _chunk_texts(engine, document_id: str, strategy: str | None = "legal") -> list[str]:
    """Nội dung đoạn của tài liệu; mặc định bộ legal (khớp chunk_count), ``None`` = cả hai bộ."""
    query = select(Chunk.text).where(Chunk.document_id == document_id)
    if strategy is not None:
        query = query.where(Chunk.chunk_strategy == strategy)
    with sessionmaker(bind=engine)() as session:
        return list(session.scalars(query.order_by(Chunk.chunk_index)))


def test_upload_only_parses_and_waits_for_chunking(upload_pipeline, monkeypatch):
    pipeline, engine, store, _parsed_paths = upload_pipeline
    monkeypatch.setattr(pipeline.embedding_model, "embed", _fail_embedding)

    item = pipeline.parse_upload("policy.md", "# Học phí\nNội dung chờ kiểm tra".encode(), dataset_id=DATASET_ID)

    assert item["status"] == "needs_review"
    assert item["chunk_count"] == 0
    assert item["markdown_edited"] is False
    assert item["parsed_at"] is not None
    assert store.added == []
    document = _document_row(engine, item["id"])
    assert "Nội dung chờ kiểm tra" in document.parsed_text
    assert document.parsed_at is not None
    assert _dataset_source("policy.md").is_file()


def test_parse_staged_upload_publishes_source(upload_pipeline, tmp_path: Path):
    pipeline, engine, _store, _parsed_paths = upload_pipeline
    staged = tmp_path / "staged-policy.md"
    staged.write_text("# Staged\nNội dung đã stage", encoding="utf-8")

    item = pipeline.parse_staged_upload(staged, dataset_id=DATASET_ID, parser_name="text")

    assert item["status"] == "needs_review"
    assert item["file_name"] == "staged-policy.md"
    assert _dataset_source("staged-policy.md").is_file()
    assert "Nội dung đã stage" in _document_row(engine, item["id"]).parsed_text


def test_parse_path_rejects_explicit_missing_document(upload_pipeline, tmp_path: Path):
    pipeline, _engine, _store, _parsed_paths = upload_pipeline
    source = tmp_path / "deleted.md"
    source.write_text("# Đã xóa\nNội dung", encoding="utf-8")

    with pytest.raises(DocumentStateError, match="đã bị xóa"):
        pipeline.parse_path(source, document_id="deleted-document")


def test_reparse_with_same_text_keeps_document_active(upload_pipeline, monkeypatch):
    pipeline, engine, store, _parsed_paths = upload_pipeline
    item = _upload_and_chunk(pipeline, "policy.pdf", b"%PDF stable text")
    monkeypatch.setattr(pipeline.embedding_model, "embed", _fail_embedding)

    reparsed = pipeline.parse_path(_dataset_source("policy.pdf"), document_id=item["id"])

    assert reparsed["status"] == "active"
    assert reparsed["chunk_count"] == item["chunk_count"]


def test_chunk_document_reads_stored_markdown_without_parsing(upload_pipeline, monkeypatch):
    pipeline, engine, store, _parsed_paths = upload_pipeline
    item = pipeline.parse_upload("policy.pdf", b"%PDF stored parser output", dataset_id=DATASET_ID)
    # Chunking must not need the source, the parser cache or a parser at all.
    _dataset_source("policy.pdf").unlink()
    shutil.rmtree(settings.converted_documents_path)

    def fail(*args, **kwargs):
        raise AssertionError("the chunk step must not parse")

    monkeypatch.setattr(docling, "convert_with_docling", fail)
    monkeypatch.setattr("app.ingestion.pipeline.read_document_text", fail)

    result = pipeline.chunk_document(item["id"])

    assert result["status"] == "active"
    assert result["chunk_count"] > 0
    texts = _chunk_texts(engine, item["id"])
    assert len(texts) == result["chunk_count"]
    assert any("stored parser output" in text for text in texts)
    assert len(store.added) == len(_chunk_texts(engine, item["id"], strategy=None))


def test_chunk_document_requires_stored_markdown(upload_pipeline):
    pipeline, engine, _store, _parsed_paths = upload_pipeline
    with sessionmaker(bind=engine)() as session:
        # Indexed before parse results were stored.
        session.add(Document(id="legacy", dataset_id=DATASET_ID, source_path="data/legacy.md", content_hash="h", status="active"))
        session.commit()

    assert pipeline.chunk_document("missing") is None
    assert pipeline.save_markdown("missing", "# Sửa") is None
    with pytest.raises(DocumentStateError, match="chưa có bản parse"):
        pipeline.chunk_document("legacy")
    with pytest.raises(DocumentStateError, match="chưa có bản parse"):
        pipeline.save_markdown("legacy", "# Sửa")


def test_chunk_document_rejects_markdown_changed_while_embedding(upload_pipeline, monkeypatch):
    pipeline, engine, _store, _parsed_paths = upload_pipeline
    item = _upload_and_chunk(pipeline, "policy.md", "# Học phí\nBản đầu".encode())
    pipeline.save_markdown(item["id"], "# Học phí\nBản thứ hai")
    chunks_before = _chunk_texts(engine, item["id"])
    embed = pipeline.embedding_model.embed

    def embed_while_editing(texts):
        pipeline.save_markdown(item["id"], "# Học phí\nSửa trong lúc chia đoạn")
        return embed(texts)

    monkeypatch.setattr(pipeline.embedding_model, "embed", embed_while_editing)

    with pytest.raises(DocumentStateError, match="trong lúc chia đoạn"):
        pipeline.chunk_document(item["id"])

    assert _chunk_texts(engine, item["id"]) == chunks_before
    document = _document_row(engine, item["id"])
    assert document.status == "needs_review"
    assert "Sửa trong lúc chia đoạn" in document.parsed_text


def test_save_markdown_marks_edit_and_chunk_step_uses_it(upload_pipeline, monkeypatch):
    pipeline, engine, _store, _parsed_paths = upload_pipeline
    item = _upload_and_chunk(pipeline, "policy.pdf", b"%PDF parser output")
    document = _document_row(engine, item["id"])

    with pytest.raises(DocumentStateError, match="đã thay đổi"):
        pipeline.save_markdown(item["id"], "# Sửa", base_hash="stale-hash")

    embed = pipeline.embedding_model.embed
    monkeypatch.setattr(pipeline.embedding_model, "embed", _fail_embedding)
    unchanged = pipeline.save_markdown(item["id"], document.parsed_text, base_hash=document.content_hash)
    assert unchanged["status"] == "active"
    assert unchanged["markdown_edited"] is False

    edited = pipeline.save_markdown(
        item["id"], "# Chính sách\n\nNội dung sửa tay", base_hash=document.content_hash
    )
    assert edited["status"] == "needs_review"
    assert edited["markdown_edited"] is True
    assert edited["text"] == "# Chính sách\n\nNội dung sửa tay"
    assert edited["content_hash"] == _document_row(engine, item["id"]).content_hash != document.content_hash
    assert len(_chunk_texts(engine, item["id"])) == item["chunk_count"]

    monkeypatch.setattr(pipeline.embedding_model, "embed", embed)
    chunked = pipeline.chunk_document(item["id"])
    assert chunked["status"] == "active"
    assert chunked["markdown_edited"] is True
    assert all("sửa tay" in text for text in _chunk_texts(engine, item["id"]))


def test_bulk_parse_keeps_manual_edits_but_single_reparse_replaces_them(upload_pipeline):
    pipeline, engine, _store, _parsed_paths = upload_pipeline
    item = _upload_and_chunk(pipeline, "policy.pdf", b"%PDF parser output")
    pipeline.save_markdown(item["id"], "# Chính sách\n\nBản sửa tay")
    chunks_before = _chunk_texts(engine, item["id"])
    _dataset_source("fresh.md").write_text("# Mới\nTài liệu mới thêm", encoding="utf-8")
    # File mới ngoài datasets/<id>/ chưa thuộc dataset nào nên bị bỏ qua.
    (settings.documents_path / "stray.md").write_text("# Lạc\nKhông thuộc dataset", encoding="utf-8")

    assert pipeline.parse_documents() == {"documents": 2}

    document = _document_row(engine, item["id"])
    assert document.parsed_text == "# Chính sách\n\nBản sửa tay"
    assert document.document_metadata["markdown_edited"] is True
    assert _chunk_texts(engine, item["id"]) == chunks_before
    with sessionmaker(bind=engine)() as session:
        fresh = session.scalars(select(Document).where(Document.source_path.like("%fresh.md"))).one()
        assert fresh.status == "needs_review"
        assert fresh.dataset_id == DATASET_ID
        assert session.scalars(select(Document).where(Document.source_path.like("%stray.md"))).first() is None

    pipeline.ingest_documents()

    document = _document_row(engine, item["id"])
    assert document.status == "active"
    assert document.parsed_text == "# Chính sách\n\nBản sửa tay"
    assert document.document_metadata["markdown_edited"] is True
    assert all("Bản sửa tay" in text for text in _chunk_texts(engine, item["id"]))

    reparsed = pipeline.parse_path(_dataset_source("policy.pdf"), document_id=item["id"])

    assert reparsed["markdown_edited"] is False
    assert reparsed["status"] == "needs_review"
    assert "parser output" in _document_row(engine, item["id"]).parsed_text


def test_chunk_documents_rechunks_from_stored_markdown(upload_pipeline, monkeypatch):
    pipeline, engine, store, _parsed_paths = upload_pipeline
    body = "\n\n".join(f"Đoạn {index}: " + "nội dung quy chế học vụ " * 6 for index in range(8))
    first = _upload_and_chunk(pipeline, "a.md", f"# Quy chế\n\n{body}".encode())
    second = pipeline.parse_upload("b.md", "# B\nChưa chia đoạn".encode(), dataset_id=DATASET_ID)
    with sessionmaker(bind=engine)() as session:
        session.add(Document(id="legacy", dataset_id=DATASET_ID, source_path="data/legacy.md", content_hash="h", status="active"))
        session.commit()
    old_vectors = list(store.added)
    _dataset_source("a.md").unlink()
    monkeypatch.setattr(settings, "parent_child_chunking_enabled", False)
    monkeypatch.setattr(settings, "chunk_size", 120)
    monkeypatch.setattr(settings, "chunk_overlap", 0)

    result = pipeline.chunk_documents()

    assert result["documents"] == 2
    assert result["skipped"] == 1
    assert result["chunks"] == len(_chunk_texts(engine, first["id"], strategy=None)) + len(
        _chunk_texts(engine, second["id"], strategy=None)
    )
    assert len(_chunk_texts(engine, first["id"])) > first["chunk_count"]
    assert _document_row(engine, first["id"]).status == "active"
    assert _document_row(engine, second["id"]).status == "active"
    assert _document_row(engine, "legacy").status == "active"
    assert set(store.deleted) == set(old_vectors)
    assert len(store.added) == len(old_vectors) + result["chunks"]


def test_chunk_records_warns_when_tables_are_not_recognized(caplog):
    text = "## Ghi chú\n\n" + "\n".join(f"| mục {index}" for index in range(1, 8))

    with caplog.at_level("WARNING", logger="app.ingestion"):
        _chunk_records("doc1", "data/ghi-chu.md", "Ghi chú", text)

    assert any("không nhận ra bảng nào" in record.message for record in caplog.records)


def test_chunk_records_silent_for_clean_tables(caplog):
    text = "## Điểm\n\n| Môn | Điểm |\n| --- | --- |\n| Toán | 9 |\n| Lý | 8 |\n| Hóa | 7 |\n"

    with caplog.at_level("WARNING", logger="app.ingestion"):
        _chunk_records("doc1", "data/bang-diem.md", "Bảng điểm", text)

    assert not [record for record in caplog.records if record.levelname == "WARNING"]


def test_chunk_records_warns_on_table_coverage_violation(caplog, monkeypatch):
    from app.ingestion import pipeline as pipeline_module
    from app.ingestion.chunker import TableCoverageIssue

    monkeypatch.setattr(
        pipeline_module,
        "find_table_coverage_issues",
        lambda _cleaned, _children: [TableCoverageIssue("missing", -1, "| 1 | x |")],
    )
    text = "## Điểm\n\n| Môn | Điểm |\n| --- | --- |\n| Toán | 9 |\n| Lý | 8 |\n| Hóa | 7 |\n"

    with caplog.at_level("WARNING", logger="app.ingestion"):
        _chunk_records("doc1", "data/bang-diem.md", "Bảng điểm", text)

    assert any("bất biến bảng" in record.message for record in caplog.records)


def test_chunk_records_serialize_table_rows_into_search_text_only():
    from app.ingestion.chunker import split_parent_child

    text = (
        "## Chuẩn đầu ra\n\nBảng chuẩn đầu ra của Học viện.\n\n"
        "|Phẩm chất<br/>(GA)|Chuẩn đầu ra|\n|-|-|\n"
        "|GA1|ULO1.1: Áp dụng kiến thức|\n"
        "||ULO1.2: Phân tích vấn đề|\n"
        "|GA2|ULO2.1: Đạo đức nghề nghiệp|\n"
    )

    records, payload = _chunk_records("doc1", "data/cdr.md", "Chuẩn đầu ra", text)

    children = split_parent_child(
        text,
        parent_size=settings.chunk_size,
        parent_overlap=settings.chunk_overlap,
        child_size=settings.child_chunk_size,
        child_overlap=settings.child_chunk_overlap,
        min_child_size=settings.min_child_chunk_chars,
    )
    assert [record.text for record in records] == [child.text for child in children]
    table_record = next(record for record in records if "|GA1|" in record.text)
    assert "||ULO1.2: Phân tích vấn đề|" in table_record.text
    assert table_record.metadata["parent_text"] == next(
        child.parent_text for child in children if child.text == table_record.text
    )
    assert table_record.search_text.startswith("Chuẩn đầu ra > Chuẩn đầu ra\n")
    assert "Phẩm chất (GA): GA1; Chuẩn đầu ra: ULO1.2: Phân tích vấn đề" in table_record.search_text
    assert "|GA1|" not in table_record.search_text
    assert "Bảng chuẩn đầu ra của Học viện." in table_record.search_text
    assert payload[records.index(table_record)]["search_text"] == table_record.search_text


def test_chunk_records_search_text_unchanged_without_tables():
    from app.ingestion.chunker import compose_search_text

    text = "## Học phí\n\nHọc phí theo tín chỉ được thu đầu mỗi học kỳ, nộp qua ngân hàng."

    records, _ = _chunk_records("doc1", "data/hoc-phi.md", "Học phí", text)

    assert records
    for record in records:
        assert record.search_text == compose_search_text(
            "Học phí", record.metadata["section_path"], record.text
        )


def test_chunk_records_flag_toc_chunks_and_serialize_toc_rows():
    text = (
        "# MỤC LỤC\n\n|Lời nói đầu|3|\n|-|-|\n|Giới thiệu|6|\n|Lịch sử phát triển|8|\n\n"
        "# LỜI NÓI ĐẦU\n\nCác bạn tân sinh viên thân mến, chào mừng các bạn đến với Học viện."
    )

    records, _payload = _chunk_records("doc1", "data/so-tay.md", "Sổ tay", text)

    toc = [record for record in records if record.metadata["is_toc"]]
    assert toc and all(record.metadata["heading"] == "MỤC LỤC" for record in toc)
    assert "Mục: Lịch sử phát triển" in toc[0].search_text
    assert not any(record.metadata["is_toc"] for record in records if record.metadata["heading"] == "LỜI NÓI ĐẦU")


def _handbook_text(articles: int = 6) -> str:
    sentences = " ".join(
        f"Khoản {i}. Sinh viên thực hiện nghĩa vụ số {i} trong học kỳ chính theo quy định của Học viện." for i in range(8)
    )
    return "# QUY CHẾ\n\n" + "\n\n".join(f"## Điều {n}. Nội dung {n}\n\n{sentences}" for n in range(1, articles + 1))


def test_chunk_document_stores_legal_and_fixed_sets_with_offsets(tmp_path: Path, monkeypatch) -> None:
    engine = _memory_engine()
    _patch_sessions(monkeypatch, engine)
    monkeypatch.setattr(settings, "fixed_chunks_enabled", True)
    store = RecordingVectorStore()
    pipeline = IngestionPipeline(embedding_model=HashEmbeddingModel(), vector_store=store)
    source = tmp_path / "quy-che.md"
    source.write_text(_handbook_text(), encoding="utf-8")

    item = _parse_and_chunk(pipeline, source)

    with sessionmaker(bind=engine)() as session:
        raw = session.scalar(select(Document.parsed_text).where(Document.id == item["id"]))
        rows = session.scalars(select(Chunk).where(Chunk.document_id == item["id"])).all()
    legal = [row for row in rows if row.chunk_strategy == "legal"]
    fixed = sorted((row for row in rows if row.chunk_strategy == "fixed"), key=lambda row: row.chunk_index)
    assert legal and fixed
    assert len({row.id for row in rows}) == len(rows)
    assert all("::fixed-" in row.id for row in fixed)
    assert all(row.embedding is not None for row in rows)
    for row in fixed:
        assert raw[row.start_offset : row.end_offset] == row.text
        assert len(row.text) <= settings.chunk_size
        assert row.section_path is None
        assert row.search_text == row.text
        assert "parent_text" not in row.chunk_metadata
    for row in legal:
        assert 0 <= row.start_offset < row.end_offset <= len(raw)
        assert row.section_path == row.chunk_metadata["section_path"]
    # Bộ fixed phủ mọi ký tự không phải khoảng trắng của văn bản gốc.
    covered = set()
    for row in fixed:
        covered.update(range(row.start_offset, row.end_offset))
    assert all(index in covered or raw[index].isspace() for index in range(len(raw)))
    assert sorted(store.added) == sorted(row.id for row in rows)


def test_chunk_document_only_stores_legal_set_when_fixed_chunks_disabled(tmp_path: Path, monkeypatch) -> None:
    engine = _memory_engine()
    _patch_sessions(monkeypatch, engine)
    monkeypatch.setattr(settings, "fixed_chunks_enabled", False)
    store = RecordingVectorStore()
    pipeline = IngestionPipeline(embedding_model=HashEmbeddingModel(), vector_store=store)
    source = tmp_path / "quy-che.md"
    source.write_text(_handbook_text(), encoding="utf-8")

    item = _parse_and_chunk(pipeline, source)

    with sessionmaker(bind=engine)() as session:
        rows = session.scalars(select(Chunk).where(Chunk.document_id == item["id"])).all()
    assert rows and {row.chunk_strategy for row in rows} == {"legal"}
    assert len(rows) == item["chunk_count"]
    # Chỉ nhúng bộ legal: không vector nào của bộ cố định.
    assert sorted(store.added) == sorted(row.id for row in rows)


def test_rechunking_with_fixed_chunks_disabled_removes_old_fixed_set(tmp_path: Path, monkeypatch) -> None:
    engine = _memory_engine()
    _patch_sessions(monkeypatch, engine)
    monkeypatch.setattr(settings, "fixed_chunks_enabled", True)
    store = RecordingVectorStore()
    pipeline = IngestionPipeline(embedding_model=HashEmbeddingModel(), vector_store=store)
    source = tmp_path / "quy-che.md"
    source.write_text(_handbook_text(), encoding="utf-8")
    item = _parse_and_chunk(pipeline, source)
    with sessionmaker(bind=engine)() as session:
        old_fixed = set(session.scalars(select(Chunk.vector_id).where(Chunk.chunk_strategy == "fixed")))
    assert old_fixed

    monkeypatch.setattr(settings, "fixed_chunks_enabled", False)
    result = pipeline.chunk_documents(DATASET_ID)

    with sessionmaker(bind=engine)() as session:
        strategies = set(session.scalars(select(Chunk.chunk_strategy).where(Chunk.document_id == item["id"])))
    assert strategies == {"legal"}
    assert old_fixed <= set(store.deleted)
    assert result["chunks"] == item["chunk_count"]


def test_chunk_records_truncate_section_path_to_column_length() -> None:
    long_heading = "Mục " + "rất dài " * 80
    text = f"# {long_heading}\n\n## Điều 1\n\nNội dung điều một quy định về học phí của sinh viên."

    records, _payload = _chunk_records("doc1", "data/a.md", "A", text)

    assert len(records[0].metadata["section_path"]) > 500
    with Session(_memory_engine()) as session:
        session.add(Document(id="doc1", dataset_id=DATASET_ID, source_path="data/a.md", content_hash="h", parsed_text=text))
        from app.db.repositories import _chunk_model

        session.add_all(_chunk_model(record) for record in records)
        session.commit()
        stored = session.scalars(select(Chunk.section_path)).all()
    assert stored and all(value is not None and len(value) == 500 for value in stored)


def test_fixed_chunks_skip_table_coverage_check(caplog, monkeypatch) -> None:
    monkeypatch.setattr(settings, "chunk_size", 120)
    monkeypatch.setattr(settings, "fixed_chunks_enabled", True)
    rows = "\n".join(f"|{i}|Học phần số {i}|3|HK{i % 8 + 1}|" for i in range(40))
    text = f"# Kế hoạch\n\n|TT|Học phần|TC|HK|\n|-|-|-|-|\n{rows}"

    from app.ingestion.pipeline import _document_chunk_records

    with caplog.at_level("WARNING", logger="app.ingestion.pipeline"):
        records, _payload = _document_chunk_records("doc1", "data/k.md", "K", text)

    assert any(record.chunk_strategy == "fixed" for record in records)
    assert "vi phạm bất biến bảng" not in caplog.text
