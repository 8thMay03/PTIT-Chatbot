"""Test ``DELETE /api/conversations`` (student-settings, AC-05).

Xoá toàn bộ hội thoại của owner phiên hiện tại (tài khoản hoặc ẩn danh) kèm tin
nhắn; không đụng hội thoại của owner khác; cookie admin không đổi owner (giống
``GET /api/conversations``).
"""

from __future__ import annotations

from fastapi.testclient import TestClient
from sqlalchemy import func, select

from app.db.models import Conversation, Message
from app.main import app
from tests.test_conversation_sessions import _chat, rag_mocks  # noqa: F401 (fixture)

OTHER_EMAIL = "ban@stu.ptit.edu.vn"


def _ids(test_client: TestClient) -> set[str]:
    response = test_client.get("/api/conversations")
    assert response.status_code == 200, response.text
    return {item["id"] for item in response.json()["conversations"]}


def test_deletes_all_user_conversations_and_messages(api_db, rag_mocks, student_client) -> None:  # noqa: F811
    first = _chat(student_client, "Học phí?").json()["conversation_id"]
    second = _chat(student_client, "Lịch thi?").json()["conversation_id"]
    assert _ids(student_client) == {first, second}

    response = student_client.delete("/api/conversations")

    assert response.status_code == 200, response.text
    assert response.json() == {"deleted": 2}
    assert _ids(student_client) == set()
    assert student_client.get(f"/api/conversations/{first}").status_code == 404
    with api_db() as db:
        assert db.scalar(select(func.count(Message.id)).where(Message.conversation_id.in_([first, second]))) == 0


def test_owner_without_conversations_gets_zero(api_db, student_client) -> None:
    response = student_client.delete("/api/conversations")

    assert response.status_code == 200, response.text
    assert response.json() == {"deleted": 0}


def test_does_not_touch_other_owners(api_db, rag_mocks, register_user) -> None:  # noqa: F811
    account = TestClient(app)
    register_user(account)
    account_id = _chat(account, "Điều kiện tốt nghiệp?").json()["conversation_id"]

    other_account = TestClient(app)
    register_user(other_account, email=OTHER_EMAIL)
    other_id = _chat(other_account, "Học bổng?").json()["conversation_id"]

    third_account = TestClient(app)
    register_user(third_account, email="ban2@stu.ptit.edu.vn")
    third_id = _chat(third_account, "Rèn luyện?").json()["conversation_id"]

    assert account.delete("/api/conversations").json() == {"deleted": 1}

    assert _ids(account) == set()
    assert _ids(other_account) == {other_id}
    assert _ids(third_account) == {third_id}
    with api_db() as db:
        assert db.get(Conversation, account_id) is None
        assert db.get(Conversation, other_id) is not None


def test_admin_cookie_does_not_change_owner(api_db, rag_mocks, make_student_client, login_admin) -> None:  # noqa: F811
    """Admin xoá toàn bộ ở trang chat chỉ xoá hội thoại của chính phiên SV đó."""
    student = make_student_client("B21DCCN001")
    student_id = _chat(student, "Học phần?").json()["conversation_id"]
    admin_browser = login_admin(make_student_client("B21DCCN002"))
    admin_own = _chat(admin_browser, "Câu hỏi của admin").json()["conversation_id"]

    response = admin_browser.delete("/api/conversations")

    assert response.status_code == 200, response.text
    assert response.json() == {"deleted": 1}
    assert _ids(student) == {student_id}
    with api_db() as db:
        assert db.get(Conversation, admin_own) is None
        assert db.get(Conversation, student_id) is not None


def test_single_delete_route_still_works(api_db, rag_mocks, student_client) -> None:  # noqa: F811
    """Route mới không đè ``DELETE /conversations/{id}``."""
    keep = _chat(student_client, "Giữ lại").json()["conversation_id"]
    drop = _chat(student_client, "Xoá đi").json()["conversation_id"]

    response = student_client.delete(f"/api/conversations/{drop}")

    assert response.json() == {"id": drop, "deleted": True}
    assert _ids(student_client) == {keep}
