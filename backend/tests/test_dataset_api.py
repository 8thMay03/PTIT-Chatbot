from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def test_dataset_crud_and_guards(login_admin, api_db, monkeypatch):
    login_admin(client)
    try:
        # DB mới không tự tạo nhóm nào.
        response = client.get("/api/datasets")
        assert response.status_code == 200
        assert response.json()["datasets"] == []

        # Tạo: trim phòng ban/liên hệ, mặc định bật và không phải nhóm mặc định.
        response = client.post(
            "/api/datasets",
            json={
                "name": "Sổ tay",
                "description": "K2024",
                "department": " Phòng Đào tạo ",
                "contact": " daotao@ptit.edu.vn ",
            },
        )
        assert response.status_code == 201, response.text
        body = response.json()
        ds_id = body["id"]
        assert body["document_count"] == 0
        assert (body["department"], body["contact"]) == ("Phòng Đào tạo", "daotao@ptit.edu.vn")
        assert (body["enabled"], body["is_default"]) == (True, False)
        # Tạo nhóm tắt sẵn; liên hệ rỗng → null.
        response = client.post(
            "/api/datasets",
            json={"name": "Mặc định", "department": "Phòng CTSV", "contact": "  ", "enabled": False},
        )
        assert response.status_code == 201, response.text
        other_id = response.json()["id"]
        assert (response.json()["enabled"], response.json()["is_default"], response.json()["contact"]) == (
            False,
            False,
            None,
        )

        # Trùng tên (không phân biệt hoa/thường) → 409, thông báo không còn chữ "dataset".
        response = client.post("/api/datasets", json={"name": "sổ TAY", "department": "X"})
        assert response.status_code == 409
        assert "dataset" not in response.json()["detail"].casefold()
        assert "Nhóm" in response.json()["detail"]
        # Tên rỗng/quá dài, thiếu/rỗng/quá dài phòng ban, liên hệ/mô tả quá dài → 422.
        for payload in (
            {"name": "   ", "department": "X"},
            {"name": "x" * 101, "department": "X"},
            {"name": "Mới"},
            {"name": "Mới", "department": "   "},
            {"name": "Mới", "department": "x" * 151},
            {"name": "Mới", "department": "X", "contact": "x" * 256},
            {"name": "Mới", "department": "X", "description": "x" * 501},
        ):
            response = client.post("/api/datasets", json=payload)
            assert response.status_code == 422, payload
            messages = " ".join(str(error.get("msg", "")) for error in response.json()["detail"])
            assert "dataset" not in messages.casefold()

        # Xem + sửa tên, mô tả, bật/tắt.
        assert client.get(f"/api/datasets/{ds_id}").json()["department"] == "Phòng Đào tạo"
        response = client.get("/api/datasets/missing")
        assert response.status_code == 404
        assert response.json()["detail"] == "Không tìm thấy nhóm tri thức."
        response = client.patch(f"/api/datasets/{ds_id}", json={"name": "Quy chế", "enabled": False})
        assert response.status_code == 200
        assert response.json()["name"] == "Quy chế"
        assert response.json()["enabled"] is False
        response = client.patch(f"/api/datasets/{ds_id}", json={"description": "Mới", "enabled": True})
        assert (response.json()["description"], response.json()["enabled"]) == ("Mới", True)
        assert client.patch(f"/api/datasets/{ds_id}", json={"clear_description": True}).json()["description"] is None
        response = client.patch(f"/api/datasets/{ds_id}", json={"name": "mặc ĐỊNH"})
        assert response.status_code == 409
        assert "dataset" not in response.json()["detail"].casefold()
        response = client.patch("/api/datasets/missing", json={"name": "X"})
        assert response.status_code == 404
        assert "dataset" not in response.json()["detail"].casefold()

        # Phòng ban, liên hệ (kể cả xóa về null).
        response = client.patch(f"/api/datasets/{ds_id}", json={"department": "Phòng Khảo thí", "contact": "0243"})
        assert (response.json()["department"], response.json()["contact"]) == ("Phòng Khảo thí", "0243")
        assert client.patch(f"/api/datasets/{ds_id}", json={"department": "  "}).status_code == 422
        assert client.patch(f"/api/datasets/{ds_id}", json={"department": "x" * 151}).status_code == 422
        assert client.patch(f"/api/datasets/{ds_id}", json={"contact": "x" * 256}).status_code == 422
        response = client.patch(f"/api/datasets/{ds_id}", json={"clear_contact": True})
        assert response.json()["contact"] is None
        assert response.json()["department"] == "Phòng Khảo thí"

        # Nhóm mặc định: tối đa một nhóm; đặt nhóm khác thì bỏ cờ nhóm cũ.
        def defaults():
            return [item["id"] for item in client.get("/api/datasets").json()["datasets"] if item["is_default"]]

        assert defaults() == []
        # Nhóm mặc định luôn bật: nhóm đang tắt không đặt làm mặc định mà không kèm enabled=true → 409.
        response = client.patch(f"/api/datasets/{other_id}", json={"is_default": True})
        assert response.status_code == 409
        assert "luôn bật" in response.json()["detail"]
        assert defaults() == []
        # Bật và đặt mặc định cùng lúc thì hợp lệ.
        response = client.patch(f"/api/datasets/{other_id}", json={"is_default": True, "enabled": True})
        assert (response.json()["is_default"], response.json()["enabled"]) == (True, True)
        assert defaults() == [other_id]
        # Tắt nhóm đang là mặc định → 409, nhóm vẫn bật.
        response = client.patch(f"/api/datasets/{other_id}", json={"enabled": False})
        assert response.status_code == 409
        assert "luôn bật" in response.json()["detail"]
        assert client.get(f"/api/datasets/{other_id}").json()["enabled"] is True

        assert client.patch(f"/api/datasets/{ds_id}", json={"is_default": True}).json()["is_default"] is True
        assert defaults() == [ds_id]
        assert client.patch(f"/api/datasets/{ds_id}", json={"is_default": False}).json()["is_default"] is False
        assert defaults() == []
        # Tạo nhóm mặc định tắt sẵn → 409, không tạo bản ghi nào.
        response = client.post(
            "/api/datasets",
            json={"name": "Tắt sẵn", "department": "Phòng CTSV", "enabled": False, "is_default": True},
        )
        assert response.status_code == 409
        assert "luôn bật" in response.json()["detail"]
        assert "Tắt sẵn" not in {item["name"] for item in client.get("/api/datasets").json()["datasets"]}
        # Tạo nhóm mới làm mặc định cũng bỏ cờ nhóm đang mặc định.
        client.patch(f"/api/datasets/{other_id}", json={"is_default": True})
        third_id = client.post(
            "/api/datasets", json={"name": "Thứ ba", "department": "Phòng Đào tạo", "is_default": True}
        ).json()["id"]
        assert defaults() == [third_id]
        # /knowledge-groups thấy cùng dữ liệu và PATCH cũ vẫn dùng được (phòng ban rỗng vẫn nhận).
        groups = {item["id"]: item for item in client.get("/api/knowledge-groups").json()}
        assert groups[third_id]["is_default"] is True
        assert groups[ds_id]["department"] == "Phòng Khảo thí"
        response = client.patch(f"/api/knowledge-groups/{other_id}", json={"is_default": True, "department": ""})
        assert response.status_code == 200
        assert (response.json()["is_default"], response.json()["department"]) == (True, "")
        assert defaults() == [other_id]

        # Nhóm không tồn tại → 404.
        response = client.delete("/api/datasets/missing")
        assert response.status_code == 404
        assert "dataset" not in response.json()["detail"].casefold()
        # Xóa nhóm rỗng: pipeline dùng SessionLocal (DB thật) nên mock để dùng api_db.
        from app.db.repositories import delete_dataset_records

        def fake_delete(dataset_id: str):
            with api_db() as session:
                records = delete_dataset_records(session, dataset_id)
                session.commit()
            return {"id": dataset_id, "deleted": True, "documents": records.documents, "chunks": records.chunks}

        monkeypatch.setattr("app.api.routes.ingestion_pipeline.delete_dataset", fake_delete)
        response = client.delete(f"/api/datasets/{ds_id}")
        assert response.status_code == 200
        assert response.json() == {"id": ds_id, "deleted": True, "documents": 0, "chunks": 0}
        assert client.get(f"/api/datasets/{ds_id}").status_code == 404
        # Mọi nhóm đều xóa được, kể cả nhóm mặc định và nhóm cuối cùng.
        assert client.delete(f"/api/datasets/{other_id}").status_code == 200
        assert client.delete(f"/api/datasets/{third_id}").status_code == 200
        assert client.get("/api/datasets").json()["datasets"] == []
    finally:
        client.cookies.clear()


def test_legacy_disabled_default_group_can_be_enabled(login_admin, api_db):
    """Dữ liệu cũ có nhóm mặc định bị tắt: luật chỉ chặn chiều tắt, bật lại vẫn được."""
    from app.db.models import Dataset

    login_admin(client)
    try:
        with api_db() as session:
            session.add_all(
                [
                    Dataset(id="g-legacy", name="Mặc định cũ", department="Phòng CTSV", enabled=False, is_default=True),
                    Dataset(id="g-other", name="Khác", department="Phòng Đào tạo", enabled=False),
                ]
            )
            session.commit()

        response = client.patch("/api/datasets/g-legacy", json={"enabled": True})
        assert response.status_code == 200, response.text
        assert (response.json()["enabled"], response.json()["is_default"]) == (True, True)

        # Đường cũ /knowledge-groups không có trường enabled nên không đặt được nhóm đang tắt làm mặc định.
        response = client.patch("/api/knowledge-groups/g-other", json={"is_default": True})
        assert response.status_code == 409
        assert "luôn bật" in response.json()["detail"]
    finally:
        client.cookies.clear()


def test_documents_filter_and_upload_dataset(login_admin, api_db, monkeypatch):
    login_admin(client)
    try:
        ds_id = client.post("/api/datasets", json={"name": "Lọc", "department": "Phòng Đào tạo"}).json()["id"]
        other_id = client.post("/api/datasets", json={"name": "Khác", "department": "Phòng Đào tạo"}).json()["id"]
        # Seed tài liệu trực tiếp vào test DB (upload chạy job nền bất đồng bộ).
        from app.db.repositories import DocumentRecord, save_parsed_document

        with api_db() as session:
            save_parsed_document(
                session,
                DocumentRecord(
                    id="doc-loc", dataset_id=ds_id, source_path="data/loc.md",
                    title="Lọc", file_type="md", content_hash="h1",
                    metadata={"size_bytes": 5}, parsed_text="# Lọc",
                ),
            )
            save_parsed_document(
                session,
                DocumentRecord(
                    id="doc-def", dataset_id=other_id, source_path="data/macdinh.md",
                    title="Khác", file_type="md", content_hash="h2",
                    metadata={"size_bytes": 5}, parsed_text="# M",
                ),
            )
            session.commit()

        # Tải lên vào dataset chỉ định (mock job nền để kiểm tra dataset_id).
        from app.api import routes as routes_module
        from app.ingestion.jobs import ParseJob
        from datetime import datetime, timezone

        calls = []

        def fake_enqueue(filename, content, **options):
            calls.append((filename, options.get("dataset_id")))
            return ParseJob(
                id="job-1", kind="upload", status="queued", document_id=None,
                file_name=filename, parser_name=options.get("parser_name"),
                dataset_id=options.get("dataset_id"),
                created_at=datetime.now(timezone.utc),
            )

        monkeypatch.setattr(routes_module.parse_jobs, "enqueue_upload", fake_enqueue)
        response = client.post(
            "/api/documents",
            files={"file": ("loc.md", "# Lọc\n".encode(), "text/markdown")},
            data={"dataset_id": ds_id},
        )
        assert response.status_code == 202, response.text
        assert response.json()["dataset_id"] == ds_id
        # Thiếu dataset_id → 422, không tạo job.
        response = client.post(
            "/api/documents", files={"file": ("macdinh.md", "# M\n".encode(), "text/markdown")}
        )
        assert response.status_code == 422
        assert calls == [("loc.md", ds_id)]
        # Upload vào dataset không tồn tại → 404.
        response = client.post(
            "/api/documents",
            files={"file": ("x.md", "# X".encode(), "text/markdown")},
            data={"dataset_id": "missing"},
        )
        assert response.status_code == 404
        # Lọc danh sách.
        assert client.get("/api/documents", params={"dataset_id": "missing"}).status_code == 404
        filtered = client.get("/api/documents", params={"dataset_id": ds_id}).json()["documents"]
        assert filtered
        assert all(d["dataset_id"] == ds_id for d in filtered)
        assert any(d["id"] == "doc-loc" for d in filtered)
    finally:
        client.cookies.clear()


def test_move_documents_api(login_admin, api_db):
    login_admin(client)
    try:
        src = client.post("/api/datasets", json={"name": "Nguồn", "department": "Phòng Đào tạo"}).json()["id"]
        dst = client.post("/api/datasets", json={"name": "Đích", "department": "Phòng Đào tạo"}).json()["id"]
        assert client.post("/api/documents/move", json={"document_ids": [], "dataset_id": dst}).status_code == 422
        assert client.post("/api/documents/move", json={"document_ids": ["x"], "dataset_id": "missing"}).status_code == 404
    finally:
        client.cookies.clear()


def test_toggle_dataset_refreshes_shared_bm25_index(login_admin, api_db, monkeypatch):
    from app.core.config import settings
    from app.db.repositories import (
        ChunkRecord,
        DocumentRecord,
        replace_document_chunks,
        save_parsed_document,
    )
    from app.embeddings.models import HashEmbeddingModel
    from app.retrieval import bm25 as bm25_module
    from app.vectordb.pgvector_store import PgVectorStore

    login_admin(client)
    try:
        ds_id = client.post("/api/datasets", json={"name": "Học bổng", "department": "Phòng Đào tạo"}).json()["id"]
        other_id = client.post("/api/datasets", json={"name": "Chung", "department": "Phòng Đào tạo"}).json()["id"]
        # BM25 cần ≥3 tài liệu để IDF của từ hiếm > 0.
        docs = [
            (ds_id, "d-hb", "học bổng khuyến khích"),
            (other_id, "d-hp", "học phí tín chỉ"),
            (other_id, "d-tv", "thư viện giáo trình"),
        ]
        embedding = HashEmbeddingModel(dimensions=settings.vector_dim)
        with api_db() as session:
            for dataset_id, doc_id, text in docs:
                stored = save_parsed_document(
                    session,
                    DocumentRecord(
                        id=doc_id, dataset_id=dataset_id, source_path=f"data/{doc_id}.md",
                        title=doc_id, file_type="md", content_hash="h-" + doc_id,
                        metadata={}, parsed_text=text,
                    ),
                )
                replace_document_chunks(
                    session,
                    stored,
                    [ChunkRecord(id=f"{doc_id}::chunk-0", document_id=doc_id, chunk_index=0,
                                 text=text, vector_id=f"{doc_id}::chunk-0", search_text=text, metadata={},
                                 embedding=embedding.embed([text])[0])],
                )
            session.commit()
        monkeypatch.setattr(bm25_module, "SessionLocal", api_db)
        bm25_module.invalidate_bm25_cache()
        search = bm25_module.BM25Search()
        store = PgVectorStore(session_factory=api_db)
        query_vec = embedding.embed(["học bổng"])[0]

        def hits():
            return {r["document_id"] for r in search.search("học bổng", top_k=5)}

        def vector_hits():
            return {r["document_id"] for r in store.search(query_vec, top_k=5)}

        assert "d-hb" in hits() and "d-hb" in vector_hits()
        # PATCH tắt nhóm: route hủy snapshot BM25, vector search tự lọc theo nhóm đang bật.
        assert client.patch(f"/api/datasets/{ds_id}", json={"enabled": False}).status_code == 200
        assert "d-hb" not in hits() and "d-hb" not in vector_hits()
        assert client.patch(f"/api/datasets/{ds_id}", json={"enabled": True}).status_code == 200
        assert "d-hb" in hits() and "d-hb" in vector_hits()
    finally:
        client.cookies.clear()


def test_dataset_parse_returns_parse_job_items(login_admin, api_db, monkeypatch):
    from datetime import datetime, timezone

    from app.api import routes as routes_module
    from app.ingestion.jobs import ParseJob

    created = datetime.now(timezone.utc)
    job = ParseJob(
        id="job-1", kind="parse", status="queued", document_id="doc-1",
        file_name="a.md", parser_name="text", dataset_id="ds-1", created_at=created,
    )
    monkeypatch.setattr(
        routes_module.ingestion_pipeline,
        "enqueue_dataset_parse",
        lambda dataset_id: {"jobs": [job], "skipped_edited": 1, "skipped_busy": 2},
    )
    login_admin(client)
    try:
        response = client.post("/api/datasets/ds-1/parse")
        assert response.status_code == 200, response.text
        body = response.json()
        assert body["skipped_edited"] == 1
        assert body["skipped_busy"] == 2
        [item] = body["jobs"]
        assert item["id"] == "job-1"
        assert item["kind"] == "parse"
        assert item["file_name"] == "a.md"
        assert item["dataset_id"] == "ds-1"
        assert item["document_id"] == "doc-1"
        assert item["created_at"]
        assert item["progress"] == 0
    finally:
        client.cookies.clear()


def test_dataset_chunk_parse_validation(login_admin, api_db):
    login_admin(client)
    try:
        assert client.post("/api/datasets/missing/chunk").status_code == 404
        assert client.post("/api/datasets/missing/parse").status_code == 404
        response = client.post("/api/retrieval/test", json={"query": "học phí", "dataset_ids": ["ds-1"]})
        assert response.status_code == 200
        assert response.json()["retrieval_debug"].get("dataset_ids") == ["ds-1"]
    finally:
        client.cookies.clear()
