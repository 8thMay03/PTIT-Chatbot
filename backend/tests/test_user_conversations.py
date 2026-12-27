"""Test hội thoại theo tài khoản sinh viên (AC-04).

Hai client đăng nhập cùng tài khoản thấy cùng lịch sử; tài khoản khác nhận 404 và
không nối tin nhắn được; người chưa đăng nhập nhận 401; đăng xuất thu hồi quyền chat;
admin thấy owner ``user:<id>``.
"""

from __future__ import annotations

import json

from fastapi.testclient import TestClient

from app.db.models import User
from app.main import app
from tests.conftest import USER_TEST_PASSWORD, seed_student_user, student_client_for
from tests.test_conversation_sessions import _chat, _stream, rag_mocks  # noqa: F401 (fixture)

CODE = "B21DCCN567"
OTHER_CODE = "B21DCCN568"


def _ids(test_client: TestClient) -> set[str]:
    response = test_client.get("/api/conversations")
    assert response.status_code == 200, response.text
    return {item["id"] for item in response.json()["conversations"]}


def test_same_account_on_two_devices_sees_same_history(api_db, rag_mocks) -> None:  # noqa: F811
    laptop, _ = student_client_for(api_db, student_code=CODE)
    phone, _ = student_client_for(api_db, student_code=CODE)

    from_laptop = _chat(laptop, "Học phí kỳ này?").json()["conversation_id"]
    phone_response = _stream(phone, "Lịch thi?")
    assert phone_response.status_code == 200, phone_response.text
    from_phone = json.loads(phone_response.text.splitlines()[0])["conversation_id"]

    assert _ids(laptop) == _ids(phone) == {from_laptop, from_phone}
    # Nối tiếp hội thoại tạo trên thiết bị khác của cùng tài khoản.
    assert _chat(phone, "Hỏi tiếp", conversation_id=from_laptop).status_code == 200
    assert laptop.get(f"/api/conversations/{from_laptop}").json()["message_count"] == 4


def test_other_account_gets_404_and_anonymous_gets_401(api_db, rag_mocks) -> None:  # noqa: F811
    owner, _ = student_client_for(api_db, student_code=CODE)
    conversation_id = _chat(owner, "Điều kiện tốt nghiệp?").json()["conversation_id"]

    other_account, _ = student_client_for(api_db, student_code=OTHER_CODE)
    anonymous = TestClient(app)

    assert anonymous.get("/api/conversations").status_code == 401
    assert anonymous.get(f"/api/conversations/{conversation_id}").status_code == 401
    assert (
        anonymous.patch(f"/api/conversations/{conversation_id}", json={"title": "Đổi"}).status_code
        == 401
    )
    assert anonymous.delete(f"/api/conversations/{conversation_id}").status_code == 401
    assert anonymous.delete("/api/conversations").status_code == 401
    assert _chat(anonymous, "Nối", conversation_id=conversation_id).status_code == 401
    assert _stream(anonymous, "Nối", conversation_id=conversation_id).status_code == 401

    assert conversation_id not in _ids(other_account)
    assert other_account.get(f"/api/conversations/{conversation_id}").status_code == 404
    assert (
        other_account.patch(f"/api/conversations/{conversation_id}", json={"title": "Đổi"}).status_code
        == 404
    )
    assert other_account.delete(f"/api/conversations/{conversation_id}").status_code == 404
    assert _chat(other_account, "Nối", conversation_id=conversation_id).status_code == 404
    assert _stream(other_account, "Nối", conversation_id=conversation_id).status_code == 404

    detail = owner.get(f"/api/conversations/{conversation_id}").json()
    assert detail["message_count"] == 2
    assert detail["title"] != "Đổi"


def test_logout_revokes_chat_access(api_db, rag_mocks) -> None:  # noqa: F811
    seed_student_user(api_db, student_code=CODE)
    browser = TestClient(app)
    login = browser.post("/api/auth/student-login", json={"student_code": CODE, "password": USER_TEST_PASSWORD})
    assert login.status_code == 200
    account_id = _chat(browser, "Hỏi khi đã đăng nhập").json()["conversation_id"]

    assert browser.post("/api/auth/logout").status_code == 200

    assert browser.get("/api/conversations").status_code == 401
    assert browser.get(f"/api/conversations/{account_id}").status_code == 401
    assert _chat(browser, "Hỏi sau khi đăng xuất").status_code == 401
    assert _stream(browser, "Hỏi sau khi đăng xuất").status_code == 401

    # Đăng nhập lại: thấy hội thoại tài khoản trước đó.
    again, _ = student_client_for(api_db, student_code=CODE)
    assert _ids(again) == {account_id}


def test_deleted_user_cookie_is_unauthorized(api_db, rag_mocks) -> None:  # noqa: F811
    browser, user_id = student_client_for(api_db, student_code=CODE)
    account_id = _chat(browser, "Câu hỏi").json()["conversation_id"]
    with api_db() as db:
        db.delete(db.get(User, user_id))
        db.commit()

    assert browser.get("/api/conversations").status_code == 401
    assert browser.get(f"/api/conversations/{account_id}").status_code == 401


def test_admin_sees_account_owner_key(api_db, rag_mocks, admin_client) -> None:  # noqa: F811
    browser, user_id = student_client_for(api_db, student_code=CODE)
    conversation_id = _chat(browser, "Câu của tài khoản").json()["conversation_id"]

    # Owner là users.id (fk_conversations_user, 0014).
    listing = admin_client.get("/api/admin/conversations", params={"owner": user_id})
    assert listing.status_code == 200
    assert listing.json()["total"] == 1
    assert listing.json()["conversations"][0]["owner"] == user_id
    detail = admin_client.get(f"/api/admin/conversations/{conversation_id}")
    assert detail.json()["owner"] == user_id
