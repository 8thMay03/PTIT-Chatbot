"""Mọi câu hỏi gợi ý trên màn hình phải trả lời được (.scratch/cau-hoi-goi-y-tra-loi-duoc/spec.md).

Câu hỏi phổ biến: bộ chạy thử gộp kết quả theo hồ sơ thành đang kiểm tra / đạt / tự ẩn, API sinh
viên chỉ hiện câu đạt. Câu hỏi liên quan: chạy thử sau `done`, chỉ câu đạt được phát. Bấm câu hỏi
gợi ý đã đạt thì nhận đúng câu trả lời đã chạy thử.
"""

from __future__ import annotations

import json
import threading
import time
from collections.abc import Callable

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from app.api import routes
from app.cache import answer_cache
from app.core.config import settings
from app.db.models import Chunk, Dataset, Document, Message, SuggestedQuestion, SuggestionAnswer
from app.generation.citations import public_citations
from app.generation.rag_chain import PreparedQuery
from app.generation.refusal import NO_CONTEXT_ANSWER
from app.llm import CONTENT_DELTA, StreamDelta
from app.main import app
from app.suggestions import store
from app.suggestions.answering import AnswerOutcome
from app.suggestions.verifier import (
    STATUS_AUTO_HIDDEN,
    STATUS_PASSED,
    STATUS_PENDING,
    SuggestionVerifier,
    aggregate,
)
from tests.conftest import USER_TEST_PASSWORD, seed_student_user

CONTEXT = {"chunk_id": "d1::chunk-0", "document_id": "d1", "source_name": "d1.md", "text": "Học phí theo tín chỉ."}
RELATED_POOL = [
    {**CONTEXT, "chunk_id": "p1", "section_path": "Điều 1", "text": "Nội dung học phí."},
    {**CONTEXT, "chunk_id": "p2", "section_path": "Điều 2", "text": "Nội dung miễn giảm."},
    {**CONTEXT, "chunk_id": "p3", "section_path": "Điều 3", "text": "Nội dung lịch thi."},
    {**CONTEXT, "chunk_id": "p4", "section_path": "Điều 4", "text": "Nội dung khóa khác.", "audience_match": "mismatch"},
]
BLANK = (None, None)
D21CN = ("D21", "CN")


def _seed_kb(session_factory) -> None:
    with session_factory() as session:
        session.add(Dataset(id="g1", name="Học phí", department="Phòng Tài chính", enabled=True))
        session.add(Document(id="d1", dataset_id="g1", source_path="d1.md", content_hash="d1", status="active", title="d1"))
        session.add(
            Chunk(
                id="d1::chunk-0",
                document_id="d1",
                chunk_index=0,
                text=CONTEXT["text"],
                search_text=CONTEXT["text"],
                vector_id="v-d1",
                chunk_metadata={"source_name": "d1.md", "section_path": "Điều 1"},
            )
        )
        session.commit()


def _add_chunk(
    session_factory,
    *,
    chunk_id: str,
    document_id: str,
    chunk_index: int,
    text: str,
    section_path: str = "",
) -> None:
    with session_factory() as session:
        session.add(
            Chunk(
                id=chunk_id,
                document_id=document_id,
                chunk_index=chunk_index,
                text=text,
                search_text=text,
                vector_id=f"v-{chunk_id}",
                chunk_metadata={"source_name": f"{document_id}.md", "section_path": section_path},
            )
        )
        session.commit()


def _answered(question: str) -> AnswerOutcome:
    return AnswerOutcome(
        answer_status="answered",
        answer=f"Trả lời cho {question} [1].",
        sources=public_citations([CONTEXT]),
        contexts=[CONTEXT],
        rewritten_question=question,
    )


def _no_context() -> AnswerOutcome:
    return AnswerOutcome(answer_status="no_context", answer=NO_CONTEXT_ANSWER, sources=[], contexts=[])


class FakeAnswer:
    """answer_fn giả: ghi lại (câu hỏi, hồ sơ); câu trong ``failing`` không đủ căn cứ, ``broken`` ném lỗi."""

    def __init__(self, failing: set[str] | None = None, broken: set[tuple] | None = None) -> None:
        self.calls: list[tuple[str, tuple]] = []
        self.failing = failing or set()
        self.broken = broken or set()

    def __call__(self, question, history, user_context, budget):
        profile = (user_context.cohort, user_context.major) if user_context is not None else BLANK
        self.calls.append((question, profile))
        if profile in self.broken:
            raise TimeoutError("LLM quá hạn")
        return _no_context() if question in self.failing else _answered(question)


def _add_question(session_factory, question: str, *, is_active: bool = True, status: str = STATUS_PENDING) -> str:
    with session_factory() as session:
        item = SuggestedQuestion(
            id=f"q-{abs(hash(question))}", question=question, source="faq", is_active=is_active, check_status=status
        )
        session.add(item)
        session.commit()
        return item.id


def _status(session_factory, question_id: str) -> tuple[str, str | None]:
    with session_factory() as session:
        item = session.get(SuggestedQuestion, question_id)
        return item.check_status, item.check_reason


def _bump(session_factory, group_id: str = "g1") -> None:
    with session_factory() as session:
        answer_cache.bump_epochs(session, [group_id])
        session.commit()


# ==========================================
# Gộp trạng thái (hàm thuần)
# ==========================================
@pytest.mark.parametrize(
    ("previous", "results", "expected"),
    [
        (STATUS_PENDING, {BLANK: "answered", D21CN: "answered"}, STATUS_PASSED),
        (STATUS_PASSED, {BLANK: "answered", D21CN: "no_context"}, STATUS_AUTO_HIDDEN),
        (STATUS_PENDING, {BLANK: "rejected"}, STATUS_AUTO_HIDDEN),
        # Lỗi kỹ thuật hoặc thiếu/đã cũ: giữ trạng thái trước.
        (STATUS_PASSED, {BLANK: "answered", D21CN: "error"}, STATUS_PASSED),
        (STATUS_PENDING, {BLANK: "answered", D21CN: None}, STATUS_PENDING),
        (STATUS_PASSED, {BLANK: None, D21CN: None}, STATUS_PASSED),
        (STATUS_AUTO_HIDDEN, {BLANK: None}, STATUS_AUTO_HIDDEN),
        (STATUS_AUTO_HIDDEN, {BLANK: "answered"}, STATUS_PASSED),
    ],
)
def test_aggregate_status(previous, results, expected) -> None:
    status, _ = aggregate(previous, results)
    assert status == expected


def test_aggregate_reason_names_failing_profiles() -> None:
    _, reason = aggregate(STATUS_PASSED, {BLANK: "no_context", D21CN: "rejected", ("D22", "AT"): "answered"})
    assert reason == "Không trả lời được với: hồ sơ trống (không đủ căn cứ); D21/CN (ngoài phạm vi)."


# ==========================================
# Bộ chạy thử câu hỏi phổ biến
# ==========================================
def test_sweep_checks_every_profile_then_only_what_changed(api_db) -> None:
    _seed_kb(api_db)
    seed_student_user(api_db, student_code="B21DCCN001", cohort="D21", major="CN")
    seed_student_user(api_db, student_code="B21DCCN002", cohort="D21", major="CN")
    question_id = _add_question(api_db, "Học phí tính thế nào?")
    fake = FakeAnswer()
    verifier = SuggestionVerifier(session_factory=api_db, answer_fn=fake)

    verifier.sweep()
    assert sorted(fake.calls, key=str) == sorted([("Học phí tính thế nào?", BLANK), ("Học phí tính thế nào?", D21CN)], key=str)
    assert _status(api_db, question_id) == (STATUS_PASSED, None)

    # Không có gì đổi: không chạy lại.
    fake.calls.clear()
    verifier.sweep()
    assert fake.calls == []

    # Kho tri thức đổi ở nhóm có nguồn: chạy lại mọi hồ sơ.
    _bump(api_db)
    verifier.sweep()
    assert len(fake.calls) == 2

    # Có tổ hợp khóa/ngành mới: chỉ chạy cho tổ hợp đó.
    fake.calls.clear()
    seed_student_user(api_db, student_code="B23DCAT001", cohort="D23", major="AT")
    verifier.sweep()
    assert fake.calls == [("Học phí tính thế nào?", ("D23", "AT"))]

    # Lượt chạy thử không phải lượt hỏi của sinh viên.
    with api_db() as session:
        assert session.query(Message).count() == 0


def test_failing_profile_auto_hides_then_reappears_when_kb_changes(api_db) -> None:
    _seed_kb(api_db)
    question_id = _add_question(api_db, "Lịch thi lại thế nào?")
    fake = FakeAnswer(failing={"Lịch thi lại thế nào?"})
    verifier = SuggestionVerifier(session_factory=api_db, answer_fn=fake)

    verifier.sweep()
    status, reason = _status(api_db, question_id)
    assert status == STATUS_AUTO_HIDDEN and "hồ sơ trống (không đủ căn cứ)" in reason

    # Admin nạp thêm tài liệu (epoch nhóm tăng) và câu giờ trả lời được → tự hiện lại.
    fake.failing.clear()
    _bump(api_db)
    verifier.sweep()
    assert _status(api_db, question_id) == (STATUS_PASSED, None)


def test_technical_error_keeps_passed_question_shown(api_db) -> None:
    _seed_kb(api_db)
    question_id = _add_question(api_db, "Học bổng xét thế nào?")
    verifier = SuggestionVerifier(session_factory=api_db, answer_fn=FakeAnswer())
    verifier.sweep()
    assert _status(api_db, question_id)[0] == STATUS_PASSED

    seed_student_user(api_db, student_code="B22DCAT001", cohort="D22", major="AT")
    broken = FakeAnswer(broken={("D22", "AT")})
    verifier.answer_fn = broken
    verifier.sweep()
    assert _status(api_db, question_id)[0] == STATUS_PASSED
    with api_db() as session:
        row = session.scalar(select(SuggestionAnswer).where(SuggestionAnswer.cohort == "D22"))
        assert row.status == "error" and row.attempts == 1

    # Lỗi chưa qua thời gian chờ thử lại thì không chạy lại ngay.
    broken.calls.clear()
    verifier.sweep()
    assert broken.calls == []


def test_disabled_question_is_not_checked(api_db) -> None:
    _add_question(api_db, "Câu đã tắt?", is_active=False)
    fake = FakeAnswer()
    SuggestionVerifier(session_factory=api_db, answer_fn=fake).sweep()
    assert fake.calls == []


# ==========================================
# API câu hỏi phổ biến
# ==========================================
@pytest.fixture
def admin_client(login_admin, api_db):
    return login_admin(TestClient(app))


def test_admin_flow_pending_passed_edit_and_recheck(api_db, admin_client) -> None:
    _seed_kb(api_db)
    verifier = SuggestionVerifier(session_factory=api_db, answer_fn=FakeAnswer())
    public = TestClient(app)

    created = admin_client.post("/api/admin/suggested-questions", json={"question": "  Học phí   tính thế nào? "})
    assert created.status_code == 201
    body = created.json()
    assert body["question"] == "Học phí tính thế nào?"
    assert body["check_status"] == STATUS_PENDING
    assert public.get("/api/suggested-questions").json() == []

    verifier.sweep()
    assert [item["question"] for item in public.get("/api/suggested-questions").json()] == ["Học phí tính thế nào?"]
    listed = admin_client.get("/api/admin/suggested-questions").json()[0]
    assert listed["check_status"] == STATUS_PASSED
    assert listed["checks"] == [{"cohort": None, "major": None, "status": "answered", "checked_at": listed["checks"][0]["checked_at"]}]
    # API sinh viên không lộ trạng thái chạy thử.
    assert "check_status" not in public.get("/api/suggested-questions").json()[0]

    # Sửa nội dung: về đang kiểm tra, bỏ kết quả cũ, không hiện cho sinh viên.
    question_id = body["id"]
    edited = admin_client.patch(f"/api/admin/suggested-questions/{question_id}", json={"question": "Học phí đóng khi nào?"})
    assert edited.json()["check_status"] == STATUS_PENDING
    assert public.get("/api/suggested-questions").json() == []
    with api_db() as session:
        assert session.query(SuggestionAnswer).count() == 0

    verifier.sweep()
    assert admin_client.post(f"/api/admin/suggested-questions/{question_id}/recheck").json()["check_status"] == STATUS_PENDING
    verifier.sweep()
    assert admin_client.post("/api/admin/suggested-questions/recheck").json()[0]["check_status"] == STATUS_PENDING


def test_disabled_question_stays_hidden_even_when_passed(api_db, admin_client) -> None:
    question_id = _add_question(api_db, "Câu đạt nhưng tắt?", status=STATUS_PASSED)
    admin_client.patch(f"/api/admin/suggested-questions/{question_id}", json={"is_active": False})
    assert TestClient(app).get("/api/suggested-questions").json() == []


def test_seed_check_questions_reports_failures(api_db) -> None:
    from scripts.seed_suggested_questions import check_questions, seed_questions

    _seed_kb(api_db)
    added_ids: list[str] = []
    with api_db() as session:
        seed_questions(session, [{"question": "Câu trả lời được?"}, {"question": "Câu không có căn cứ?"}], added_ids=added_ids)
    verifier = SuggestionVerifier(session_factory=api_db, answer_fn=FakeAnswer(failing={"Câu không có căn cứ?"}))

    failed = check_questions(api_db, added_ids, verifier=verifier)

    assert [(question, status) for question, status, _ in failed] == [("Câu không có căn cứ?", STATUS_AUTO_HIDDEN)]
    with api_db() as session:
        assert {q.question: q.check_status for q in session.scalars(select(SuggestedQuestion))} == {
            "Câu trả lời được?": STATUS_PASSED,
            "Câu không có căn cứ?": STATUS_AUTO_HIDDEN,
        }


# ==========================================
# Luồng chat: phục vụ câu đã chạy thử, chạy thử câu hỏi liên quan
# ==========================================
class FakeChain:
    """Thay các bước của rag chain ở module route: câu trả lời chính và lượt chạy thử (``answer``)."""

    def __init__(
        self,
        monkeypatch,
        failing: set[str] | None = None,
        slow: set[str] | None = None,
        related_pool: list[dict] | None = None,
    ) -> None:
        self.failing = failing or set()
        self.slow = slow or set()
        self.related_pool = related_pool if related_pool is not None else [CONTEXT]
        self.retrieve_calls = 0
        self.answer_calls: list[tuple[str, list]] = []
        monkeypatch.setattr(routes.rag_chain, "iter_prepare_query", self.iter_prepare_query)
        monkeypatch.setattr(routes.rag_chain, "iter_answer_context", self.iter_answer_context)
        monkeypatch.setattr(routes.rag_chain, "iter_retrieve_context", self.iter_retrieve_context)
        monkeypatch.setattr(routes.rag_chain, "answer", self.answer)
        monkeypatch.setattr(routes, "stream_answer_deltas_with_llm", self.stream)

    def iter_prepare_query(self, question, history=None, budget=None, user_context=None):
        yield {"prepared": PreparedQuery(question, question.lower(), {}, {"allowed": True}, None, user_context)}

    def iter_answer_context(self, prepared, top_k=4, dataset_ids=None, budget=None):
        self.retrieve_calls += 1
        yield {
            "result": prepared.result(
                contexts=[CONTEXT], retrieval_debug={}, strong_context=True, related_pool=self.related_pool
            )
        }

    def iter_retrieve_context(self, question, top_k=4, history=None, budget=None, user_context=None):
        self.retrieve_calls += 1
        prepared = PreparedQuery(question, question.lower(), {}, {"allowed": True}, None, user_context)
        yield {
            "result": prepared.result(
                contexts=[CONTEXT], retrieval_debug={}, strong_context=True, related_pool=self.related_pool
            )
        }

    def stream(self, question, contexts, history=None, provider=None, budget=None, reasoning_effort=None, user_context=None):
        yield StreamDelta(kind=CONTENT_DELTA, text="Thu theo tín chỉ [1].")

    def answer(self, question, top_k=4, history=None, budget=None, reasoning_effort=None, user_context=None, **_):
        self.answer_calls.append((question, list(history or [])))
        if question in self.slow:
            time.sleep(1.0)
        if question in self.failing:
            return {"answer": NO_CONTEXT_ANSWER, "sources": [], "contexts": [], "answer_status": "no_context",
                    "retrieval_debug": {}, "rewritten_query": question}
        return {"answer": f"Trả lời {question} [1].", "sources": public_citations([CONTEXT]), "contexts": [CONTEXT],
                "answer_status": "answered", "retrieval_debug": {}, "rewritten_query": question,
                "related_pool": self.related_pool}


def _student(api_db) -> TestClient:
    seed_student_user(api_db, student_code="B21DCCN567", cohort="D21", major="CN")
    client = TestClient(app)
    response = client.post("/api/auth/student-login", json={"student_code": "B21DCCN567", "password": USER_TEST_PASSWORD})
    assert response.status_code == 200, response.text
    return client


def _ask(client: TestClient, message: str, conversation_id: str | None = None) -> list[dict]:
    payload = {"message": message, **({"conversation_id": conversation_id} if conversation_id else {})}
    response = client.post("/api/chat/stream", json=payload)
    return [json.loads(line) for line in response.text.splitlines() if line.strip()]


def _event(events: list[dict], kind: str) -> dict:
    return next(event for event in events if event["type"] == kind)


@pytest.fixture
def chat_settings(monkeypatch):
    monkeypatch.setattr(settings, "cache_enabled", True)
    monkeypatch.setattr(settings, "conversation_memory_enabled", True)
    monkeypatch.setattr(settings, "related_questions_count", 3)
    monkeypatch.setattr(settings, "related_check_enabled", True)
    monkeypatch.setattr(settings, "related_check_deadline_seconds", 5.0)


def test_clicking_passed_popular_question_serves_checked_answer(api_db, monkeypatch, chat_settings) -> None:
    _seed_kb(api_db)
    client = _student(api_db)
    chain = FakeChain(monkeypatch)
    monkeypatch.setattr(routes, "generate_related_questions", lambda *a, **k: [])
    _add_question(api_db, "Học phí tính thế nào?")
    SuggestionVerifier(session_factory=api_db, answer_fn=routes._related_answer_fn(api_db)).sweep()
    # Dòng cũ lưu trước migration 0019: chưa có tập để bốc.
    with api_db() as session:
        for row in session.scalars(select(SuggestionAnswer).where(SuggestionAnswer.kind == store.KIND_POPULAR)):
            row.related_pool = None
        session.commit()
    chain.answer_calls.clear()

    events = _ask(client, "Học phí  tính thế nào?")

    assert {"type": "step", "step": "suggestion", "status": "done", "detail": {"hit": True}, "elapsed_ms": 0} in events
    done = _event(events, "done")
    assert done["answer"].startswith("Trả lời Học phí tính thế nào? [1].")
    assert done["from_cache"] is True and done["answer_status"] == "answered"
    assert done["sources"][0]["document_title"] == "d1"
    assert chain.retrieve_calls == 0 and chain.answer_calls == []
    with api_db() as session:
        assistant = session.scalar(select(Message).where(Message.role == "assistant"))
        assert assistant.from_cache is True and assistant.content == done["answer"]


def test_checked_answers_store_related_pool_without_mismatch(api_db, monkeypatch, chat_settings) -> None:
    _seed_kb(api_db)
    client = _student(api_db)
    FakeChain(monkeypatch, related_pool=RELATED_POOL)
    _add_question(api_db, "Học phí tính thế nào?")
    SuggestionVerifier(session_factory=api_db, answer_fn=routes._related_answer_fn(api_db)).sweep()
    with api_db() as session:
        popular = session.scalar(select(SuggestionAnswer).where(SuggestionAnswer.kind == store.KIND_POPULAR))
        assert json.loads(popular.related_pool) == ["p1", "p2", "p3"]

    monkeypatch.setattr(routes, "generate_related_questions", lambda *a, **k: ["Câu A?"])
    _ask(client, "Học phí đóng khi nào?")

    with api_db() as session:
        related = session.scalar(select(SuggestionAnswer).where(SuggestionAnswer.kind == store.KIND_RELATED))
        assert json.loads(related.related_pool) == ["p1", "p2", "p3"]


def test_clicking_checked_answer_generates_related_from_saved_pool(api_db, monkeypatch, chat_settings) -> None:
    _seed_kb(api_db)
    for index, chunk_id in enumerate(("p1", "p2", "p3"), start=1):
        _add_chunk(
            api_db,
            chunk_id=chunk_id,
            document_id="d1",
            chunk_index=index,
            text=f"Nội dung {chunk_id}.",
            section_path=f"Điều {index}",
        )
    client = _student(api_db)
    FakeChain(monkeypatch, related_pool=RELATED_POOL)
    generated: list[tuple[str, list[str]]] = []

    def fake_generate(question, chunks, provider=None, budget=None):
        generated.append((question, [chunk["chunk_id"] for chunk in chunks]))
        return [f"Câu {index}?" for index in range(1, len(chunks) + 1)]

    monkeypatch.setattr(routes, "generate_related_questions", fake_generate)
    _add_question(api_db, "Học phí tính thế nào?")
    SuggestionVerifier(session_factory=api_db, answer_fn=routes._related_answer_fn(api_db)).sweep()

    events = _ask(client, "Học phí tính thế nào?")

    done = _event(events, "done")
    assert generated == [("Học phí tính thế nào?", ["p1", "p2", "p3"])]
    assert done["related_pending"] is True
    assert _event(events, "related")["questions"] == ["Câu 1?", "Câu 2?", "Câu 3?"]
    with api_db() as session:
        user = session.scalar(select(Message).where(Message.role == "user"))
        related = user.message_metadata["retrieval_debug"]["related"]
    assert related["pool_size"] == 3
    assert related["eligible"] == 3
    assert related["picked"] == [
        {"chunk_id": "p1", "rank": 1, "question": "Câu 1?"},
        {"chunk_id": "p2", "rank": 2, "question": "Câu 2?"},
        {"chunk_id": "p3", "rank": 3, "question": "Câu 3?"},
    ]
    assert related["verified"] == ["Câu 1?", "Câu 2?", "Câu 3?"]


def test_clicking_checked_answer_skips_deleted_document_and_disabled_group(api_db, monkeypatch, chat_settings) -> None:
    _seed_kb(api_db)
    _add_chunk(api_db, chunk_id="p1", document_id="d1", chunk_index=1, text="Nội dung p1.", section_path="Điều 1")
    with api_db() as session:
        session.add(
            Document(id="d2", dataset_id="g1", source_path="d2.md", content_hash="d2", status="deleted", title="d2")
        )
        session.add(Dataset(id="g2", name="Nhóm tắt", department="Phòng Tài chính", enabled=False))
        session.add(
            Document(id="d3", dataset_id="g2", source_path="d3.md", content_hash="d3", status="active", title="d3")
        )
        session.commit()
    _add_chunk(api_db, chunk_id="p2", document_id="d2", chunk_index=1, text="Nội dung p2.", section_path="Điều 2")
    _add_chunk(api_db, chunk_id="p3", document_id="d3", chunk_index=1, text="Nội dung p3.", section_path="Điều 3")
    # Đoạn còn dùng được nằm ở vị trí thứ hai trong related_pool đã lưu.
    pool = [
        {"chunk_id": "p2", "document_id": "d2", "source_name": "d2.md", "text": "Nội dung p2.", "section_path": "Điều 2"},
        {"chunk_id": "p1", "document_id": "d1", "source_name": "d1.md", "text": "Nội dung p1.", "section_path": "Điều 1"},
        {"chunk_id": "p3", "document_id": "d3", "source_name": "d3.md", "text": "Nội dung p3.", "section_path": "Điều 3"},
    ]
    client = _student(api_db)
    FakeChain(monkeypatch, related_pool=pool)
    generated: list[list[str]] = []

    def fake_generate(question, chunks, provider=None, budget=None):
        generated.append([chunk["chunk_id"] for chunk in chunks])
        return [f"Câu {index}?" for index in range(1, len(chunks) + 1)]

    monkeypatch.setattr(routes, "generate_related_questions", fake_generate)
    _add_question(api_db, "Học phí tính thế nào?")
    SuggestionVerifier(session_factory=api_db, answer_fn=routes._related_answer_fn(api_db)).sweep()

    events = _ask(client, "Học phí tính thế nào?")

    assert generated == [["p1"]]
    assert _event(events, "done")["related_pending"] is True
    with api_db() as session:
        user = session.scalar(select(Message).where(Message.role == "user"))
        related = user.message_metadata["retrieval_debug"]["related"]
    assert related["pool_size"] == 3
    assert related["eligible"] == 1
    assert related["picked"] == [{"chunk_id": "p1", "rank": 2, "question": "Câu 1?"}]


def test_stale_checked_answer_falls_back_to_normal_flow(api_db, monkeypatch, chat_settings) -> None:
    _seed_kb(api_db)
    client = _student(api_db)
    chain = FakeChain(monkeypatch)
    _add_question(api_db, "Học phí tính thế nào?")
    SuggestionVerifier(session_factory=api_db, answer_fn=routes._related_answer_fn(api_db)).sweep()
    _bump(api_db)

    events = _ask(client, "Học phí tính thế nào?")

    assert not any(event.get("step") == "suggestion" for event in events)
    assert chain.retrieve_calls == 1
    assert _event(events, "done")["answer"].startswith("Thu theo tín chỉ [1].")


def test_related_questions_are_checked_after_done(api_db, monkeypatch, chat_settings) -> None:
    _seed_kb(api_db)
    client = _student(api_db)
    chain = FakeChain(monkeypatch, failing={"Câu B?"})
    monkeypatch.setattr(routes, "generate_related_questions", lambda *a, **k: ["Câu A?", "Câu B?", "Câu C?"])

    events = _ask(client, "Học phí tính thế nào?")

    types = [event["type"] for event in events]
    assert types.index("done") < types.index("related") == len(types) - 1
    done = _event(events, "done")
    assert done["related_pending"] is True and done["related_questions"] == []
    assert _event(events, "related")["questions"] == ["Câu A?", "Câu C?"]
    # Chạy thử như câu kế tiếp: history có lượt vừa trả lời.
    question, history = next(call for call in chain.answer_calls if call[0] == "Câu A?")
    assert history[-2] == {"role": "user", "content": "Học phí tính thế nào?"}
    assert history[-1]["role"] == "assistant" and history[-1]["content"] == done["answer"]
    with api_db() as session:
        assistant = session.scalar(select(Message).where(Message.role == "assistant"))
        assert json.loads(assistant.related_questions) == ["Câu A?", "Câu C?"]
    detail = client.get(f"/api/conversations/{done['conversation_id']}").json()
    assert [m for m in detail["messages"] if m["role"] == "assistant"][0]["related_questions"] == ["Câu A?", "Câu C?"]

    # Bấm câu hỏi liên quan: nhận đúng câu trả lời đã chạy thử trong ngữ cảnh hội thoại.
    chain.answer_calls.clear()
    retrieves = chain.retrieve_calls
    monkeypatch.setattr(routes, "generate_related_questions", lambda *a, **k: ["Câu D?"])
    followup = _ask(client, "Câu A?", done["conversation_id"])
    assert any(event.get("step") == "suggestion" for event in followup)
    assert _event(followup, "done")["answer"].startswith("Trả lời Câu A? [1].")
    assert chain.retrieve_calls == retrieves
    assert all(call[0] != "Câu A?" for call in chain.answer_calls)


def test_related_questions_use_rewritten_query_and_related_pool(api_db, monkeypatch, chat_settings) -> None:
    _seed_kb(api_db)
    client = _student(api_db)
    FakeChain(monkeypatch, related_pool=RELATED_POOL)
    generated: list[tuple[str, list[str]]] = []

    def fake_generate(question, chunks, provider=None, budget=None):
        generated.append((question, [chunk["chunk_id"] for chunk in chunks]))
        return [f"Câu {index}?" for index in range(1, len(chunks) + 1)]

    monkeypatch.setattr(routes, "generate_related_questions", fake_generate)

    events = _ask(client, "Học phí tính thế nào?")

    done = _event(events, "done")
    assert generated == [("học phí tính thế nào?", ["p1", "p2", "p3"])]
    assert done["related_pending"] is True
    assert _event(events, "related")["questions"] == ["Câu 1?", "Câu 2?", "Câu 3?"]
    with api_db() as session:
        user = session.scalar(select(Message).where(Message.role == "user"))
        related = user.message_metadata["retrieval_debug"]["related"]
    assert related["pool_size"] == 4
    assert related["eligible"] == 3
    assert related["picked"] == [
        {"chunk_id": "p1", "rank": 1, "question": "Câu 1?"},
        {"chunk_id": "p2", "rank": 2, "question": "Câu 2?"},
        {"chunk_id": "p3", "rank": 3, "question": "Câu 3?"},
    ]
    assert related["verified"] == ["Câu 1?", "Câu 2?", "Câu 3?"]


def _tap_done(on_done: Callable[[], None]):
    """App bọc lại: gọi ``on_done`` ngay khi chunk chứa event `done` được gửi ra client."""

    async def tapped(scope, receive, send):
        async def tap_send(message):
            if message.get("type") == "http.response.body":
                for line in (message.get("body") or b"").decode("utf-8").splitlines():
                    if line.strip() and json.loads(line).get("type") == "done":
                        on_done()
            await send(message)

        await app(scope, receive, tap_send)

    return tapped


def test_done_does_not_wait_for_related_generation(api_db, monkeypatch, chat_settings) -> None:
    _seed_kb(api_db)
    seed_student_user(api_db, student_code="B21DCCN567", cohort="D21", major="CN")
    done_sent = threading.Event()
    client = TestClient(_tap_done(done_sent.set))
    login = client.post("/api/auth/student-login", json={"student_code": "B21DCCN567", "password": USER_TEST_PASSWORD})
    assert login.status_code == 200, login.text
    FakeChain(monkeypatch, related_pool=RELATED_POOL)

    def slow_generate(question, chunks, provider=None, budget=None):
        # Lời gọi sinh câu hỏi chỉ xong sau khi client đã nhận `done`.
        if not done_sent.wait(5):
            return []
        return ["Câu A?", "Câu B?"]

    monkeypatch.setattr(routes, "generate_related_questions", slow_generate)

    events = [json.loads(line) for line in client.post("/api/chat/stream", json={"message": "Học phí?"}).text.splitlines()]

    types = [event["type"] for event in events]
    assert types.index("done") < types.index("related")
    assert _event(events, "done")["related_pending"] is True
    assert _event(events, "related")["questions"] == ["Câu A?", "Câu B?"]
    with api_db() as session:
        assistant = session.scalar(select(Message).where(Message.role == "assistant"))
        assert json.loads(assistant.related_questions) == ["Câu A?", "Câu B?"]


def test_replaced_answer_drops_related_questions(api_db, monkeypatch, chat_settings) -> None:
    _seed_kb(api_db)
    client = _student(api_db)
    chain = FakeChain(monkeypatch, related_pool=RELATED_POOL)

    def uncited_stream(question, contexts, **_):
        yield StreamDelta(kind=CONTENT_DELTA, text="Thu theo tín chỉ.")

    monkeypatch.setattr(routes, "stream_answer_deltas_with_llm", uncited_stream)
    monkeypatch.setattr(routes, "generate_related_questions", lambda *a, **k: ["Câu A?", "Câu B?"])

    events = _ask(client, "Học phí tính thế nào?")

    assert _event(events, "replace")["answer_status"] == "no_context"
    done = _event(events, "done")
    assert events[-1] is done
    assert done["related_pending"] is False
    assert not any(event["type"] == "related" for event in events)
    assert chain.answer_calls == []
    with api_db() as session:
        assert session.scalar(select(Message).where(Message.role == "assistant")).related_questions is None


def test_related_generation_over_deadline_emits_empty_related(api_db, monkeypatch, chat_settings) -> None:
    _seed_kb(api_db)
    client = _student(api_db)
    chain = FakeChain(monkeypatch, related_pool=RELATED_POOL)
    monkeypatch.setattr(settings, "related_check_deadline_seconds", 1.0)
    release = threading.Event()

    def stuck_generate(question, chunks, provider=None, budget=None):
        release.wait(5)
        return ["Câu A?"]

    monkeypatch.setattr(routes, "generate_related_questions", stuck_generate)
    try:
        events = _ask(client, "Học phí tính thế nào?")
    finally:
        release.set()

    assert _event(events, "done")["related_pending"] is True
    assert events[-1] == {"type": "related", "questions": []}
    assert chain.answer_calls == []
    with api_db() as session:
        assert session.scalar(select(Message).where(Message.role == "assistant")).related_questions is None


def test_no_related_question_passes_emits_empty_related(api_db, monkeypatch, chat_settings) -> None:
    _seed_kb(api_db)
    client = _student(api_db)
    FakeChain(monkeypatch, failing={"Câu A?"})
    monkeypatch.setattr(routes, "generate_related_questions", lambda *a, **k: ["Câu A?"])

    events = _ask(client, "Học phí tính thế nào?")

    assert events[-1] == {"type": "related", "questions": []}
    with api_db() as session:
        assert session.scalar(select(Message).where(Message.role == "assistant")).related_questions is None


def test_related_question_over_deadline_is_dropped(api_db, monkeypatch, chat_settings) -> None:
    _seed_kb(api_db)
    client = _student(api_db)
    FakeChain(monkeypatch, slow={"Câu chậm?"})
    monkeypatch.setattr(settings, "related_check_deadline_seconds", 0.3)
    monkeypatch.setattr(routes, "generate_related_questions", lambda *a, **k: ["Câu chậm?", "Câu nhanh?"])

    events = _ask(client, "Học phí tính thế nào?")

    assert events[-1] == {"type": "related", "questions": ["Câu nhanh?"]}


def test_related_check_disabled_hides_related_questions(api_db, monkeypatch, chat_settings) -> None:
    _seed_kb(api_db)
    client = _student(api_db)
    FakeChain(monkeypatch)
    called = []
    monkeypatch.setattr(settings, "related_check_enabled", False)
    monkeypatch.setattr(routes, "generate_related_questions", lambda *a, **k: called.append(1) or ["Câu A?"])

    events = _ask(client, "Học phí tính thế nào?")

    assert events[-1]["type"] == "done"
    assert events[-1]["related_pending"] is False and events[-1]["related_questions"] == []
    assert called == []


def test_cache_hit_reuses_related_checks(api_db, monkeypatch, chat_settings) -> None:
    _seed_kb(api_db)
    client = _student(api_db)
    chain = FakeChain(monkeypatch)
    monkeypatch.setattr(routes, "generate_related_questions", lambda *a, **k: ["Câu A?"])

    first = _ask(client, "Học phí tính thế nào?")
    assert first[-1] == {"type": "related", "questions": ["Câu A?"]}
    checks = len(chain.answer_calls)

    second = _ask(client, "Học phí tính thế nào?")
    assert _event(second, "done")["from_cache"] is True
    assert second[-1] == {"type": "related", "questions": ["Câu A?"]}
    assert len(chain.answer_calls) == checks


# ==========================================
# Lượt bấm câu hỏi gợi ý: tập để bốc lưu cùng câu trả lời đã chạy thử
# ==========================================
def _seed_pool_chunks(session_factory) -> None:
    """Các đoạn p1..p4 của RELATED_POOL nằm trong kho (tài liệu d1, nhóm g1)."""
    with session_factory() as session:
        for index, chunk in enumerate(RELATED_POOL, start=1):
            session.add(
                Chunk(
                    id=chunk["chunk_id"],
                    document_id="d1",
                    chunk_index=index,
                    text=chunk["text"],
                    search_text=chunk["text"],
                    vector_id=f"v-{chunk['chunk_id']}",
                    chunk_metadata={"source_name": "d1.md", "section_path": chunk["section_path"]},
                )
            )
        session.commit()


def _related_pools(session_factory) -> dict[tuple[str, str], list[str] | None]:
    with session_factory() as session:
        return {
            (row.kind, row.question): None if row.related_pool is None else json.loads(row.related_pool)
            for row in session.scalars(select(SuggestionAnswer))
        }


def test_checked_answers_store_related_pool_without_mismatch(api_db, monkeypatch, chat_settings) -> None:
    _seed_kb(api_db)
    _seed_pool_chunks(api_db)
    client = _student(api_db)
    FakeChain(monkeypatch, related_pool=RELATED_POOL)
    monkeypatch.setattr(routes, "generate_related_questions", lambda *a, **k: ["Câu A?"])
    _add_question(api_db, "Học phí tính thế nào?")
    SuggestionVerifier(session_factory=api_db, answer_fn=routes._related_answer_fn(api_db)).sweep()

    _ask(client, "Học bổng xét thế nào?")

    pools = _related_pools(api_db)
    assert pools[("popular", "Học phí tính thế nào?")] == ["p1", "p2", "p3"]
    assert pools[("related", "Câu A?")] == ["p1", "p2", "p3"]


class RecordingGenerate:
    """generate_related_questions giả: ghi (câu hỏi, id đoạn), mỗi đoạn một câu."""

    def __init__(self) -> None:
        self.calls: list[tuple[str, list[str]]] = []

    def __call__(self, question, chunks, provider=None, budget=None):
        self.calls.append((question, [chunk["chunk_id"] for chunk in chunks]))
        return [f"Câu {chunk['chunk_id']}?" for chunk in chunks]


def _checked_popular(api_db, monkeypatch) -> tuple[TestClient, FakeChain]:
    """Sinh viên D21/CN và câu hỏi phổ biến đã chạy thử đạt với tập để bốc RELATED_POOL."""
    _seed_kb(api_db)
    _seed_pool_chunks(api_db)
    client = _student(api_db)
    chain = FakeChain(monkeypatch, related_pool=RELATED_POOL)
    _add_question(api_db, "Học phí tính thế nào?")
    SuggestionVerifier(session_factory=api_db, answer_fn=routes._related_answer_fn(api_db)).sweep()
    chain.answer_calls.clear()
    return client, chain


def _related_debug(api_db) -> dict:
    with api_db() as session:
        user = session.scalar(select(Message).where(Message.role == "user"))
        return user.message_metadata["retrieval_debug"]["related"]


def test_clicking_checked_question_generates_related_from_stored_pool(api_db, monkeypatch, chat_settings) -> None:
    client, chain = _checked_popular(api_db, monkeypatch)
    generate = RecordingGenerate()
    monkeypatch.setattr(routes, "generate_related_questions", generate)

    events = _ask(client, "Học phí tính thế nào?")

    assert any(event.get("step") == "suggestion" for event in events)
    assert generate.calls == [("Học phí tính thế nào?", ["p1", "p2", "p3"])]
    types = [event["type"] for event in events]
    assert types.index("done") < types.index("related") == len(types) - 1
    assert _event(events, "done")["related_pending"] is True
    assert _event(events, "related")["questions"] == ["Câu p1?", "Câu p2?", "Câu p3?"]
    assert chain.retrieve_calls == 0
    assert _related_debug(api_db) == {
        "pool_size": 3,
        "eligible": 3,
        "picked": [
            {"chunk_id": "p1", "rank": 1, "question": "Câu p1?"},
            {"chunk_id": "p2", "rank": 2, "question": "Câu p2?"},
            {"chunk_id": "p3", "rank": 3, "question": "Câu p3?"},
        ],
        "verified": ["Câu p1?", "Câu p2?", "Câu p3?"],
    }


def test_clicking_skips_chunks_of_deleted_documents_and_disabled_groups(api_db, monkeypatch, chat_settings) -> None:
    client, _ = _checked_popular(api_db, monkeypatch)
    with api_db() as session:
        session.add(Document(id="d-deleted", dataset_id="g1", source_path="old.md", content_hash="old", status="deleted"))
        session.add(Dataset(id="g-off", name="Nhóm tắt", enabled=False))
        session.add(Document(id="d-off", dataset_id="g-off", source_path="off.md", content_hash="off", status="active"))
        session.flush()
        session.get(Chunk, "p1").document_id = "d-deleted"
        session.get(Chunk, "p2").document_id = "d-off"
        session.commit()
    generate = RecordingGenerate()
    monkeypatch.setattr(routes, "generate_related_questions", generate)

    events = _ask(client, "Học phí tính thế nào?")

    assert generate.calls == [("Học phí tính thế nào?", ["p3"])]
    assert _event(events, "related")["questions"] == ["Câu p3?"]
    related = _related_debug(api_db)
    assert (related["pool_size"], related["eligible"]) == (3, 1)
    assert related["picked"] == [{"chunk_id": "p3", "rank": 3, "question": "Câu p3?"}]


def test_clicking_row_without_stored_pool_has_no_related(api_db, monkeypatch, chat_settings) -> None:
    client, _ = _checked_popular(api_db, monkeypatch)
    with api_db() as session:
        for row in session.scalars(select(SuggestionAnswer)):
            row.related_pool = None
        session.commit()
    generate = RecordingGenerate()
    monkeypatch.setattr(routes, "generate_related_questions", generate)

    events = _ask(client, "Học phí tính thế nào?")

    assert any(event.get("step") == "suggestion" for event in events)
    assert events[-1]["type"] == "done" and events[-1]["related_pending"] is False
    assert generate.calls == []


def test_store_key_and_staleness_follow_source_groups(api_db) -> None:
    _seed_kb(api_db)
    with api_db() as session:
        session.add(Dataset(id="g2", name="Khác", enabled=True))
        session.commit()
        key = store.content_key(store.KIND_POPULAR, "Câu?", BLANK)
        row = store.save_result(session, kind=store.KIND_POPULAR, key=key, question="Câu?", profile=BLANK, outcome=_answered("Câu?"))
        session.commit()
        assert json.loads(row.group_epochs) == {"g1": 0}
    # Nhóm không chứa nguồn đổi: câu trả lời vẫn còn mới.
    _bump(api_db, "g2")
    with api_db() as session:
        assert store.find_fresh(session, key) is not None
    _bump(api_db, "g1")
    with api_db() as session:
        assert store.find_fresh(session, key) is None
    assert store.content_key(store.KIND_RELATED, "Câu?", BLANK, ("a", "b")) != store.content_key(
        store.KIND_RELATED, "Câu?", BLANK, ("a", "c")
    )
