"""Thao tác hàng loạt trên bảng tài liệu: xóa, trích xuất, nhúng lại, tải ZIP.

Task `2026-12-04-bulk-document-actions` (AC-03, AC-04, AC-05, AC-06).
"""

from __future__ import annotations

import io
import zipfile
from datetime import datetime, timezone

import pytest
from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def _seed(session_factory, *, dataset_id: str, documents: list[tuple[str, str, str, dict | None]]):
    """Tạo tài liệu trực tiếp trong DB test: (id, tiêu đề, nội dung Markdown, metadata)."""
    from app.db.repositories import DocumentRecord, save_parsed_document

    with session_factory() as session:
        for doc_id, title, text, metadata in documents:
            save_parsed_document(
                session,
                DocumentRecord(
                    id=doc_id,
                    dataset_id=dataset_id,
                    source_path=f"data/{doc_id}.md",
                    title=title,
                    file_type="md",
                    content_hash=f"h-{doc_id}",
                    metadata=metadata or {"size_bytes": 5},
                    parsed_text=text,
                ),
            )
        session.commit()


def _status(session_factory, doc_id: str) -> str | None:
    from app.db.models import Document

    with session_factory() as session:
        document = session.get(Document, doc_id)
        return None if document is None else document.status


def _use_test_db(monkeypatch, session_factory) -> None:
    """Pipeline tự mở ``SessionLocal``; trỏ nó sang DB test của fixture ``api_db``."""
    import app.ingestion.pipeline as pipeline_module

    monkeypatch.setattr(pipeline_module, "SessionLocal", session_factory)
    monkeypatch.setattr(pipeline_module, "invalidate_bm25_cache", lambda: None)


def test_bulk_delete_removes_documents_and_skips_superseded(login_admin, api_db, monkeypatch):
    login_admin(client)
    _use_test_db(monkeypatch, api_db)
    try:
        ds = client.post("/api/datasets", json={"name": "Xóa lô", "department": "Phòng Đào tạo"}).json()["id"]
        _seed(
            api_db,
            dataset_id=ds,
            documents=[
                ("d-active", "Đang dùng", "nội dung", None),
                ("d-review", "Chờ kiểm tra", "nội dung", None),
                ("d-gone", "Đã trích xuất", "nội dung", None),
                ("d-super", "Bị thay thế", "nội dung", None),
            ],
        )
        from app.db.models import Document

        with api_db() as session:
            session.get(Document, "d-review").status = "needs_review"
            session.get(Document, "d-gone").status = "processing"
            session.get(Document, "d-super").status = "superseded"
            session.commit()

        response = client.post(
            "/api/documents/bulk-delete",
            json={"document_ids": ["d-active", "d-review", "d-gone", "d-super", "missing"]},
        )
        assert response.status_code == 200, response.text
        body = response.json()
        assert body["deleted"] == ["d-active", "d-review", "d-gone"]
        skipped_ids = {item["id"] for item in body["skipped"]}
        assert skipped_ids == {"d-super", "missing"}
        assert all(item["reason"] for item in body["skipped"])

        # Xóa hẳn: bản ghi và đoạn không còn trong kho, bản bị thay thế vẫn giữ.
        assert _status(api_db, "d-active") is None
        assert _status(api_db, "d-review") is None
        assert _status(api_db, "d-gone") is None
        assert _status(api_db, "d-super") == "superseded"
        assert [row["id"] for row in client.get("/api/documents").json()["documents"]] == ["d-super"]
    finally:
        client.cookies.clear()


@pytest.mark.parametrize("order", [["d-new", "d-old"], ["d-old", "d-new"]])
def test_bulk_delete_keeps_superseded_version_selected_with_its_replacement(login_admin, api_db, monkeypatch, order):
    """Xóa bản thay đưa bản cũ về dùng lại; bản cũ cùng lô vẫn được giữ dù đứng trước hay sau."""
    login_admin(client)
    _use_test_db(monkeypatch, api_db)
    try:
        ds = client.post("/api/datasets", json={"name": f"Phiên bản {order[0]}", "department": "Phòng Đào tạo"}).json()["id"]
        _seed(api_db, dataset_id=ds, documents=[("d-old", "Bản cũ", "cũ", None), ("d-new", "Bản mới", "mới", None)])
        from app.db.models import Document

        with api_db() as session:
            session.get(Document, "d-old").status = "superseded"
            session.get(Document, "d-new").supersedes_id = "d-old"
            session.commit()

        response = client.post("/api/documents/bulk-delete", json={"document_ids": order})
        assert response.status_code == 200, response.text
        body = response.json()
        assert body["deleted"] == ["d-new"]
        assert [item["id"] for item in body["skipped"]] == ["d-old"]
        # Bản cũ còn trong kho và không còn kẹt ở superseded (chưa có đoạn nên chờ kiểm tra).
        assert _status(api_db, "d-new") is None
        assert _status(api_db, "d-old") == "needs_review"
    finally:
        client.cookies.clear()


def test_bulk_delete_rejects_empty_and_oversized_batches(login_admin, api_db):
    login_admin(client)
    try:
        assert client.post("/api/documents/bulk-delete", json={"document_ids": []}).status_code == 422
        too_many = [f"d-{index}" for index in range(201)]
        assert client.post("/api/documents/bulk-delete", json={"document_ids": too_many}).status_code == 422
    finally:
        client.cookies.clear()


def test_bulk_parse_enqueues_jobs_and_skips(login_admin, api_db, monkeypatch):
    login_admin(client)
    _use_test_db(monkeypatch, api_db)
    try:
        ds = client.post("/api/datasets", json={"name": "Trích xuất lô", "department": "Phòng Đào tạo"}).json()["id"]
        _seed(api_db, dataset_id=ds, documents=[("p-1", "Một", "nội dung", None), ("p-2", "Hai", "nội dung", None)])
        from app.db.models import Document

        with api_db() as session:
            session.get(Document, "p-2").status = "superseded"
            session.commit()

        from app.api import routes as routes_module
        from app.ingestion.jobs import ParseJob

        calls: list[tuple[str, str | None]] = []

        def fake_enqueue_extract(document_id, path, *, file_name=None, parser_name=None):
            calls.append((document_id, parser_name))
            return ParseJob(
                id=f"job-{document_id}",
                kind="extract",
                status="queued",
                document_id=document_id,
                file_name=file_name,
                parser_name=parser_name,
                created_at=datetime.now(timezone.utc),
            )

        monkeypatch.setattr(routes_module.parse_jobs, "enqueue_extract", fake_enqueue_extract)
        # Không có tệp nguồn thật trên đĩa trong DB test: cho tài liệu đang dùng một đường dẫn giả.
        monkeypatch.setattr(
            "app.ingestion.pipeline.resolve_source_path",
            lambda source_path: __import__("pathlib").Path(__file__),
        )

        response = client.post(
            "/api/documents/bulk-parse",
            json={"document_ids": ["p-1", "p-2"], "parser_name": "docling"},
        )
        assert response.status_code == 202, response.text
        body = response.json()
        assert [job["document_id"] for job in body["jobs"]] == ["p-1"]
        assert body["jobs"][0]["parser_name"] == "docling"
        assert [item["id"] for item in body["skipped"]] == ["p-2"]
        assert calls == [("p-1", "docling")]
    finally:
        client.cookies.clear()


def test_bulk_embed_requires_chunks(login_admin, api_db, monkeypatch):
    login_admin(client)
    _use_test_db(monkeypatch, api_db)
    try:
        from app.db.models import Document
        from app.db.repositories import ChunkRecord, replace_document_chunks

        ds = client.post("/api/datasets", json={"name": "Nhúng lô", "department": "Phòng Đào tạo"}).json()["id"]
        _seed(
            api_db,
            dataset_id=ds,
            documents=[("e-1", "Đã chia đoạn", "nội dung", None), ("e-2", "Chưa chia đoạn", "nội dung", None)],
        )
        with api_db() as session:
            document = session.get(Document, "e-1")
            replace_document_chunks(
                session,
                document,
                [
                    ChunkRecord(
                        id="e-1::chunk-0",
                        document_id="e-1",
                        chunk_index=0,
                        text="nội dung",
                        vector_id="e-1::chunk-0",
                        search_text="nội dung",
                        metadata={},
                    )
                ],
            )
            session.commit()

        # Tài liệu chưa có đoạn nào và id không tồn tại → bỏ qua, không xếp job.
        response = client.post("/api/documents/bulk-embed", json={"document_ids": ["e-2", "missing"]})
        assert response.status_code == 409
        assert "chưa có đoạn" in response.json()["detail"]

        from app.api import routes as routes_module
        from app.ingestion.jobs import ParseJob

        captured: dict[str, object] = {}

        def fake_enqueue_embed(**options):
            captured.update(options)
            return ParseJob(
                id="job-embed",
                kind="embed",
                status="queued",
                document_id=None,
                file_name=options.get("label"),
                parser_name=None,
                created_at=datetime.now(timezone.utc),
            )

        monkeypatch.setattr(routes_module.parse_jobs, "enqueue_embed", fake_enqueue_embed)

        response = client.post("/api/documents/bulk-embed", json={"document_ids": ["e-1", "e-2", "missing"]})
        assert response.status_code == 202, response.text
        body = response.json()
        assert body["job"]["kind"] == "embed"
        assert captured["document_ids"] == ["e-1"]
        assert captured["include_current"] is False
        # Chỉ nhúng tài liệu có đoạn; các tài liệu còn lại báo lý do, không chặn lô.
        skipped = {item["id"]: item["reason"] for item in body["skipped"]}
        assert skipped == {"e-2": "Chưa có đoạn nào để nhúng.", "missing": "Không tìm thấy tài liệu."}
    finally:
        client.cookies.clear()


def test_bulk_download_zip_skips_missing_files(login_admin, api_db):
    login_admin(client)
    try:
        ds = client.post("/api/datasets", json={"name": "Tải lô", "department": "Phòng Đào tạo"}).json()["id"]
        _seed(
            api_db,
            dataset_id=ds,
            documents=[("z-1", "Có Markdown", "# Một", None), ("z-2", "Không Markdown", "", None)],
        )
        from app.db.models import Document

        with api_db() as session:
            session.get(Document, "z-2").parsed_text = None
            session.commit()

        response = client.post(
            "/api/documents/download-zip",
            json={"document_ids": ["z-1", "z-2", "missing"], "kind": "markdown"},
        )
        assert response.status_code == 200, response.text
        assert response.headers["content-type"] == "application/zip"
        assert response.headers["x-skipped-documents"] == "2"
        with zipfile.ZipFile(io.BytesIO(response.content)) as archive:
            assert archive.namelist() == ["z-1.md"]
            assert archive.read("z-1.md").decode("utf-8") == "# Một"
    finally:
        client.cookies.clear()


def test_bulk_download_zip_original_files(login_admin, api_db, monkeypatch, tmp_path):
    login_admin(client)
    try:
        ds = client.post("/api/datasets", json={"name": "Tải gốc", "department": "Phòng Đào tạo"}).json()["id"]
        _seed(api_db, dataset_id=ds, documents=[("o-1", "Bản gốc", "nội dung", None)])
        source = tmp_path / "ban-goc.pdf"
        source.write_bytes(b"%PDF-1.4")
        monkeypatch.setattr("app.api.routes.resolve_source_path", lambda source_path: source)

        response = client.post(
            "/api/documents/download-zip",
            json={"document_ids": ["o-1"], "kind": "original"},
        )
        assert response.status_code == 200, response.text
        assert response.headers["x-skipped-documents"] == "0"
        with zipfile.ZipFile(io.BytesIO(response.content)) as archive:
            assert archive.namelist() == ["ban-goc.pdf"]
            assert archive.read("ban-goc.pdf") == b"%PDF-1.4"
    finally:
        client.cookies.clear()


def test_bulk_download_zip_409_when_nothing_to_download(login_admin, api_db):
    login_admin(client)
    try:
        response = client.post(
            "/api/documents/download-zip",
            json={"document_ids": ["missing"], "kind": "markdown"},
        )
        assert response.status_code == 409
    finally:
        client.cookies.clear()
