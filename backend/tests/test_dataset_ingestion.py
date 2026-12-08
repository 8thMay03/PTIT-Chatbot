from pathlib import Path

import pytest
from sqlalchemy import create_engine, func, select
from sqlalchemy.event import listens_for
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.config import settings
from app.db.models import Base, Chunk, Dataset, Document
from app.db.repositories import DatasetConflict, DatasetNotFound
from app.embeddings.models import HashEmbeddingModel
from app.ingestion import uploads
from app.ingestion.jobs import ParseJobManager
from app.ingestion.pipeline import IngestionPipeline, dataset_dir
from app.ingestion import pipeline as pipeline_module


LEGACY_DATASET_ID = "default"


def _memory_engine():
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool, future=True)

    @listens_for(engine, "connect")
    def _fk(dbapi_connection, connection_record):  # noqa: ARG001
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

    Base.metadata.create_all(engine)
    # Dòng `default` còn lại từ bản cũ: giờ chỉ là dataset thường, không tự tạo nữa.
    with sessionmaker(bind=engine)() as session:
        session.add(Dataset(id=LEGACY_DATASET_ID, name="Mặc định"))
        session.commit()
    return engine


def _pipeline(tmp_path, monkeypatch):
    engine = _memory_engine()
    TestSession = sessionmaker(bind=engine, autoflush=False, autocommit=False, future=True)
    monkeypatch.setattr("app.ingestion.pipeline.SessionLocal", TestSession)
    monkeypatch.setattr("app.ingestion.pipeline.init_db", lambda: None)
    monkeypatch.setattr("app.ingestion.pipeline.invalidate_bm25_cache", lambda: None)
    monkeypatch.setattr("app.ingestion.jobs.SessionLocal", TestSession, raising=False)
    monkeypatch.setattr(settings, "documents_path", tmp_path / "data")
    monkeypatch.setattr(settings, "converted_documents_path", tmp_path / "cache")
    # File test nằm ngoài PROJECT_ROOT thật nên phải dời PROJECT_ROOT về tmp_path,
    # giống test_document_pipeline cũ (resolve_source_path kiểm tra relative_to).
    monkeypatch.setattr(uploads, "settings", settings)
    monkeypatch.setattr("app.ingestion.uploads.PROJECT_ROOT", tmp_path)
    monkeypatch.setattr(pipeline_module, "PROJECT_ROOT", tmp_path)
    monkeypatch.setattr(pipeline_module.settings, "documents_path", tmp_path / "data")
    store = _RecordingStore()
    pipe = IngestionPipeline(embedding_model=HashEmbeddingModel(), vector_store=store)
    return pipe, engine, store


class _RecordingStore:
    collection_name = "test_documents"

    def __init__(self):
        self.added = []
        self.deleted = []
        self.reset_calls = 0

    def reset(self):
        self.reset_calls += 1

    def add(self, chunks, embeddings):
        self.added.extend(item["id"] for item in chunks)

    def delete(self, ids):
        self.deleted.extend(ids)

    def search(self, query_embedding, top_k, dataset_ids=None):
        return []


def _upload(pipe, filename, content, dataset_id=LEGACY_DATASET_ID):
    parsed = pipe.parse_upload(filename, content, dataset_id=dataset_id)
    return pipe.chunk_document(parsed["id"])


def test_store_upload_keeps_file_until_parse(tmp_path, monkeypatch):
    from datetime import date

    from app.db.models import Audience
    from app.ingestion.pipeline import DocumentStateError

    pipe, engine, _store = _pipeline(tmp_path, monkeypatch)
    from app.db.repositories import create_dataset

    with sessionmaker(bind=engine)() as session:
        ds = create_dataset(session, "Sổ tay")
        session.commit()
        ds_id = ds.id

    stored = pipe.store_upload(
        "quy-che.md",
        "# Quy chế\nNội dung gốc".encode(),
        dataset_id=ds_id,
        title="Quy chế đào tạo",
        issued_date=date(2026, 9, 1),
        source="Phòng Đào tạo",
        is_official=True,
        audiences=[{"cohort": "D24", "major": None}],
    )
    assert stored["status"] == "processing"
    assert stored["parsed_at"] is None
    assert stored["title"] == "Quy chế đào tạo"
    assert stored["audiences"] == [{"cohort": "D24", "major": None}]
    assert (dataset_dir(ds_id) / "quy-che.md").is_file()
    with sessionmaker(bind=engine)() as session:
        document = session.get(Document, stored["id"])
        assert document.parsed_text is None
        assert document.status == "processing"
        assert session.scalars(select(Audience).where(Audience.document_id == document.id)).all()

    parsed = pipe.parse_path(dataset_dir(ds_id) / "quy-che.md", document_id=stored["id"])
    assert parsed["title"] == "Quy chế đào tạo"
    assert parsed["status"] == "needs_review"
    assert parsed["parsed_at"] is not None
    with sessionmaker(bind=engine)() as session:
        document = session.get(Document, stored["id"])
        assert "Nội dung gốc" in document.parsed_text

    with pytest.raises(DocumentStateError):
        pipe.store_upload(
            "quy-che.md",
            b"# Trung\n",
            dataset_id=ds_id,
            title="Bản trùng",
            issued_date=date(2026, 9, 1),
        )


def test_upload_to_dataset_and_same_name_isolation(tmp_path, monkeypatch):
    pipe, engine, _store = _pipeline(tmp_path, monkeypatch)
    from app.db.repositories import create_dataset

    with sessionmaker(bind=engine)() as session:
        ds = create_dataset(session, "Sổ tay")
        session.commit()
        ds_id = ds.id

    first = _upload(pipe, "chung.md", "# A\nNội dung A".encode(), dataset_id=ds_id)
    second = _upload(pipe, "chung.md", "# B\nNội dung B".encode())
    assert first["dataset_id"] == ds_id
    assert second["dataset_id"] == LEGACY_DATASET_ID
    assert first["id"] != second["id"]
    assert (dataset_dir(ds_id) / "chung.md").is_file()
    assert (dataset_dir(LEGACY_DATASET_ID) / "chung.md").is_file()
    # Cùng tên trong cùng dataset thay thế bản cũ.
    third = _upload(pipe, "chung.md", "# A2\nNội dung A2".encode(), dataset_id=ds_id)
    assert third["id"] == first["id"]
    assert third["dataset_id"] == ds_id


def test_get_documents_filter_by_dataset(tmp_path, monkeypatch):
    pipe, engine, _store = _pipeline(tmp_path, monkeypatch)
    from app.db.repositories import create_dataset, list_documents

    with sessionmaker(bind=engine)() as session:
        ds = create_dataset(session, "Lọc")
        session.commit()
        ds_id = ds.id
    _upload(pipe, "a.md", "# A".encode(), dataset_id=ds_id)
    _upload(pipe, "b.md", "# B".encode())
    with sessionmaker(bind=engine)() as session:
        assert len(list_documents(session)) == 2
        assert len(list_documents(session, dataset_id=ds_id)) == 1


def test_move_documents_keeps_id_and_chunks(tmp_path, monkeypatch):
    pipe, engine, store = _pipeline(tmp_path, monkeypatch)
    from app.db.repositories import create_dataset

    with sessionmaker(bind=engine)() as session:
        src = create_dataset(session, "Nguồn")
        dst = create_dataset(session, "Đích")
        session.commit()
        src_id, dst_id = src.id, dst.id
    item = _upload(pipe, "chuyen.md", "# Chuyển\nNội dung giữ nguyên".encode(), dataset_id=src_id)
    before_chunks = None
    with sessionmaker(bind=engine)() as session:
        before_chunks = list(session.scalars(select(Chunk.id).where(Chunk.document_id == item["id"])))
        before_embedding_calls = 0

    calls = []
    orig_embed = pipe.embedding_model.embed
    monkeypatch.setattr(pipe.embedding_model, "embed", lambda texts: calls.append(texts) or orig_embed(texts))
    result = pipe.move_documents([item["id"]], dst_id)
    assert result == {"moved": 1, "dataset_id": dst_id}
    assert calls == []
    with sessionmaker(bind=engine)() as session:
        doc = session.get(Document, item["id"])
        assert doc.dataset_id == dst_id
        assert doc.source_path == (dataset_dir(dst_id) / "chuyen.md").as_posix() or doc.source_path.endswith("chuyen.md")
        after = list(session.scalars(select(Chunk.id).where(Chunk.document_id == item["id"])))
        assert after == before_chunks
    assert (dataset_dir(dst_id) / "chuyen.md").is_file()
    assert not (dataset_dir(src_id) / "chuyen.md").exists()


def test_move_documents_conflict_and_rollback(tmp_path, monkeypatch):
    pipe, engine, _store = _pipeline(tmp_path, monkeypatch)
    from app.db.repositories import create_dataset

    with sessionmaker(bind=engine)() as session:
        src = create_dataset(session, "Nguồn")
        dst = create_dataset(session, "Đích")
        session.commit()
        src_id, dst_id = src.id, dst.id
    _upload(pipe, "trung.md", "# Đích".encode(), dataset_id=dst_id)
    item = _upload(pipe, "trung.md", "# Nguồn".encode(), dataset_id=src_id)
    with pytest.raises(DatasetConflict, match="đã có file"):
        pipe.move_documents([item["id"]], dst_id)
    with sessionmaker(bind=engine)() as session:
        assert session.get(Document, item["id"]).dataset_id == src_id
    assert (dataset_dir(src_id) / "trung.md").is_file()


def test_move_documents_missing_and_state(tmp_path, monkeypatch):
    pipe, engine, _store = _pipeline(tmp_path, monkeypatch)
    with pytest.raises(DatasetNotFound):
        pipe.move_documents(["missing"], LEGACY_DATASET_ID)
    with pytest.raises(DatasetNotFound):
        pipe.move_documents(["missing"], "no-such")


def test_delete_dataset_removes_files_and_vectors(tmp_path, monkeypatch):
    pipe, engine, store = _pipeline(tmp_path, monkeypatch)
    from app.db.repositories import create_dataset

    with sessionmaker(bind=engine)() as session:
        ds = create_dataset(session, "Xóa")
        session.commit()
        ds_id = ds.id
    item = _upload(pipe, "xoa.md", "# Xóa\nNội dung tài liệu cần xóa khỏi dataset".encode(), dataset_id=ds_id)
    with sessionmaker(bind=engine)() as session:
        vector_ids = list(session.scalars(select(Chunk.vector_id).where(Chunk.document_id == item["id"])))
    assert vector_ids
    result = pipe.delete_dataset(ds_id)
    assert result["documents"] == 1
    with sessionmaker(bind=engine)() as session:
        assert session.get(Document, item["id"]) is None
    assert not (dataset_dir(ds_id) / "xoa.md").exists()
    assert set(store.deleted) >= set(vector_ids)


def test_delete_legacy_default_and_busy_job_conflict(tmp_path, monkeypatch):
    pipe, engine, _store = _pipeline(tmp_path, monkeypatch)
    with pytest.raises(DatasetNotFound):
        pipe.delete_dataset("missing")
    # Dataset còn job parse → 409.
    from app.db.repositories import create_dataset

    with sessionmaker(bind=engine)() as session:
        ds = create_dataset(session, "Bận")
        session.commit()
        ds_id = ds.id
    item = _upload(pipe, "ban.md", "# Bận\nNội dung tài liệu đang parse dở".encode(), dataset_id=ds_id)

    class _Busy:
        status = "running"

    from app.ingestion.jobs import parse_jobs as _jobs

    monkeypatch.setattr(_jobs, "active_for_document", lambda doc_id: _Busy() if doc_id == item["id"] else None)
    with pytest.raises(DatasetConflict, match="đang parse"):
        pipe.move_documents([item["id"]], LEGACY_DATASET_ID)
    with pytest.raises(DatasetConflict, match="đang tải lên, xử lý hoặc trích xuất"):
        pipe.delete_dataset(ds_id)
    # Dataset `default` cũ không còn được bảo vệ: xóa được cùng tài liệu và file.
    legacy_item = _upload(pipe, "cu.md", "# Cũ\nTài liệu của dataset cũ".encode())
    with sessionmaker(bind=engine)() as session:
        legacy_chunks = len(
            list(session.scalars(select(Chunk.id).where(Chunk.document_id == legacy_item["id"], Chunk.chunk_strategy == "legal")))
        )
    result = pipe.delete_dataset(LEGACY_DATASET_ID)
    assert result == {"id": LEGACY_DATASET_ID, "deleted": True, "documents": 1, "chunks": legacy_chunks}
    with sessionmaker(bind=engine)() as session:
        assert session.get(Dataset, LEGACY_DATASET_ID) is None
        assert session.get(Document, legacy_item["id"]) is None
    assert not (dataset_dir(LEGACY_DATASET_ID) / "cu.md").exists()


def test_chunk_and_parse_by_dataset(tmp_path, monkeypatch):
    pipe, engine, store = _pipeline(tmp_path, monkeypatch)
    from app.db.repositories import create_dataset

    with sessionmaker(bind=engine)() as session:
        ds = create_dataset(session, "Một phần")
        session.commit()
        ds_id = ds.id
    a = pipe.parse_upload("a.md", "# A".encode(), dataset_id=ds_id)
    b = pipe.parse_upload("b.md", "# B".encode(), dataset_id=LEGACY_DATASET_ID)
    result = pipe.chunk_documents(dataset_id=ds_id)
    assert result["documents"] == 1
    with pytest.raises(DatasetNotFound):
        pipe.chunk_documents(dataset_id="missing")
    # Job nền thật sẽ parse lại song song với save_markdown bên dưới; chỉ ghi nhận lời gọi.
    from app.ingestion.jobs import parse_jobs as _jobs

    enqueued = []
    monkeypatch.setattr(
        _jobs, "enqueue_parse", lambda document_id, path, **kwargs: enqueued.append(document_id) or document_id
    )
    # Parse lại dataset: tài liệu đã chunk không có markdown_edited → enqueue được.
    parsed = pipe.enqueue_dataset_parse(ds_id)
    assert parsed["skipped_edited"] == 0
    assert enqueued == [a["id"]]
    # Sửa tay Markdown → lần parse dataset sau bỏ qua.
    pipe.save_markdown(a["id"], "# Sửa tay")
    parsed2 = pipe.enqueue_dataset_parse(ds_id)
    assert parsed2["skipped_edited"] == 1
    with pytest.raises(DatasetNotFound):
        pipe.enqueue_dataset_parse("missing")


def test_rebuild_keeps_dataset_and_id(tmp_path, monkeypatch):
    pipe, engine, _store = _pipeline(tmp_path, monkeypatch)
    from app.db.repositories import create_dataset

    with sessionmaker(bind=engine)() as session:
        ds = create_dataset(session, "Giữ")
        session.commit()
        ds_id = ds.id
    item = _upload(pipe, "giu.md", "# Giữ".encode(), dataset_id=ds_id)
    # Nạp lại toàn bộ từ đĩa phải giữ id + dataset.
    result = pipe.ingest_documents()
    assert result["documents"] >= 1
    with sessionmaker(bind=engine)() as session:
        doc = session.get(Document, item["id"])
        assert doc is not None
        assert doc.dataset_id == ds_id


def test_rebuild_skips_files_outside_known_datasets(tmp_path, monkeypatch):
    pipe, engine, _store = _pipeline(tmp_path, monkeypatch)
    kept = _upload(pipe, "giu.md", "# Giữ\nTài liệu thuộc dataset".encode())
    stray_root = settings.documents_path / "lac.md"
    stray_root.write_text("# Lạc\nFile ở gốc chưa thuộc dataset", encoding="utf-8")
    stray_unknown = settings.documents_path / "datasets" / "khong-ton-tai" / "mo-coi.md"
    stray_unknown.parent.mkdir(parents=True)
    stray_unknown.write_text("# Mồ côi\nDataset không còn", encoding="utf-8")

    assert pipe.parse_documents() == {"documents": 1}
    result = pipe.ingest_documents()

    assert result["documents"] == 1
    with sessionmaker(bind=engine)() as session:
        docs = list(session.scalars(select(Document)))
        assert [(d.id, d.dataset_id) for d in docs] == [(kept["id"], LEGACY_DATASET_ID)]
    # File bị bỏ qua vẫn nằm nguyên trên đĩa.
    assert stray_root.is_file() and stray_unknown.is_file()


def test_upload_job_key_includes_dataset_and_result_dataset(tmp_path, monkeypatch):
    pipe, engine, _store = _pipeline(tmp_path, monkeypatch)
    from app.db.repositories import create_dataset

    with sessionmaker(bind=engine)() as session:
        ds = create_dataset(session, "Job")
        session.commit()
        ds_id = ds.id
    manager = ParseJobManager(pipeline=pipe, staging_root=tmp_path / "staging")
    try:
        job = manager.enqueue_upload("job.md", "# Job".encode(), dataset_id=ds_id)
        assert job.dataset_id == ds_id
        # Upload cùng tên ở dataset khác không xung đột key.
        job2 = manager.enqueue_upload("job.md", "# Job".encode(), dataset_id=LEGACY_DATASET_ID)
        assert job2.dataset_id == LEGACY_DATASET_ID
    finally:
        # Job nền phải xong khi monkeypatch còn hiệu lực, nếu không nó ghi vào data/ và DB thật.
        manager._executor.shutdown(wait=True)
    assert manager.get(job.id).status == "succeeded"
    assert manager.get(job2.id).dataset_id == LEGACY_DATASET_ID
    assert (dataset_dir(ds_id) / "job.md").is_file()


def _seed_legacy(engine, tmp_path, rel_path: str, text: str, *, parser: str | None = None, with_file=True):
    """Tài liệu kho cũ thuộc dataset `default` cũ, nằm ngoài datasets/ (vd. data/raw/x.md)."""
    from app.db.repositories import DocumentRecord, save_parsed_document

    if with_file:
        (tmp_path / rel_path).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / rel_path).write_text(text, encoding="utf-8")
    metadata = {"source": rel_path, "file_name": Path(rel_path).name}
    if parser is not None:
        metadata["parser"] = parser
    doc_id = "legacy-" + Path(rel_path).stem
    with sessionmaker(bind=engine)() as session:
        save_parsed_document(
            session,
            DocumentRecord(
                id=doc_id, dataset_id=LEGACY_DATASET_ID, source_path=rel_path, title=Path(rel_path).stem,
                file_type=Path(rel_path).suffix.lstrip("."), content_hash="h-" + doc_id,
                metadata=metadata, parsed_text=text,
            ),
        )
        session.commit()
    return doc_id


def test_dataset_parse_uses_stored_parser_and_counts_conflicts(tmp_path, monkeypatch):
    pipe, engine, _store = _pipeline(tmp_path, monkeypatch)
    from datetime import datetime, timezone

    from app.ingestion.jobs import ParseJob, ParseJobConflict, parse_jobs as _jobs

    kept = _seed_legacy(engine, tmp_path, "data/raw/giu-parser.md", "# Giữ", parser="text")
    gone = _seed_legacy(engine, tmp_path, "data/raw/het-parser.md", "# Hết", parser="khong-con")
    racing = _seed_legacy(engine, tmp_path, "data/raw/dang-dua.md", "# Đua")
    calls = []

    def fake_enqueue(document_id, path, *, file_name=None, parser_name=None):
        if document_id == racing:
            raise ParseJobConflict("đang parse")
        calls.append((document_id, parser_name))
        return ParseJob(
            id="job-" + document_id, kind="parse", status="queued", document_id=document_id,
            file_name=file_name, parser_name=parser_name, dataset_id=LEGACY_DATASET_ID,
            created_at=datetime.now(timezone.utc),
        )

    monkeypatch.setattr(_jobs, "enqueue_parse", fake_enqueue)
    monkeypatch.setattr(_jobs, "active_for_document", lambda doc_id: None)
    result = pipe.enqueue_dataset_parse(LEGACY_DATASET_ID)
    # Parser đã lưu được giữ; parser không còn đọc được file thì về mặc định (None).
    assert sorted(calls) == sorted([(kept, "text"), (gone, None)])
    assert result["skipped_busy"] == 1
    assert {job.document_id for job in result["jobs"]} == {kept, gone}
    assert all(job.dataset_id == LEGACY_DATASET_ID and job.created_at for job in result["jobs"])


def test_upload_same_name_replaces_legacy_document_in_place(tmp_path, monkeypatch):
    pipe, engine, _store = _pipeline(tmp_path, monkeypatch)
    legacy_id = _seed_legacy(engine, tmp_path, "data/raw/x.md", "# Cũ")

    result = pipe.parse_upload("X.md", "# Mới\nNội dung mới".encode(), dataset_id=LEGACY_DATASET_ID)

    assert result["id"] == legacy_id
    assert result["dataset_id"] == LEGACY_DATASET_ID
    assert (tmp_path / "data/raw/x.md").read_text(encoding="utf-8").startswith("# Mới")
    assert not (dataset_dir(LEGACY_DATASET_ID) / "X.md").exists()
    with sessionmaker(bind=engine)() as session:
        docs = list(session.scalars(select(Document).where(Document.dataset_id == LEGACY_DATASET_ID)))
        assert [(d.id, d.source_path) for d in docs] == [(legacy_id, "data/raw/x.md")]
    # Dataset khác không bị ảnh hưởng: cùng tên ở đó vẫn tạo tài liệu riêng.
    from app.db.repositories import create_dataset

    with sessionmaker(bind=engine)() as session:
        other = create_dataset(session, "Khác")
        session.commit()
        other_id = other.id
    separate = pipe.parse_upload("x.md", "# Khác".encode(), dataset_id=other_id)
    assert separate["id"] != legacy_id
    assert (dataset_dir(other_id) / "x.md").is_file()


def test_upload_replacing_legacy_document_restores_file_when_commit_fails(tmp_path, monkeypatch):
    pipe, engine, _store = _pipeline(tmp_path, monkeypatch)
    legacy_id = _seed_legacy(engine, tmp_path, "data/raw/x.md", "# Cũ")
    from sqlalchemy.orm import Session

    class FailingCommit(Session):
        def commit(self):
            raise RuntimeError("commit lỗi")

    monkeypatch.setattr(
        "app.ingestion.pipeline.SessionLocal", sessionmaker(bind=engine, class_=FailingCommit)
    )
    with pytest.raises(RuntimeError, match="commit lỗi"):
        pipe.parse_upload("x.md", "# Mới".encode(), dataset_id=LEGACY_DATASET_ID)
    assert (tmp_path / "data/raw/x.md").read_text(encoding="utf-8") == "# Cũ"
    assert not (dataset_dir(LEGACY_DATASET_ID) / "x.md").exists()
    with sessionmaker(bind=engine)() as session:
        assert session.get(Document, legacy_id).parsed_text == "# Cũ"


def test_resolve_source_path_ignores_same_name_file_in_other_dataset(tmp_path, monkeypatch):
    pipe, engine, _store = _pipeline(tmp_path, monkeypatch)
    from app.db.repositories import create_dataset

    with sessionmaker(bind=engine)() as session:
        ds = create_dataset(session, "Khác")
        session.commit()
        ds_id = ds.id
    pipe.parse_upload("y.md", "# Của dataset khác".encode(), dataset_id=ds_id)
    other_file = dataset_dir(ds_id) / "y.md"
    assert other_file.is_file()
    # Tài liệu kho cũ đã mất file nguồn, trùng tên với file của dataset kia.
    legacy_id = _seed_legacy(engine, tmp_path, "data/raw/y.md", "# Cũ", with_file=False)

    assert uploads.resolve_source_path("data/raw/y.md") is None
    pipe.delete_ingested_document(legacy_id)
    assert other_file.is_file()
    # Fallback rglob vẫn sửa được đường dẫn cũ khi file chỉ đổi chỗ ngoài datasets/.
    (tmp_path / "data/processed").mkdir(parents=True)
    moved = tmp_path / "data/processed/z.md"
    moved.write_text("# Z", encoding="utf-8")
    assert uploads.resolve_source_path("data/raw/z.md") == moved.resolve()


def test_rechunk_and_reparse_dataset_skip_superseded_documents(tmp_path, monkeypatch):
    pipe, engine, _store = _pipeline(tmp_path, monkeypatch)
    from app.db.repositories import create_dataset
    from app.retrieval import bm25 as bm25_module
    from app.vectordb.pgvector_store import PgVectorStore

    TestSession = sessionmaker(bind=engine, autoflush=False, autocommit=False, future=True)
    with TestSession() as session:
        ds = create_dataset(session, "Quy chế")
        session.commit()
        ds_id = ds.id

    pipe = IngestionPipeline(
        embedding_model=HashEmbeddingModel(),
        vector_store=PgVectorStore(session_factory=TestSession),
    )
    old_doc = pipe.parse_upload("old.md", "# Quy chế cũ\nMức học phí cũ 100k".encode(), dataset_id=ds_id)
    new_doc = pipe.parse_upload("new.md", "# Quy chế mới\nMức học phí mới 200k".encode(), dataset_id=ds_id)
    extra1 = pipe.parse_upload("lib.md", "# Thư viện\nGiờ mở cửa phòng đọc".encode(), dataset_id=ds_id)
    extra2 = pipe.parse_upload("dorm.md", "# Ký túc xá\nNội quy khu nội trú".encode(), dataset_id=ds_id)
    removed_doc = pipe.parse_upload("del.md", "# Tài liệu xóa\nThông tin đã gỡ".encode(), dataset_id=ds_id)
    pipe.chunk_documents(dataset_id=ds_id)

    with TestSession() as session:
        session.get(Document, old_doc["id"]).status = "superseded"
        session.get(Document, removed_doc["id"]).status = "superseded"
        session.commit()

    # Chia đoạn lại cả nhóm: bản cũ bị bỏ qua, không sống lại thành active.
    rechunk = pipe.chunk_documents(dataset_id=ds_id)
    assert rechunk["documents"] == 3
    with TestSession() as session:
        assert session.get(Document, old_doc["id"]).status == "superseded"
        assert session.get(Document, removed_doc["id"]).status == "superseded"
        assert session.get(Document, new_doc["id"]).status == "active"

    # Parse lại cả nhóm: cũng bỏ qua bản superseded.
    from app.ingestion.jobs import parse_jobs as _jobs

    enqueued: list[str] = []
    monkeypatch.setattr(_jobs, "active_for_document", lambda doc_id: None)
    monkeypatch.setattr(
        _jobs, "enqueue_parse", lambda document_id, path, **kwargs: enqueued.append(document_id) or document_id
    )
    pipe.enqueue_dataset_parse(ds_id)
    assert set(enqueued) == {new_doc["id"], extra1["id"], extra2["id"]}

    # Truy xuất vector & BM25 không trả về bản superseded.
    query_vec = HashEmbeddingModel().embed(["học phí cũ thông tin đã gỡ"])[0]
    vec_doc_ids = {hit["document_id"] for hit in pipe.vector_store.search(query_vec, top_k=10, dataset_ids=[ds_id])}
    assert old_doc["id"] not in vec_doc_ids
    assert removed_doc["id"] not in vec_doc_ids
    assert vec_doc_ids <= {new_doc["id"], extra1["id"], extra2["id"]}
    assert new_doc["id"] in vec_doc_ids

    monkeypatch.setattr(bm25_module, "SessionLocal", TestSession)
    bm25_module.invalidate_bm25_cache()
    try:
        bm25_hits = bm25_module.BM25Search().search("học phí", top_k=10, dataset_ids=[ds_id])
        assert {hit["document_id"] for hit in bm25_hits} == {new_doc["id"]}
    finally:
        bm25_module.invalidate_bm25_cache()


def test_delete_dataset_unlinks_versions_questions_and_sources(tmp_path, monkeypatch):
    """AC-02: xóa nhóm có tài liệu mọi trạng thái, chuỗi phiên bản trong/ngoài nhóm, câu hỏi gợi ý, nguồn tin nhắn."""
    from app.db.models import Conversation, Message, MessageSource, SuggestedQuestion
    from app.db.repositories import create_dataset, get_dataset_with_stats

    pipe, engine, store = _pipeline(tmp_path, monkeypatch)
    Session_ = sessionmaker(bind=engine)
    with Session_() as session:
        doomed_id = create_dataset(session, "Sắp xóa", department="Phòng Đào tạo", is_default=True).id
        keep_id = create_dataset(session, "Giữ lại", department="Phòng CTSV").id
        session.commit()

    def upload(name, dataset_id):
        return _upload(pipe, name, f"# {name}\nNội dung riêng của {name} để chia đoạn".encode(), dataset_id=dataset_id)["id"]

    active = upload("hien-hanh.md", doomed_id)
    review = upload("cho-duyet.md", doomed_id)
    inner_old = upload("trong-cu.md", doomed_id)
    inner_new = upload("trong-moi.md", doomed_id)
    replaces_outside = upload("thay-ben-ngoai.md", doomed_id)
    outside_old = upload("ngoai-cu.md", keep_id)
    outside_new = upload("ngoai-moi.md", keep_id)
    with Session_() as session:
        session.get(Document, review).status = "needs_review"
        # Chuỗi trong nhóm: bản mới thay bản cũ, cả hai bị xóa.
        session.get(Document, inner_new).supersedes_id = inner_old
        session.get(Document, inner_old).status = "superseded"
        # Bản ở nhóm bị xóa đang thay một bản ở nhóm khác → bản đó phải được khôi phục.
        session.get(Document, replaces_outside).supersedes_id = outside_old
        session.get(Document, outside_old).status = "superseded"
        # Bản ở nhóm khác thay một bản sắp xóa → chỉ mất liên kết, không bị xóa.
        session.get(Document, outside_new).supersedes_id = active
        # Thêm đoạn bộ fixed: không tính vào số đoạn trả về nhưng vẫn phải xóa vector.
        session.add(
            Chunk(
                id="fixed-extra", document_id=active, chunk_index=999, text="đoạn fixed", search_text="đoạn fixed",
                chunk_strategy="fixed", start_offset=0, end_offset=10, vector_id="fixed-extra",
            )
        )
        session.add(SuggestedQuestion(id="sq-1", group_id=doomed_id, question="Học phí?", source="faq"))
        session.add(Conversation(id="conv-1", title="Hỏi"))
        session.add(Message(id="msg-1", conversation_id="conv-1", role="assistant", content="Trả lời"))
        cited = session.scalars(select(Chunk.id).where(Chunk.document_id == active, Chunk.chunk_strategy == "legal")).first()
        session.add(MessageSource(id="src-1", message_id="msg-1", chunk_id=cited, citation_no=1))
        session.commit()
        doomed_docs = [active, review, inner_old, inner_new, replaces_outside]
        vector_ids = set(session.scalars(select(Chunk.vector_id).where(Chunk.document_id.in_(doomed_docs))))
        expected_chunks = get_dataset_with_stats(session, doomed_id)["chunk_count"]
        legal = session.scalar(
            select(func.count()).select_from(Chunk).where(Chunk.document_id.in_(doomed_docs), Chunk.chunk_strategy == "legal")
        )
    assert "fixed-extra" in vector_ids
    assert expected_chunks == legal

    result = pipe.delete_dataset(doomed_id)

    assert result == {"id": doomed_id, "deleted": True, "documents": 5, "chunks": expected_chunks}
    with Session_() as session:
        assert session.get(Dataset, doomed_id) is None
        assert all(session.get(Document, doc_id) is None for doc_id in doomed_docs)
        assert session.scalar(select(func.count()).select_from(Chunk).where(Chunk.document_id.in_(doomed_docs))) == 0
        kept_new = session.get(Document, outside_new)
        assert kept_new is not None and kept_new.supersedes_id is None
        assert session.get(Document, outside_old).status == "active"
        question = session.get(SuggestedQuestion, "sq-1")
        assert question is not None and question.group_id is None
        source = session.get(MessageSource, "src-1")
        assert source is not None and source.chunk_id is None
        assert session.get(Message, "msg-1") is not None
        # Không còn nhóm mặc định sau khi xóa nhóm mặc định (D-02).
        assert session.scalar(select(func.count()).select_from(Dataset).where(Dataset.is_default.is_(True))) == 0
    assert vector_ids <= set(store.deleted)
    assert not any((dataset_dir(doomed_id) / name).exists() for name in ("hien-hanh.md", "cho-duyet.md"))


def test_delete_dataset_blocks_on_active_group_jobs_but_not_embed(tmp_path, monkeypatch):
    """Job tải lên chưa có document_id (và parse/extract) của nhóm chặn xóa; job nhúng thì không."""
    from datetime import datetime, timezone

    from app.db.repositories import create_dataset
    from app.ingestion.jobs import ParseJob, parse_jobs as _jobs

    pipe, engine, _store = _pipeline(tmp_path, monkeypatch)
    with sessionmaker(bind=engine)() as session:
        ds_id = create_dataset(session, "Đang tải", department="Phòng Đào tạo").id
        session.commit()

    def job(kind, dataset_id=ds_id, status="running"):
        return ParseJob(
            id=f"job-{kind}", kind=kind, status=status, document_id=None, file_name="a.md",
            parser_name=None, dataset_id=dataset_id, created_at=datetime.now(timezone.utc),
        )

    jobs: list[ParseJob] = []

    def fake_list(self, **kwargs):
        dataset_id = kwargs.get("dataset_id")
        active_only = kwargs.get("active_only", False)
        return [
            item
            for item in jobs
            if (dataset_id is None or item.dataset_id == dataset_id)
            and (not active_only or item.status in {"queued", "running"})
        ]

    monkeypatch.setattr(ParseJobManager, "list", fake_list)
    for kind in ("upload", "parse", "extract"):
        jobs[:] = [job(kind)]
        with pytest.raises(DatasetConflict, match="đang tải lên, xử lý hoặc trích xuất"):
            pipe.delete_dataset(ds_id)
    # Job đã xong, job của nhóm khác và job nhúng không chặn.
    jobs[:] = [job("upload", status="succeeded"), job("upload", dataset_id="other"), job("embed")]
    assert pipe.delete_dataset(ds_id) == {"id": ds_id, "deleted": True, "documents": 0, "chunks": 0}
