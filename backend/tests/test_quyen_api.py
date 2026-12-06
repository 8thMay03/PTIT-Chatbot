"""API GĐ3c theo Chương 2: CN01 mã SV + ứng dụng vỏ, CN03, CN04, CN06, CN07/CN08, CN09, CN13."""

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
from app.db.models import AnswerCache, Audience, Chunk, Conversation, Dataset, Document, Message, User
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


def test_shell_login_creates_student_from_signed_identity(api_db, monkeypatch) -> None:
    monkeypatch.setattr(settings, "shell_shared_secret", "shell-secret")
    now = int(time.time())
    body = {"student_code": "B22DCAT001", "full_name": "Trần Thị B", "timestamp": now}
    body["signature"] = shell_signature(body["student_code"], body["full_name"], now, "shell-secret")

    response = TestClient(app).post("/api/auth/shell", json=body)

    assert response.status_code == 200
    user = response.json()["user"]
    assert (user["auth_source"], user["cohort"], user["major"]) == ("shell", "D22", "AT")
    forged = TestClient(app).post("/api/auth/shell", json={**body, "full_name": "Người khác"})
    assert forged.status_code == 401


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


def test_suggested_questions_flow(api_db, admin_client) -> None:
    created = admin_client.post("/api/admin/suggested-questions", json={"question": "Học phí kỳ này bao nhiêu?"})
    assert created.status_code == 201
    question_id = created.json()["id"]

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


def test_supersede_invalidates_cache_and_old_version(api_db, admin_client) -> None:
    _seed_documents(api_db)
    with api_db() as session:
        epochs = {"g1": session.get(Dataset, "g1").cache_epoch}
        stored = answer_cache.store(
            session,
            question_text="Học phí?",
            rewritten_question="học phí",
            cohort="D21",
            major="CN",
            answer="Theo bản cũ [1].",
            sources=[{"citation_id": 1, "chunk_id": "d-old::chunk-0", "excerpt": "Học phí theo d-old."}],
            related_questions=[],
            epochs_before=epochs,
        )
        session.commit()
    assert stored is True

    response = admin_client.post("/api/documents/d-old/supersede", json={"new_document_id": "d-new"})

    assert response.status_code == 200
    assert response.json()["version"] == 2
    with api_db() as session:
        assert session.get(Document, "d-old").status == "superseded"
        assert session.scalars(select(AnswerCache)).all() == []
        assert session.get(Dataset, "g1").cache_epoch == epochs["g1"] + 1
    again = admin_client.post("/api/documents/d-old/supersede", json={"new_document_id": "d-new"})
    assert again.status_code == 409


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

    with api_db() as session:
        session.add(
            Document(id="d-v3", dataset_id="g1", source_path="d-v3.md", content_hash="d-v3", status="active", title="d-v3")
        )
        session.commit()

    assert admin_client.post("/api/documents/d-old/supersede", json={"new_document_id": "d-new"}).status_code == 200
    assert admin_client.delete("/api/documents/d-old").status_code == 409
    assert admin_client.post("/api/documents/d-old/soft-delete").status_code == 409

    with api_db() as session:
        epoch_before = session.get(Dataset, "g1").cache_epoch

    removed = admin_client.delete("/api/documents/d-new")
    assert removed.status_code == 200, removed.text
    with api_db() as session:
        old_doc = session.get(Document, "d-old")
        assert old_doc is not None and old_doc.status == "active"
        assert session.get(Dataset, "g1").cache_epoch == epoch_before + 1

    # Bản cũ có thể tạo bản thay khác sau khi bản thay cũ bị xóa (spec 2.6).
    resupersede = admin_client.post("/api/documents/d-old/supersede", json={"new_document_id": "d-v3"})
    assert resupersede.status_code == 200, resupersede.text
    assert resupersede.json()["supersedes_id"] == "d-old"
    assert resupersede.json()["version"] == 2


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

    def fake_stream(question, contexts, history=None, provider=None, budget=None, reasoning_effort=None):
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
    assert second["from_cache"] is True and second["answer"] == "Thu theo tín chỉ [1]."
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

    def fake_stream(question, contexts, history=None, provider=None, budget=None, reasoning_effort=None):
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
    admin_client.post("/api/admin/suggested-questions", json={"question": "Học phí kỳ này bao nhiêu?", "group_id": "g1"})
    items = TestClient(app).get("/api/suggested-questions").json()
    assert items[0]["group_name"] == "Học phí"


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
            "reranker_enabled", "cache_enabled", "chunk_strategy",
            "query_correction_enabled", "query_rewrite_use_llm", "multi_query_enabled", "multi_query_use_llm",
            "query_decomposition_enabled",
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

    def fake_stream(question, contexts, history=None, provider=None, budget=None, reasoning_effort=None):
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
