"""API GĐ3c theo Chương 2: CN01 mã SV + ứng dụng vỏ, CN03, CN04, CN06, CN07/CN08, CN09, CN13."""

import json
import time
from datetime import date, datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from app.api import routes
from app.cache import answer_cache
from app.core import user_auth
from app.core.config import settings
from app.core.student_identity import parse_student_code, shell_signature
from app.db.models import (
    AnswerCache,
    Audience,
    Chunk,
    Conversation,
    Dataset,
    Document,
    Message,
    SuggestedQuestion,
    User,
)
from app.main import app

PASSWORD = "mat-khau-sinh-vien-1"


def _seed_student(session_factory, code="B21DCCN567", cohort="D21", major="CN") -> str:
    with session_factory() as session:
        user = User(
            id=f"u-{code}",
            student_code=code,
            full_name="Nguyễn Văn A",
            password_hash=user_auth.hash_password(PASSWORD),
            auth_source="password",
            cohort=cohort,
            major=major,
        )
        session.add(user)
        session.commit()
        return user.id


def _seed_documents(session_factory) -> None:
    with session_factory() as session:
        session.add(Dataset(id="g1", name="Học phí", department="Phòng Tài chính", enabled=True))
        for doc_id in ("d-old", "d-new"):
            session.add(
                Document(id=doc_id, dataset_id="g1", source_path=f"{doc_id}.md", content_hash=doc_id, status="active", title=doc_id)
            )
            session.add(
                Chunk(
                    id=f"{doc_id}::chunk-0",
                    document_id=doc_id,
                    chunk_index=0,
                    text=f"Học phí theo {doc_id}.",
                    search_text=f"Học phí theo {doc_id}.",
                    vector_id=f"v-{doc_id}",
                    chunk_metadata={"source_name": f"{doc_id}.md", "section_path": "Điều 1"},
                )
            )
        session.commit()


def _student_client(code="B21DCCN567") -> TestClient:
    client = TestClient(app)
    response = client.post("/api/auth/student-login", json={"student_code": code, "password": PASSWORD})
    assert response.status_code == 200, response.text
    return client


def test_parse_student_code() -> None:
    assert parse_student_code("b21dccn567") == ("D21", "CN")
    assert parse_student_code("admin") == (None, None)


def test_student_login_by_code(api_db) -> None:
    _seed_student(api_db)
    client = TestClient(app)

    ok = client.post("/api/auth/student-login", json={"student_code": " b21dccn567 ", "password": PASSWORD})
    assert ok.status_code == 200
    assert ok.json()["user"]["cohort"] == "D21"
    me = client.get("/api/auth/me").json()
    assert me["authenticated"] is True and me["user"]["student_code"] == "B21DCCN567"

    wrong = TestClient(app).post("/api/auth/student-login", json={"student_code": "B21DCCN567", "password": "sai"})
    assert wrong.status_code == 401


def _shell_body(timestamp: int, nonce: str = "nonce-0123456789abcdef", name: str = "Trần Thị B") -> dict:
    body = {"student_code": "B22DCAT001", "full_name": name, "timestamp": timestamp, "nonce": nonce}
    body["signature"] = shell_signature(body["student_code"], name, timestamp, nonce, "shell-secret")
    return body


def test_shell_login_creates_student_from_signed_identity(api_db, monkeypatch) -> None:
    monkeypatch.setattr(settings, "shell_shared_secret", "shell-secret")
    body = _shell_body(int(time.time()))

    response = TestClient(app).post("/api/auth/shell", json=body)

    assert response.status_code == 200
    user = response.json()["user"]
    assert (user["auth_source"], user["cohort"], user["major"]) == ("shell", "D22", "AT")
    forged = TestClient(app).post("/api/auth/shell", json={**body, "full_name": "Người khác"})
    assert forged.status_code == 401


def test_shell_identity_nonce_cannot_be_replayed(api_db, monkeypatch) -> None:
    monkeypatch.setattr(settings, "shell_shared_secret", "shell-secret")
    body = _shell_body(int(time.time()))

    assert TestClient(app).post("/api/auth/shell", json=body).status_code == 200
    assert TestClient(app).post("/api/auth/shell", json=body).status_code == 401


def test_shell_identity_older_than_60s_is_rejected(api_db, monkeypatch) -> None:
    monkeypatch.setattr(settings, "shell_shared_secret", "shell-secret")

    stale = TestClient(app).post("/api/auth/shell", json=_shell_body(int(time.time()) - 61))
    fresh = TestClient(app).post("/api/auth/shell", json=_shell_body(int(time.time()) - 50))

    assert settings.shell_token_max_age_seconds == 60
    assert stale.status_code == 401
    assert fresh.status_code == 200


def test_forged_signature_does_not_burn_nonce(api_db, monkeypatch) -> None:
    monkeypatch.setattr(settings, "shell_shared_secret", "shell-secret")
    body = _shell_body(int(time.time()))

    forged = TestClient(app).post("/api/auth/shell", json={**body, "signature": "0" * 64})
    real = TestClient(app).post("/api/auth/shell", json=body)

    assert forged.status_code == 401
    assert real.status_code == 200


def test_chat_requires_login_without_flag(api_db) -> None:
    for path in ("/api/chat", "/api/chat/stream"):
        response = TestClient(app).post(path, json={"message": "Học phí là bao nhiêu?"})
        assert response.status_code == 401


def test_chat_rejects_admin_cookie_without_student_session(api_db, admin_client) -> None:
    for path in ("/api/chat", "/api/chat/stream"):
        response = admin_client.post(path, json={"message": "Học phí là bao nhiêu?"})
        assert response.status_code == 401
        assert response.json()["detail"] == routes.CHAT_LOGIN_REQUIRED_DETAIL

    with api_db() as session:
        assert session.scalars(select(Conversation)).all() == []


def test_feedback_only_on_own_assistant_message(api_db) -> None:
    user_id = _seed_student(api_db)
    _seed_student(api_db, code="B21DCCN568")
    with api_db() as session:
        session.add(Conversation(id="c1", user_id=user_auth.user_owner_key(user_id), title="Học phí"))
        session.add(Message(id="m-q", conversation_id="c1", role="user", content="Học phí?"))
        session.add(Message(id="m-a", conversation_id="c1", role="assistant", content="Thu theo tín chỉ [1].", answer_status="answered"))
        session.commit()

    owner = _student_client()
    first = owner.post("/api/messages/m-a/feedback", json={"rating": "not_helpful", "comment": "Thiếu mức thu"})
    again = owner.post("/api/messages/m-a/feedback", json={"rating": "helpful"})
    assert first.status_code == 200 and again.status_code == 200
    assert again.json()["id"] == first.json()["id"]
    assert owner.post("/api/messages/m-q/feedback", json={"rating": "helpful"}).status_code == 422
    assert _student_client("B21DCCN568").post("/api/messages/m-a/feedback", json={"rating": "helpful"}).status_code == 404
    assert TestClient(app).post("/api/messages/m-a/feedback", json={"rating": "helpful"}).status_code == 401


def test_admin_feedback_list_filters(api_db, admin_client) -> None:
    user_id = _seed_student(api_db)
    with api_db() as session:
        session.add(Conversation(id="c1", user_id=user_auth.user_owner_key(user_id), title="x"))
        session.add(Message(id="m-q", conversation_id="c1", role="user", content="Câu hỏi?"))
        session.add(Message(id="m-a", conversation_id="c1", role="assistant", content="Chưa tìm thấy.", answer_status="no_context"))
        session.commit()

    data = admin_client.get("/api/admin/feedback", params={"answer_status": "no_context"}).json()
    assert data["total"] == 1
    assert data["items"][0]["question"] == "Câu hỏi?"
    assert admin_client.get("/api/admin/feedback", params={"answer_status": "answered"}).json()["total"] == 0


def _pass_suggested_questions(session_factory) -> None:
    """Đánh dấu mọi câu hỏi phổ biến đã chạy thử đạt (test không xét bước chạy thử)."""
    with session_factory() as session:
        for item in session.scalars(select(SuggestedQuestion)):
            item.check_status = "passed"
        session.commit()


def test_suggested_questions_flow(api_db, admin_client) -> None:
    created = admin_client.post("/api/admin/suggested-questions", json={"question": "Học phí kỳ này bao nhiêu?"})
    assert created.status_code == 201
    question_id = created.json()["id"]
    _pass_suggested_questions(api_db)

    public = TestClient(app)
    assert public.post(f"/api/suggested-questions/{question_id}/ask").status_code == 204
    items = public.get("/api/suggested-questions").json()
    assert items[0]["ask_count"] == 1
    admin_client.patch(f"/api/admin/suggested-questions/{question_id}", json={"is_active": False})
    assert public.get("/api/suggested-questions").json() == []


def test_document_metadata_and_audiences(api_db, admin_client) -> None:
    _seed_documents(api_db)
    bad = admin_client.patch(
        "/api/documents/d-old/metadata", json={"issued_date": "2026-09-01", "expiry_date": "2026-08-01"}
    )
    assert bad.status_code == 422

    response = admin_client.patch(
        "/api/documents/d-old/metadata",
        json={"source": "Phòng Tài chính", "issued_date": "2026-09-01", "audiences": [{"cohort": "d21", "major": "cn"}]},
    )
    assert response.status_code == 200
    data = response.json()
    assert data["audiences"] == [{"cohort": "D21", "major": "CN", "chunk_id": None}]
    assert data["uploaded_by"] is not None


def _cache_answer(session_factory, chunk_id: str, group_id: str = "g1", question: str = "học phí") -> int:
    with session_factory() as session:
        epoch = session.get(Dataset, group_id).cache_epoch
        stored = answer_cache.store(
            session,
            question_text=question,
            rewritten_question=question,
            cohort="D21",
            major="CN",
            answer="Theo bản cũ [1].",
            sources=[{"citation_id": 1, "chunk_id": chunk_id, "excerpt": "Học phí."}],
            related_questions=[],
            epochs_before={group_id: epoch},
        )
        session.commit()
    assert stored is True
    return epoch


def _fake_store_upload(monkeypatch, api_db, names: list[str]) -> None:
    """Thay `store_upload` bằng bản ghi tài liệu `processing` có id cố định `d-v2`."""

    def store(filename, content, *, dataset_id, title, audiences, **options):
        names.append(filename)
        with api_db() as session:
            session.add(
                Document(
                    id="d-v2", dataset_id=dataset_id, source_path=f"data/{filename}", file_name=filename,
                    content_hash="h-v2", status="processing", title=title,
                )
            )
            for item in audiences:
                session.add(Audience(id=f"a-{item['cohort']}-{item['major']}", document_id="d-v2", cohort=item["cohort"], major=item["major"]))
            session.commit()
        return {"id": "d-v2", "dataset_id": dataset_id, "title": title, "file_name": filename,
                "source_path": f"data/{filename}", "status": "processing"}

    monkeypatch.setattr(routes.ingestion_pipeline, "store_upload", store)


def _store_version(admin_client, supersedes_id="d-old", file_name="moi.md", audiences="[]"):
    return admin_client.post(
        "/api/documents/store",
        files={"file": (file_name, b"# Moi\n", "text/markdown")},
        data={
            "dataset_id": "g1", "title": "Bản mới", "issued_date": "2026-09-01",
            "supersedes_id": supersedes_id, "audiences": audiences,
        },
    )


def _chunk_document(session_factory, document_id: str) -> None:
    from app.db.repositories import ChunkRecord, replace_document_chunks

    with session_factory() as session:
        replace_document_chunks(
            session,
            session.get(Document, document_id),
            [ChunkRecord(id=f"{document_id}::c0", document_id=document_id, chunk_index=0, text="Nội dung mới.", vector_id=f"v-{document_id}")],
        )
        session.commit()


def test_version_upload_then_chunk_activates_in_one_transaction(api_db, admin_client, monkeypatch) -> None:
    _seed_documents(api_db)
    _fake_store_upload(monkeypatch, api_db, [])
    epoch = _cache_answer(api_db, "d-old::chunk-0")

    response = _store_version(admin_client)

    assert response.status_code == 201, response.text
    assert (response.json()["version"], response.json()["supersedes_id"]) == (2, "d-old")
    with api_db() as session:
        assert session.get(Document, "d-v2").status == "processing"
        assert session.get(Document, "d-old").status == "active"
        assert len(session.scalars(select(AnswerCache)).all()) == 1
    assert admin_client.get("/api/documents/d-old/metadata").json()["superseded_by_id"] == "d-v2"

    _chunk_document(api_db, "d-v2")

    with api_db() as session:
        new = session.get(Document, "d-v2")
        assert (new.status, new.version) == ("active", 2)
        assert session.get(Document, "d-old").status == "superseded"
        assert session.scalars(select(AnswerCache)).all() == []
        assert session.get(Dataset, "g1").cache_epoch == epoch + 1


def test_version_chunk_failure_keeps_old_active(api_db, admin_client, monkeypatch) -> None:
    from app.db.repositories import ChunkRecord, replace_document_chunks

    _seed_documents(api_db)
    _fake_store_upload(monkeypatch, api_db, [])
    assert _store_version(admin_client).status_code == 201

    with api_db() as session:
        document = session.get(Document, "d-v2")
        bad = ChunkRecord(id="d-v2::c0", document_id="d-v2", chunk_index=0, text="a", vector_id="v1")
        with pytest.raises(Exception):
            replace_document_chunks(session, document, [bad, bad])
        session.rollback()

    with api_db() as session:
        assert session.get(Document, "d-old").status == "active"
        assert session.get(Document, "d-v2").status == "processing"


def test_rechunk_activates_pending_version(api_db, admin_client, monkeypatch) -> None:
    _seed_documents(api_db)
    _fake_store_upload(monkeypatch, api_db, [])
    assert _store_version(admin_client).status_code == 201

    _chunk_document(api_db, "d-v2")
    _chunk_document(api_db, "d-v2")

    with api_db() as session:
        assert session.get(Document, "d-old").status == "superseded"
        assert session.get(Document, "d-v2").status == "active"


def test_move_pending_version_is_409(api_db, admin_client, monkeypatch) -> None:
    _seed_documents(api_db)
    _fake_store_upload(monkeypatch, api_db, [])
    with api_db() as session:
        session.add(Dataset(id="g2", name="Khác", department="Phòng", enabled=True))
        session.commit()
    assert _store_version(admin_client).status_code == 201

    response = admin_client.post("/api/documents/move", json={"document_ids": ["d-v2"], "dataset_id": "g2"})

    assert response.status_code == 409
    assert "không chuyển nhóm" in response.json()["detail"]


def test_second_pending_version_is_409(api_db, admin_client, monkeypatch) -> None:
    _seed_documents(api_db)
    _fake_store_upload(monkeypatch, api_db, [])
    assert _store_version(admin_client).status_code == 201

    again = _store_version(admin_client)

    assert again.status_code == 409
    assert "Mỗi lần chỉ một bản thay" in again.json()["detail"]


def test_version_with_different_audience_is_422(api_db, admin_client, monkeypatch) -> None:
    _seed_documents(api_db)
    names: list[str] = []
    _fake_store_upload(monkeypatch, api_db, names)
    with api_db() as session:
        session.add(Audience(id="a-old", document_id="d-old", cohort="D21", major="CN"))
        session.commit()

    different = _store_version(admin_client, audiences='[{"cohort":"d22","major":"cn"}]')
    same = _store_version(admin_client, audiences='[{"cohort":"d21","major":"cn"}]')

    assert different.status_code == 422
    assert "Đối tượng áp dụng khác bản cũ" in different.json()["detail"]
    assert same.status_code == 201
    assert len(names) == 1


def test_version_checks_old_document_state(api_db, admin_client, monkeypatch) -> None:
    _seed_documents(api_db)
    _fake_store_upload(monkeypatch, api_db, [])
    with api_db() as session:
        session.get(Document, "d-new").status = "superseded"
        session.add(Dataset(id="g2", name="Khác", department="Phòng", enabled=True))
        session.commit()

    assert _store_version(admin_client, supersedes_id="missing").status_code == 404
    assert _store_version(admin_client, supersedes_id="d-new").status_code == 409
    other = admin_client.post(
        "/api/documents/store",
        files={"file": ("moi.md", b"# Moi\n", "text/markdown")},
        data={"dataset_id": "g2", "title": "Bản mới", "issued_date": "2026-09-01", "supersedes_id": "d-old"},
    )
    assert other.status_code == 422


def test_version_same_file_name_gets_version_suffix(api_db, admin_client, monkeypatch) -> None:
    _seed_documents(api_db)
    names: list[str] = []
    _fake_store_upload(monkeypatch, api_db, names)

    response = _store_version(admin_client, file_name="d-old.md")

    assert response.status_code == 201, response.text
    assert names == ["d-old-v2.md"]


def test_new_document_in_group_invalidates_group_cache(api_db) -> None:
    _seed_documents(api_db)
    with api_db() as session:
        session.add(Dataset(id="g2", name="Khác", department="Phòng", enabled=True))
        session.add(Document(id="d-h", dataset_id="g2", source_path="d-h.md", content_hash="h", status="active", title="h"))
        session.add(Chunk(id="d-h::chunk-0", document_id="d-h", chunk_index=0, text="x", search_text="x", vector_id="v-h"))
        session.add(Document(id="d-fresh", dataset_id="g1", source_path="d-fresh.md", content_hash="f", status="processing", title="f"))
        session.commit()
    epoch = _cache_answer(api_db, "d-old::chunk-0")
    _cache_answer(api_db, "d-h::chunk-0", group_id="g2", question="khác")

    _chunk_document(api_db, "d-fresh")

    with api_db() as session:
        remaining = session.scalars(select(AnswerCache)).all()
        assert [entry.question_text for entry in remaining] == ["khác"]
        assert session.get(Dataset, "g1").cache_epoch == epoch + 1
        assert session.get(Dataset, "g2").cache_epoch == 0


def test_delete_document_invalidates_group_cache(api_db) -> None:
    from app.db.repositories import delete_document

    _seed_documents(api_db)
    _cache_answer(api_db, "d-old::chunk-0")

    with api_db() as session:
        delete_document(session, "d-new")
        session.commit()

    with api_db() as session:
        assert session.scalars(select(AnswerCache)).all() == []


def test_move_document_invalidates_both_groups(api_db) -> None:
    from app.db.repositories import apply_document_move

    _seed_documents(api_db)
    with api_db() as session:
        session.add(Dataset(id="g2", name="Khác", department="Phòng", enabled=True))
        session.add(Document(id="d-h", dataset_id="g2", source_path="d-h.md", content_hash="h", status="active", title="h"))
        session.add(Chunk(id="d-h::chunk-0", document_id="d-h", chunk_index=0, text="x", search_text="x", vector_id="v-h"))
        session.commit()
    _cache_answer(api_db, "d-old::chunk-0")
    _cache_answer(api_db, "d-h::chunk-0", group_id="g2", question="khác")

    with api_db() as session:
        apply_document_move(session, session.get(Document, "d-new"), "g2", "data/d-new.md")
        session.commit()

    with api_db() as session:
        assert session.scalars(select(AnswerCache)).all() == []
        assert (session.get(Dataset, "g1").cache_epoch, session.get(Dataset, "g2").cache_epoch) == (1, 1)


def test_group_invalidation_bumps_epoch_before_delete(api_db) -> None:
    _seed_documents(api_db)
    epoch = _cache_answer(api_db, "d-old::chunk-0")

    with api_db() as session:
        assert answer_cache.invalidate_groups(session, ["g1"]) == 1
        stale = answer_cache.store(
            session, question_text="q", rewritten_question="q", cohort="D21", major="CN", answer="a [1]",
            sources=[{"citation_id": 1, "chunk_id": "d-old::chunk-0", "excerpt": "x"}],
            related_questions=[], epochs_before={"g1": epoch},
        )
        assert stale is False


def test_soft_delete_endpoint_hard_deletes_and_returns_snapshot(api_db, admin_client, monkeypatch) -> None:
    import app.ingestion.pipeline as pipeline_module

    _seed_documents(api_db)
    monkeypatch.setattr(pipeline_module, "SessionLocal", api_db)
    monkeypatch.setattr(pipeline_module, "invalidate_bm25_cache", lambda: None)

    missing = admin_client.post("/api/documents/missing/soft-delete")
    assert missing.status_code == 404

    response = admin_client.post("/api/documents/d-new/soft-delete")
    assert response.status_code == 200, response.text
    payload = response.json()
    assert payload["id"] == "d-new"
    assert payload["status"] == "active"

    with api_db() as session:
        assert session.get(Document, "d-new") is None
        assert session.scalars(select(Chunk).where(Chunk.document_id == "d-new")).all() == []


def test_delete_replacement_restores_previous_version_for_supersede(api_db, admin_client, monkeypatch) -> None:
    import app.ingestion.pipeline as pipeline_module

    _seed_documents(api_db)
    monkeypatch.setattr(pipeline_module, "SessionLocal", api_db)
    monkeypatch.setattr(pipeline_module, "invalidate_bm25_cache", lambda: None)

    _fake_store_upload(monkeypatch, api_db, [])
    assert _store_version(admin_client).status_code == 201
    _chunk_document(api_db, "d-v2")
    assert admin_client.delete("/api/documents/d-old").status_code == 409
    assert admin_client.post("/api/documents/d-old/soft-delete").status_code == 409

    with api_db() as session:
        epoch_before = session.get(Dataset, "g1").cache_epoch

    removed = admin_client.delete("/api/documents/d-v2")
    assert removed.status_code == 200, removed.text
    with api_db() as session:
        old_doc = session.get(Document, "d-old")
        assert old_doc is not None and old_doc.status == "active"
        assert session.get(Dataset, "g1").cache_epoch == epoch_before + 1

    # Bản cũ thay lại được; xóa bản thay đang xử lý thì bản cũ vẫn hiệu lực.
    assert _store_version(admin_client).status_code == 201
    assert admin_client.delete("/api/documents/d-v2").status_code == 200
    with api_db() as session:
        assert session.get(Document, "d-old").status == "active"
        assert session.get(Document, "d-v2") is None


def test_cache_store_skips_when_epoch_changed_and_lookup_rebuilds_sources(api_db) -> None:
    _seed_documents(api_db)
    source = [{"citation_id": 1, "chunk_id": "d-new::chunk-0", "excerpt": "Học phí theo d-new."}]
    with api_db() as session:
        stale = answer_cache.store(
            session, question_text="q", rewritten_question="học phí", cohort="D21", major="CN",
            answer="a [1]", sources=source, related_questions=["Có miễn giảm không?"], epochs_before={"g1": 99},
        )
        assert stale is False
        assert answer_cache.store(
            session, question_text="q", rewritten_question="học phí", cohort="D21", major="CN",
            answer="a [1]", sources=source, related_questions=["Có miễn giảm không?"], epochs_before={"g1": 0},
        )
        session.commit()

        hit = answer_cache.lookup(session, "Học   PHÍ", "d21", "cn")
        assert hit is not None and hit.sources[0]["source_name"] == "d-new.md"
        assert hit.related_questions == ["Có miễn giảm không?"]
        # Khác ngành → không dùng chung đệm (QT4).
        assert answer_cache.lookup(session, "học phí", "D21", "AT") is None


def test_cache_expiry_follows_earliest_source_expiry() -> None:
    now = datetime(2026, 11, 26, 3, 0, tzinfo=timezone.utc)
    expires = answer_cache.compute_expires_at(now, [date(2026, 11, 28)])
    # 00:00 ngày 29/11 giờ VN = 17:00 UTC ngày 28/11.
    assert expires == datetime(2026, 11, 28, 17, 0, tzinfo=timezone.utc)
    assert answer_cache.compute_expires_at(now, []) == now + timedelta(days=settings.cache_ttl_days)


def test_source_detail_returns_document_info(api_db, student_client, admin_client) -> None:
    _seed_documents(api_db)
    assert TestClient(app).get("/api/sources/d-new::chunk-0").status_code == 401
    for test_client in (student_client, admin_client):
        response = test_client.get("/api/sources/d-new::chunk-0")
        assert response.status_code == 200
        assert response.json()["document_title"] == "d-new"
        assert test_client.get("/api/sources/khong-co").status_code == 404


def test_knowledge_group_single_default(api_db, admin_client) -> None:
    with api_db() as session:
        session.add_all([Dataset(id="a", name="A", enabled=True), Dataset(id="b", name="B", enabled=True)])
        session.commit()
    admin_client.patch("/api/knowledge-groups/a", json={"is_default": True, "department": "Phòng CTSV"})
    admin_client.patch("/api/knowledge-groups/b", json={"is_default": True})
    groups = {g["id"]: g for g in admin_client.get("/api/knowledge-groups").json()}
    assert groups["a"]["is_default"] is False and groups["b"]["is_default"] is True
    assert groups["a"]["department"] == "Phòng CTSV"


@pytest.fixture
def admin_client(login_admin, api_db):
    return login_admin(TestClient(app))


def test_stream_stores_then_serves_cached_answer(api_db, monkeypatch) -> None:
    import json as _json

    from app.api import routes
    from app.generation.answer_control import ADVISORY
    from app.generation.rag_chain import PreparedQuery
    from app.llm import CONTENT_DELTA, StreamDelta

    _seed_documents(api_db)
    _seed_student(api_db)
    calls = {"retrieve": 0}
    context = {"chunk_id": "d-new::chunk-0", "document_id": "d-new", "source_name": "d-new.md", "text": "Học phí theo d-new."}

    def fake_prepare(question, history=None, budget=None, user_context=None):
        yield {"prepared": PreparedQuery(question, "học phí", {}, {"allowed": True}, None, user_context)}

    def fake_answer_context(prepared, top_k=4, dataset_ids=None, budget=None):
        calls["retrieve"] += 1
        yield {"result": prepared.result(contexts=[context], retrieval_debug={}, strong_context=True)}

    def fake_stream(question, contexts, history=None, provider=None, budget=None, reasoning_effort=None, user_context=None):
        yield StreamDelta(kind=CONTENT_DELTA, text="Thu theo tín chỉ [1].")

    monkeypatch.setattr(routes.rag_chain, "iter_prepare_query", fake_prepare)
    monkeypatch.setattr(routes.rag_chain, "iter_answer_context", fake_answer_context)
    monkeypatch.setattr(routes, "stream_answer_deltas_with_llm", fake_stream)
    client = _student_client()

    def ask() -> dict:
        response = client.post("/api/chat/stream", json={"message": "Học phí thế nào?"})
        events = [_json.loads(line) for line in response.text.splitlines() if line.strip()]
        return events[-1]

    first, second = ask(), ask()

    assert first["from_cache"] is False and first["answer_status"] == "answered"
    # QT5: câu hỏi chạm chủ đề học phí → khuyến cáo có trong câu trả lời lẫn trong đệm.
    assert second["from_cache"] is True
    assert second["answer"] == "Thu theo tín chỉ [1]." + ADVISORY
    assert first["answer"] == second["answer"]
    assert second["sources"][0]["document_title"] == "d-new"
    assert calls["retrieve"] == 1
    with api_db() as session:
        assistants = session.scalars(select(Message).where(Message.role == "assistant").order_by(Message.created_at)).all()
        assert [m.from_cache for m in assistants] == [False, True]
        assert assistants[0].latency_ms is not None and assistants[0].ttft_ms is not None


# ==========================================
# Hợp đồng bổ sung cho FE GĐ4 (UC03 b4, UC06 b5, UC07, CN04, CN09, mục 2.7.1)
# ==========================================
def _fake_rag(monkeypatch) -> None:
    from app.api import routes
    from app.generation.rag_chain import PreparedQuery
    from app.llm import CONTENT_DELTA, StreamDelta

    context = {"chunk_id": "d-new::chunk-0", "document_id": "d-new", "source_name": "d-new.md", "text": "Học phí theo d-new."}

    def fake_prepare(question, history=None, budget=None, user_context=None):
        yield {"prepared": PreparedQuery(question, "học phí", {}, {"allowed": True}, None, user_context)}

    def fake_answer_context(prepared, top_k=4, dataset_ids=None, budget=None):
        yield {"result": prepared.result(contexts=[context], retrieval_debug={}, strong_context=True)}

    def fake_stream(question, contexts, history=None, provider=None, budget=None, reasoning_effort=None, user_context=None):
        yield StreamDelta(kind=CONTENT_DELTA, text="Thu theo tín chỉ [1].")

    monkeypatch.setattr(routes.rag_chain, "iter_prepare_query", fake_prepare)
    monkeypatch.setattr(routes.rag_chain, "iter_answer_context", fake_answer_context)
    monkeypatch.setattr(routes, "stream_answer_deltas_with_llm", fake_stream)


def test_stream_done_has_message_id_and_history_shows_rating(api_db, monkeypatch) -> None:
    import json as _json

    _seed_documents(api_db)
    _seed_student(api_db)
    _fake_rag(monkeypatch)
    client = _student_client()

    response = client.post("/api/chat/stream", json={"message": "Học phí thế nào?"})
    done = [_json.loads(line) for line in response.text.splitlines() if line.strip()][-1]
    assert done["type"] == "done" and done["message_id"]

    assert client.post(f"/api/messages/{done['message_id']}/feedback", json={"rating": "not_helpful"}).status_code == 200
    detail = client.get(f"/api/conversations/{done['conversation_id']}").json()
    assistant = [m for m in detail["messages"] if m["role"] == "assistant"][0]
    assert assistant["id"] == done["message_id"]
    assert assistant["rating"] == "not_helpful" and assistant["answer_status"] == "answered"
    assert assistant["from_cache"] is False and isinstance(assistant["related_questions"], list)


def test_suggested_question_has_group_name(api_db, admin_client) -> None:
    _seed_documents(api_db)
    created = admin_client.post("/api/admin/suggested-questions", json={"question": "Học phí kỳ này bao nhiêu?", "group_id": "g1"})
    assert created.json()["group_name"] == "Học phí"
    _pass_suggested_questions(api_db)
    items = TestClient(app).get("/api/suggested-questions").json()
    assert items[0]["group_name"] == "Học phí"


def test_suggested_questions_round_robin_groups_and_prefix_diversity(api_db, admin_client) -> None:
    with api_db() as session:
        session.add_all(
            [
                Dataset(id="g-qc", name="Quy chế - Quy định", department="Phòng Giáo vụ", enabled=True),
                Dataset(id="g-hv", name="Thông báo học vụ", department="Phòng Giáo vụ", enabled=True),
                Dataset(id="g-off", name="Nhóm đã tắt", department="Phòng Giáo vụ", enabled=False),
            ]
        )
        session.commit()

    # Hai câu thuộc nhóm Quy chế, một câu Học vụ, một câu thuộc nhóm tắt, ba câu chưa gắn nhóm trùng cụm đầu.
    q1 = admin_client.post("/api/admin/suggested-questions", json={"question": "Chuẩn đầu ra tiếng Anh bao nhiêu điểm?", "group_id": "g-qc"}).json()
    admin_client.post("/api/admin/suggested-questions", json={"question": "Khi nào sinh viên bị cảnh báo học tập?", "group_id": "g-qc"})
    q_hv = admin_client.post("/api/admin/suggested-questions", json={"question": "Lịch đăng ký thi TOEIC quốc tế thế nào?", "group_id": "g-hv"}).json()
    admin_client.post("/api/admin/suggested-questions", json={"question": "Câu thuộc nhóm đã tắt không được hiện?", "group_id": "g-off"})
    admin_client.post("/api/admin/suggested-questions", json={"question": "Học viện Công nghệ Bưu chính Viễn thông là trường công lập hay tư thục?"})
    admin_client.post("/api/admin/suggested-questions", json={"question": "Học viện Công nghệ Bưu chính Viễn thông được thành lập vào ngày nào?"})
    admin_client.post("/api/admin/suggested-questions", json={"question": "Cơ sở đào tạo Hà Nội nằm ở đâu?"})
    _pass_suggested_questions(api_db)

    public = TestClient(app)
    for _ in range(3):
        public.post(f"/api/suggested-questions/{q_hv['id']}/ask")
    public.post(f"/api/suggested-questions/{q1['id']}/ask")

    items = public.get("/api/suggested-questions", params={"limit": 4}).json()
    assert len(items) == 4
    # Lượt 1 lấy mỗi nhóm đang bật 1 câu theo ask_count cao nhất, lượt 2 lấy câu thứ 2 của g-qc, cuối cùng mới bù câu không nhóm gọn nhất.
    assert [item["group_id"] for item in items[:3]] == ["g-hv", "g-qc", "g-qc"]
    assert items[3]["group_id"] is None
    assert items[3]["question"] == "Cơ sở đào tạo Hà Nội nằm ở đâu?"
    assert all(item["group_id"] != "g-off" for item in items)


def test_suggested_questions_follow_group_toggle_via_api(api_db, admin_client) -> None:
    """Tắt nhóm qua PATCH thì câu hỏi phổ biến của nhóm bị ẩn, bật lại thì hiện lại."""
    with api_db() as session:
        session.add(Dataset(id="g-tv", name="Thư viện", department="Phòng Giáo vụ", enabled=True))
        session.commit()
    admin_client.post("/api/admin/suggested-questions", json={"question": "Giờ mở cửa thư viện thế nào?", "group_id": "g-tv"})
    _pass_suggested_questions(api_db)

    def shown() -> list[str | None]:
        return [item["group_id"] for item in TestClient(app).get("/api/suggested-questions").json()]

    assert shown() == ["g-tv"]
    assert admin_client.patch("/api/datasets/g-tv", json={"enabled": False}).status_code == 200
    assert shown() == []
    assert admin_client.patch("/api/datasets/g-tv", json={"enabled": True}).status_code == 200
    assert shown() == ["g-tv"]


def test_seed_suggested_questions_matches_groups_and_replaces(api_db) -> None:
    import json

    from scripts.seed_suggested_questions import DEFAULT_SEED_PATH, seed_questions

    with api_db() as session:
        session.add_all(
            [
                Dataset(id="ds-qc", name="Quy chế - Quy định", department="Phòng Giáo vụ", enabled=True),
                Dataset(id="ds-ct", name="Chương trình đào tạo", department="Phòng Giáo vụ", enabled=True),
                Dataset(id="ds-tb", name="Thông báo học vụ", department="Phòng Giáo vụ", enabled=True),
                Dataset(id="ds-st", name="Sổ tay sinh viên", department="Phòng CTCT&SV", enabled=True),
            ]
        )
        session.commit()

        seed_questions(session, [{"question": "Câu cũ không nhóm cần thay?"}], limit=12)
        default_items = json.loads(DEFAULT_SEED_PATH.read_text(encoding="utf-8"))
        added, _ = seed_questions(session, default_items, limit=12, replace=True)
        assert added == 12
        # Câu mới nạp ở trạng thái đang kiểm tra, chưa hiện cho sinh viên.
        assert {item.check_status for item in session.scalars(select(SuggestedQuestion))} == {"pending"}

    assert TestClient(app).get("/api/suggested-questions").json() == []
    _pass_suggested_questions(api_db)
    items = TestClient(app).get("/api/suggested-questions", params={"limit": 4}).json()
    assert len(items) == 4
    assert {item["group_id"] for item in items} == {"ds-qc", "ds-ct", "ds-tb", "ds-st"}


def test_document_list_has_business_metadata_and_chunk_counts(api_db, admin_client) -> None:
    _seed_documents(api_db)
    admin_client.patch(
        "/api/documents/d-old/metadata",
        json={"issued_date": "2026-08-01", "audiences": [{"cohort": "D24"}]},
    )
    docs = {d["id"]: d for d in admin_client.get("/api/documents").json()["documents"]}
    assert docs["d-old"]["issued_date"] == "2026-08-01" and docs["d-old"]["version"] == 1
    assert docs["d-old"]["audiences"] == [{"cohort": "D24", "major": None}]

    chunks = admin_client.get("/api/documents/d-old/chunks").json()
    assert chunks["strategy_counts"] == {"legal": 1}
    assert chunks["chunks"][0]["chunk_strategy"] == "legal"


def _add_fixed_chunks(session_factory, doc_id: str, count: int) -> None:
    with session_factory() as session:
        for index in range(count):
            session.add(
                Chunk(
                    id=f"{doc_id}::fixed-{index}",
                    document_id=doc_id,
                    chunk_index=index,
                    text=f"Đoạn cố định {index}.",
                    search_text=f"Đoạn cố định {index}.",
                    vector_id=f"vf-{doc_id}-{index}",
                    chunk_strategy="fixed",
                    start_offset=index * 10,
                    end_offset=index * 10 + 9,
                    chunk_metadata={"source_name": f"{doc_id}.md"},
                )
            )
        session.commit()


def test_admin_counts_only_legal_chunks_and_lists_each_strategy(api_db, admin_client) -> None:
    _seed_documents(api_db)
    _add_fixed_chunks(api_db, "d-old", 3)
    with api_db() as session:
        # Tài liệu chưa chia đoạn vẫn phải có trong danh sách.
        session.add(Document(id="d-empty", dataset_id="g1", source_path="d-empty.md", content_hash="e", status="needs_review"))
        session.commit()

    docs = {d["id"]: d for d in admin_client.get("/api/documents").json()["documents"]}
    assert docs["d-old"]["chunk_count"] == 1
    assert docs["d-empty"]["chunk_count"] == 0
    assert docs["d-old"]["stale_chunk_count"] <= docs["d-old"]["chunk_count"]
    assert admin_client.get("/api/documents/d-old").json()["chunk_count"] == 1
    group = next(g for g in admin_client.get("/api/datasets").json()["datasets"] if g["id"] == "g1")
    assert group["chunk_count"] == 2  # d-old + d-new, chỉ bộ legal

    legal = admin_client.get("/api/documents/d-old/chunks").json()
    assert legal["total"] == 1 and [c["chunk_strategy"] for c in legal["chunks"]] == ["legal"]
    assert legal["strategy_counts"] == {"legal": 1, "fixed": 3}
    fixed = admin_client.get("/api/documents/d-old/chunks", params={"strategy": "fixed", "limit": 2}).json()
    assert fixed["total"] == 3
    assert [c["id"] for c in fixed["chunks"]] == ["d-old::fixed-0", "d-old::fixed-1"]
    assert (fixed["chunks"][1]["start_offset"], fixed["chunks"][1]["end_offset"]) == (10, 19)
    assert admin_client.get("/api/documents/d-old/chunks", params={"strategy": "khac"}).status_code == 422


def test_embedding_coverage_counts_both_strategies(api_db) -> None:
    from app.db.repositories import count_stale_chunks_by_document, embedding_coverage

    _seed_documents(api_db)
    _add_fixed_chunks(api_db, "d-old", 3)
    with api_db() as session:
        coverage = embedding_coverage(session, "sig")
        assert coverage["total_chunks"] == 5
        assert coverage["stale_chunks"] == 5 <= coverage["total_chunks"]
        assert count_stale_chunks_by_document(session, "sig", strategy="legal") == {"d-old": 1, "d-new": 1}
        assert count_stale_chunks_by_document(session, "sig")["d-old"] == 4


def test_config_experiment_flags_round_trip_and_clear_cache(api_db, admin_client, monkeypatch) -> None:
    calls = {"clear": 0}
    monkeypatch.setattr(answer_cache, "clear_all", lambda session: calls.__setitem__("clear", calls["clear"] + 1) or 0)
    original = (settings.retrieval_mode, settings.cache_enabled, settings.query_rewrite_use_llm, settings.multi_query_use_llm)
    original_decomposition = settings.query_decomposition_enabled
    try:
        assert set(admin_client.get("/api/config").json()["experiment"]) == {
            "normalization_enabled", "follow_up_rewrite_enabled", "retrieval_mode",
            "reranker_enabled", "cache_enabled",
            "query_correction_enabled", "query_rewrite_use_llm", "multi_query_enabled", "multi_query_use_llm",
            "query_decomposition_enabled", "audience_priority_enabled",
            "audience_context_enabled", "official_priority_enabled",
            "graph_curriculum_enabled", "graph_regulation_enabled", "graph_aggregate_enabled",
        }
        response = admin_client.put("/api/config", json={"experiment": {"retrieval_mode": "vector", "cache_enabled": False}})
        assert response.status_code == 200, response.text
        assert response.json()["experiment"]["retrieval_mode"] == "vector"
        assert response.json()["experiment"]["cache_enabled"] is False
        assert calls["clear"] == 1
        assert admin_client.put("/api/config", json={"experiment": {"retrieval_mode": "khac"}}).status_code == 422

        response = admin_client.put(
            "/api/config", json={"experiment": {"query_rewrite_use_llm": True, "multi_query_use_llm": False}}
        )
        assert response.status_code == 200, response.text
        assert response.json()["experiment"]["query_rewrite_use_llm"] is True
        assert response.json()["experiment"]["multi_query_use_llm"] is False
        assert response.json()["retrieval"]["query_rewrite_use_llm"] is True
        assert settings.query_rewrite_use_llm is True

        # Cờ phân rã câu hỏi cũng xoá bộ nhớ đệm như các cờ khác.
        before = calls["clear"]
        response = admin_client.put(
            "/api/config", json={"retrieval": {"query_decomposition_enabled": not settings.query_decomposition_enabled}}
        )
        assert response.status_code == 200, response.text
        assert calls["clear"] == before + 1
    finally:
        (
            settings.retrieval_mode,
            settings.cache_enabled,
            settings.query_rewrite_use_llm,
            settings.multi_query_use_llm,
        ) = original
        settings.query_decomposition_enabled = original_decomposition


def test_source_file_missing_on_disk_is_404(api_db, student_client, admin_client) -> None:
    _seed_documents(api_db)
    assert TestClient(app).get("/api/sources/d-new::chunk-0/file").status_code == 401
    for test_client in (student_client, admin_client):
        assert test_client.get("/api/sources/d-new::chunk-0/file").status_code == 404
        assert test_client.get("/api/sources/khong-co/file").status_code == 404


def test_feedback_list_has_cohort_major_and_sources(api_db, admin_client) -> None:
    user_id = _seed_student(api_db)
    with api_db() as session:
        session.add(Conversation(id="c1", user_id=user_auth.user_owner_key(user_id), title="x"))
        session.add(Message(id="m-q", conversation_id="c1", role="user", content="Học phí?"))
        session.add(
            Message(
                id="m-a", conversation_id="c1", role="assistant", content="Thu [1].", answer_status="answered",
                message_metadata={"sources": [{"citation_id": 1, "document_title": "QĐ học phí", "locator": "Điều 3"}]},
            )
        )
        session.commit()
    _student_client().post("/api/messages/m-a/feedback", json={"rating": "not_helpful", "comment": "Sai mức"})
    item = admin_client.get("/api/admin/feedback", params={"rating": "not_helpful"}).json()["items"][0]
    assert (item["cohort"], item["major"]) == ("D21", "CN")
    assert item["sources"][0]["document_title"] == "QĐ học phí"


def test_stream_and_history_sources_include_official_and_doc_audiences(api_db, admin_client, monkeypatch) -> None:
    import json as _json

    _seed_documents(api_db)
    with api_db() as session:
        doc = session.get(Document, "d-new")
        assert doc is not None
        doc.is_official = False
        session.add(Audience(id="aud-doc", document_id="d-new", chunk_id=None, cohort="D21", major="CN"))
        session.add(Audience(id="aud-chunk", document_id="d-new", chunk_id="d-new::chunk-0", cohort="D22", major="AT"))
        session.commit()

    user_id = _seed_student(api_db)
    _fake_rag(monkeypatch)
    client = _student_client()

    response = client.post("/api/chat/stream", json={"message": "Học phí thế nào?"})
    done = [_json.loads(line) for line in response.text.splitlines() if line.strip()][-1]
    assert done["sources"][0]["is_official"] is False
    assert done["sources"][0]["audiences"] == [{"cohort": "D21", "major": "CN"}]

    detail = client.get(f"/api/conversations/{done['conversation_id']}").json()
    assistant = [m for m in detail["messages"] if m["role"] == "assistant"][0]
    assert assistant["sources"][0]["is_official"] is False
    assert assistant["sources"][0]["audiences"] == [{"cohort": "D21", "major": "CN"}]

    admin_detail = admin_client.get(f"/api/admin/conversations/{done['conversation_id']}").json()
    admin_assistant = [m for m in admin_detail["messages"] if m["role"] == "assistant"][0]
    assert admin_assistant["sources"][0]["is_official"] is False
    assert admin_assistant["sources"][0]["audiences"] == [{"cohort": "D21", "major": "CN"}]

    # Hội thoại cũ chỉ lưu document_id (chưa lưu is_official/audiences) vẫn được làm giàu khi đọc lại.
    with api_db() as session:
        session.add(Conversation(id="c-legacy", user_id=user_auth.user_owner_key(user_id), title="Cũ"))
        session.add(
            Message(
                id="m-legacy",
                conversation_id="c-legacy",
                role="assistant",
                content="Xem [1].",
                answer_status="answered",
                message_metadata={"sources": [{"citation_id": 1, "document_id": "d-new", "source_name": "d-new.md"}]},
            )
        )
        session.commit()

    legacy_detail = client.get("/api/conversations/c-legacy").json()
    assert legacy_detail["messages"][0]["sources"][0]["is_official"] is False
    assert legacy_detail["messages"][0]["sources"][0]["audiences"] == [{"cohort": "D21", "major": "CN"}]


def test_stream_skips_cache_when_conversation_has_history(api_db, monkeypatch) -> None:
    import json as _json

    from app.api import routes
    from app.generation.rag_chain import PreparedQuery
    from app.llm import CONTENT_DELTA, StreamDelta

    _seed_documents(api_db)
    _seed_student(api_db)
    monkeypatch.setattr(settings, "cache_enabled", True)
    monkeypatch.setattr(settings, "conversation_memory_enabled", True)
    calls = {"retrieve": 0}
    context = {"chunk_id": "d-new::chunk-0", "document_id": "d-new", "source_name": "d-new.md", "text": "Học phí theo d-new."}

    def fake_prepare(question, history=None, budget=None, user_context=None):
        yield {"prepared": PreparedQuery(question, question.lower(), {}, {"allowed": True}, None, user_context)}

    def fake_answer_context(prepared, top_k=4, dataset_ids=None, budget=None):
        calls["retrieve"] += 1
        yield {"result": prepared.result(contexts=[context], retrieval_debug={}, strong_context=True)}

    def fake_iter_retrieve(question, top_k=4, history=None, budget=None, user_context=None):
        calls["retrieve"] += 1
        yield {
            "result": PreparedQuery(
                question, question.lower(), {}, {"allowed": True}, None, user_context
            ).result(contexts=[context], retrieval_debug={}, strong_context=True)
        }

    def fake_stream(question, contexts, history=None, provider=None, budget=None, reasoning_effort=None, user_context=None):
        yield StreamDelta(kind=CONTENT_DELTA, text="Thu theo tín chỉ [1].")

    monkeypatch.setattr(routes.rag_chain, "iter_prepare_query", fake_prepare)
    monkeypatch.setattr(routes.rag_chain, "iter_answer_context", fake_answer_context)
    monkeypatch.setattr(routes.rag_chain, "iter_retrieve_context", fake_iter_retrieve)
    monkeypatch.setattr(routes, "stream_answer_deltas_with_llm", fake_stream)
    client = _student_client()

    # Câu đầu: không có lịch sử → lưu đệm.
    first = [
        _json.loads(line)
        for line in client.post("/api/chat/stream", json={"message": "Học phí thế nào?"}).text.splitlines()
        if line.strip()
    ][-1]
    assert first["from_cache"] is False
    conv_id = first["conversation_id"]
    with api_db() as session:
        assert session.query(AnswerCache).count() == 1

    # Lượt nối tiếp cùng hội thoại (history khác rỗng): không tra đệm, không ghi thêm đệm mới.
    followup_same = [
        _json.loads(line)
        for line in client.post(
            "/api/chat/stream", json={"message": "Học phí thế nào?", "conversation_id": conv_id}
        ).text.splitlines()
        if line.strip()
    ][-1]
    assert followup_same["from_cache"] is False
    assert calls["retrieve"] == 2

    followup_new = [
        _json.loads(line)
        for line in client.post(
            "/api/chat/stream", json={"message": "Điều kiện đóng bù?", "conversation_id": conv_id}
        ).text.splitlines()
        if line.strip()
    ][-1]
    assert followup_new["from_cache"] is False
    with api_db() as session:
        assert session.query(AnswerCache).count() == 1

    # Hội thoại mới (lịch sử rỗng) hỏi câu đầu vẫn trúng đệm.
    fresh = [
        _json.loads(line)
        for line in client.post("/api/chat/stream", json={"message": "Học phí thế nào?"}).text.splitlines()
        if line.strip()
    ][-1]
    assert fresh["from_cache"] is True


def test_deactivated_student_gets_401_on_chat_stream_with_existing_cookie(api_db, monkeypatch) -> None:
    _seed_documents(api_db)
    user_id = _seed_student(api_db)
    _fake_rag(monkeypatch)
    client = _student_client()

    assert client.post("/api/chat/stream", json={"message": "Học phí thế nào?"}).status_code == 200

    with api_db() as session:
        user = session.get(User, user_id)
        assert user is not None
        user.is_active = False
        session.commit()

    blocked = client.post("/api/chat/stream", json={"message": "Học phí thế nào?"})
    assert blocked.status_code == 401
    assert client.get("/api/auth/me").json()["authenticated"] is False


def test_cache_store_picks_earlier_of_chunk_and_doc_expiry(api_db, monkeypatch) -> None:
    _seed_documents(api_db)
    monkeypatch.setattr(settings, "cache_ttl_days", 30)
    today = datetime.now(timezone.utc).date()
    d_early = today + timedelta(days=2)
    d_late = today + timedelta(days=6)
    sources = [{"citation_id": 1, "chunk_id": "d-new::chunk-0", "excerpt": "Học phí"}]

    with api_db() as session:
        doc = session.get(Document, "d-new")
        chunk = session.get(Chunk, "d-new::chunk-0")
        assert doc is not None and chunk is not None
        doc.expiry_date = d_early
        chunk.expiry_date = d_late
        session.commit()

        assert answer_cache.store(
            session, question_text="q1", rewritten_question="q1", cohort="D21", major="CN",
            answer="a [1]", sources=sources, related_questions=[], epochs_before={"g1": 0},
        )
        entry1 = session.scalar(select(AnswerCache))
        assert entry1 is not None
        assert entry1.expires_at == answer_cache.compute_expires_at(entry1.created_at, [d_early])

        doc.expiry_date = d_late
        chunk.expiry_date = d_early
        session.commit()

        assert answer_cache.store(
            session, question_text="q1", rewritten_question="q1", cohort="D21", major="CN",
            answer="a [1]", sources=sources, related_questions=[], epochs_before={"g1": 0},
        )
        entry2 = session.scalar(select(AnswerCache))
        assert entry2 is not None
        assert entry2.expires_at == answer_cache.compute_expires_at(entry2.created_at, [d_early])


def test_admin_feedback_date_filter_uses_vn_timezone(api_db, admin_client) -> None:
    from sqlalchemy.dialects import postgresql

    from app.api.routes_quyen import _vn_created_date

    # 06:30 ngày 02/12/2026 giờ VN = 23:30 ngày 01/12/2026 UTC.
    user_id = _seed_student(api_db)
    utc_created = datetime(2026, 12, 1, 23, 30, tzinfo=timezone.utc)
    with api_db() as session:
        session.add(Conversation(id="c-tz", user_id=user_auth.user_owner_key(user_id), title="tz"))
        session.add(Message(id="m-q-tz", conversation_id="c-tz", role="user", content="Hỏi sáng sớm?"))
        session.add(
            Message(
                id="m-a-tz", conversation_id="c-tz", role="assistant", content="Trả lời [1].",
                answer_status="answered", created_at=utc_created,
            )
        )
        session.commit()

    hit = admin_client.get("/api/admin/feedback", params={"date_from": "2026-12-02", "date_to": "2026-12-02"}).json()
    assert hit["total"] == 1 and hit["items"][0]["message_id"] == "m-a-tz"
    miss = admin_client.get("/api/admin/feedback", params={"date_from": "2026-12-01", "date_to": "2026-12-01"}).json()
    assert miss["total"] == 0

    class _PgDummy:
        class dialect:
            name = "postgresql"

    compiled = str(
        _vn_created_date(type("_S", (), {"bind": _PgDummy()})(), Message.created_at).compile(
            dialect=postgresql.dialect(), compile_kwargs={"literal_binds": True}
        )
    )
    assert "Asia/Ho_Chi_Minh" in compiled and "timezone" in compiled


def test_retrieval_test_stream_emits_ndjson_steps_then_result(api_db, admin_client, monkeypatch) -> None:
    def fake_iter_retrieve(query, top_k, dataset_ids=None, **_):
        yield {"step": "query_rewrite", "detail": {"rewritten_query": "học phí"}, "elapsed_ms": 5}
        yield {"result": {"contexts": [], "retrieval_debug": {"confidence": {"reason": "no_context"}}, "strong_context": False}}

    monkeypatch.setattr(routes.rag_chain, "iter_retrieve_context", fake_iter_retrieve)
    monkeypatch.setattr(routes.embedding_runtime, "get", lambda: None)

    response = admin_client.post("/api/retrieval/test/stream", json={"query": "học phí"})

    assert response.status_code == 200, response.text
    assert response.headers["content-type"].startswith("application/x-ndjson")
    events = [json.loads(line) for line in response.text.splitlines() if line.strip()]
    assert [event.get("step", event["type"]) for event in events] == ["query_rewrite", "gate", "result"]
    assert events[0]["elapsed_ms"] == 5
    assert events[-1]["strong_context"] is False
    assert admin_client.post("/api/retrieval/test/stream", json={"query": "  "}).status_code == 400


def test_retrieval_test_stream_reports_failure_as_error_event(api_db, admin_client, monkeypatch) -> None:
    def broken_iter_retrieve(query, top_k, dataset_ids=None, **_):
        yield {"step": "guardrail", "detail": {"allowed": True}, "elapsed_ms": 0}
        raise RuntimeError("db down")

    monkeypatch.setattr(routes.rag_chain, "iter_retrieve_context", broken_iter_retrieve)
    monkeypatch.setattr(routes.embedding_runtime, "get", lambda: None)

    response = admin_client.post("/api/retrieval/test/stream", json={"query": "học phí"})

    events = [json.loads(line) for line in response.text.splitlines() if line.strip()]
    assert [event["type"] for event in events] == ["step", "error"]
    assert "RuntimeError" in events[-1]["detail"]
    assert "db down" not in events[-1]["detail"]


def test_retrieval_test_uses_default_top_k(api_db, admin_client, monkeypatch) -> None:
    seen: list[int] = []

    def fake_iter_retrieve(query, top_k, dataset_ids=None, **_):
        seen.append(top_k)
        yield {"result": {"contexts": [], "retrieval_debug": {}, "strong_context": False}}

    monkeypatch.setattr(routes.rag_chain, "iter_retrieve_context", fake_iter_retrieve)
    monkeypatch.setattr(settings, "retrieval_default_top_k", 6)

    assert admin_client.post("/api/retrieval/test", json={"query": "học phí"}).status_code == 200
    assert admin_client.post("/api/retrieval/test", json={"query": "học phí", "top_k": 3}).status_code == 200

    assert seen == [6, 3]


# ==========================================
# QT4 (AC-01): khóa, ngành của sinh viên đi tới bộ truy xuất
# ==========================================
class _RecordingRetriever:
    """Ghi lại đích so khớp đối tượng mà `Retriever` nhận được ở mỗi lượt truy xuất."""

    def __init__(self) -> None:
        self.audiences: list[object] = []

    def retrieve(self, question, top_k=4, dataset_ids=None, **options):
        self.audiences.append(options.get("audience"))
        return [
            {
                "chunk_id": "chunk-1",
                "document_id": "d-new",
                "source_name": "handbook.md",
                "heading": "Học phí",
                "section_path": "Học phí",
                "text": "Học phí năm 2026 là 20 triệu đồng.",
                "vector_score": 0.9,
                "bm25_score": 5.0,
                "bm25_norm_score": 0.6,
            }
        ]


def _audience_chain(monkeypatch) -> tuple[_RecordingRetriever, object]:
    from app.generation.rag_chain import RagChain
    from app.llm import CONTENT_DELTA, StreamDelta

    monkeypatch.setattr(settings, "guardrail_scope_enabled", False)
    monkeypatch.setattr(settings, "reranker_enabled", False)
    monkeypatch.setattr(settings, "query_rewrite_use_llm", False)
    # Một câu truy vấn mỗi lượt: các test đếm số lần gọi bộ truy xuất.
    monkeypatch.setattr(settings, "multi_query_enabled", False)
    monkeypatch.setattr(settings, "multi_query_use_llm", False)
    monkeypatch.setattr(settings, "query_decomposition_enabled", False)
    monkeypatch.setattr(settings, "cache_enabled", False)
    monkeypatch.setattr(settings, "audience_priority_enabled", True)
    retriever = _RecordingRetriever()
    chain = RagChain(retriever_=retriever)
    monkeypatch.setattr(routes, "rag_chain", chain)
    monkeypatch.setattr(
        routes,
        "stream_answer_deltas_with_llm",
        lambda question, contexts, history=None, provider=None, budget=None, reasoning_effort=None, user_context=None: iter(
            [StreamDelta(kind=CONTENT_DELTA, text="Học phí là 20 triệu [1].")]
        ),
    )
    monkeypatch.setattr(
        "app.generation.rag_chain.answer_with_llm",
        lambda question, contexts, history=None, provider=None, budget=None, reasoning_effort=None, user_context=None: "Học phí là 20 triệu [1].",
    )
    return retriever, chain


def test_chat_and_stream_pass_student_audience_to_retriever(api_db, monkeypatch) -> None:
    _seed_documents(api_db)
    _seed_student(api_db)  # B21DCCN567 → khóa D21, ngành CN
    retriever, _chain = _audience_chain(monkeypatch)
    client = _student_client()

    chat = client.post("/api/chat", json={"message": "Học phí là bao nhiêu?"})
    stream = client.post("/api/chat/stream", json={"message": "Học phí là bao nhiêu?"})

    assert chat.status_code == 200, chat.text
    assert stream.status_code == 200, stream.text
    assert len(retriever.audiences) == 2
    for target in retriever.audiences:
        assert target is not None
        assert target.cohorts == frozenset({"D21"})
        assert target.major == "CN"
        assert target.cohort_source == "profile"


def test_cacheable_stream_miss_still_passes_student_audience_to_retriever(api_db, monkeypatch) -> None:
    """AC-01: lượt `turn.cacheable` tra đệm TRƯỢT vẫn đi qua `iter_answer_context` với đích khóa/ngành.

    `test_chat_and_stream_pass_student_audience_to_retriever` tắt `cache_enabled` nên `/chat/stream`
    chỉ chạy nhánh `else` (`iter_retrieve_context`). Ở đây bật đệm để đi đúng nhánh
    `if turn.cacheable:` và buộc tra đệm trượt.
    """
    import json as _json

    _seed_documents(api_db)
    _seed_student(api_db)  # B21DCCN567 → khóa D21, ngành CN
    retriever, _chain = _audience_chain(monkeypatch)
    monkeypatch.setattr(settings, "cache_enabled", True)
    monkeypatch.setattr(settings, "chunk_strategy", "legal")

    lookups: list[str] = []

    def fake_lookup(session_factory, prepared):
        """Ghi nhận lần tra đệm rồi trả None: mô phỏng trượt đệm."""
        lookups.append(prepared.rewritten_query)

    monkeypatch.setattr(routes, "_lookup_cached_answer", fake_lookup)
    client = _student_client()

    response = client.post("/api/chat/stream", json={"message": "Học phí là bao nhiêu?"})

    assert response.status_code == 200, response.text
    # Tra đệm đã thực sự chạy → đúng nhánh cacheable, rồi mới tới truy xuất.
    assert len(lookups) == 1
    events = [_json.loads(line) for line in response.text.splitlines() if line.strip()]
    assert events[-1]["type"] == "done"
    assert events[-1]["from_cache"] is False
    # Trượt đệm không làm mất đích: bộ truy xuất vẫn nhận khóa/ngành của sinh viên.
    assert len(retriever.audiences) == 1
    target = retriever.audiences[0]
    assert target is not None
    assert target.cohorts == frozenset({"D21"})
    assert target.major == "CN"
    assert target.cohort_source == "profile"


def test_anonymous_admin_retrieval_test_never_passes_audience(api_db, admin_client, monkeypatch) -> None:
    """Màn thử truy xuất của admin không có hồ sơ sinh viên → không ưu tiên đối tượng."""
    from app.generation.rag_chain import RagChain

    seen: list[object] = []

    class _Retriever:
        def retrieve(self, question, top_k=4, dataset_ids=None, **options):
            seen.append(options.get("audience"))
            return []

    monkeypatch.setattr(settings, "guardrail_scope_enabled", False)
    monkeypatch.setattr(settings, "reranker_enabled", False)
    monkeypatch.setattr(routes, "rag_chain", RagChain(retriever_=_Retriever()))

    response = admin_client.post("/api/retrieval/test", json={"query": "học phí K20"})

    assert response.status_code == 200, response.text
    assert seen and all(target is None for target in seen)
