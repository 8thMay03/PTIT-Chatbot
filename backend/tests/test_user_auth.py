"""Test phiên sinh viên: băm mật khẩu, đăng nhập mã SV, chặn dò, me/logout, cookie hỏng.

Bao gồm: hash scrypt có salt; 401 giống hệt cho sai mật khẩu và mã SV không tồn tại;
429 theo IP + mã SV không khoá client khác (cả khi đứng sau proxy tin cậy — rút kinh
nghiệm R-01 FE-06); cookie hỏng/hết hạn/user đã xoá coi là chưa đăng nhập; cookie
người dùng không mở route admin; các route đăng ký/đăng nhập email đã bị gỡ.
"""

from __future__ import annotations

import base64
import time

import pytest
from fastapi.testclient import TestClient

from app.core import auth, user_auth
from app.core.config import settings
from app.db.models import User
from app.main import app
from tests.conftest import ADMIN_TEST_EMAIL, ADMIN_TEST_PASSWORD, USER_TEST_PASSWORD, seed_student_user, student_client_for
from tests.test_admin_auth import ADMIN_ROUTE_TABLE, admin_route_mocks  # noqa: F401 (fixture)

CODE = "B21DCCN567"


def _admin_body(password: str = ADMIN_TEST_PASSWORD, email: str = ADMIN_TEST_EMAIL) -> dict:
    return {"email": email, "password": password}


def _login(test_client: TestClient, password: str = USER_TEST_PASSWORD, code: str = CODE):
    return test_client.post("/api/auth/student-login", json={"student_code": code, "password": password})


def _set_user_cookie(test_client: TestClient, token: str) -> None:
    # Bỏ cookie server đã đặt (domain testserver.local) để chỉ còn token của test.
    test_client.cookies.delete(user_auth.USER_COOKIE_NAME)
    test_client.cookies.set(user_auth.USER_COOKIE_NAME, token, path=user_auth.USER_COOKIE_PATH)


# ==========================================
# Băm mật khẩu
# ==========================================
def test_hash_password_uses_salted_scrypt() -> None:
    first = user_auth.hash_password(USER_TEST_PASSWORD)
    second = user_auth.hash_password(USER_TEST_PASSWORD)

    assert first != second  # salt ngẫu nhiên
    scheme, n, r, p, salt, digest = first.split("$")
    assert (scheme, n, r, p) == ("scrypt", str(user_auth.SCRYPT_N), "8", "1")
    assert len(base64.urlsafe_b64decode(salt + "==")) == user_auth.SCRYPT_SALT_BYTES
    assert USER_TEST_PASSWORD not in first
    assert user_auth.verify_password(USER_TEST_PASSWORD, first)
    assert not user_auth.verify_password(USER_TEST_PASSWORD + "x", first)


@pytest.mark.parametrize(
    "stored",
    [
        None,
        "",
        "plain-text-password",
        "bcrypt$12$abc",
        "scrypt$abc$8$1$c2FsdA$aGFzaA",
        "scrypt$16384$8$1$!!!$aGFzaA",
        "scrypt$999999999$8$1$c2FsdA$aGFzaA",  # N quá lớn: từ chối thay vì treo request
        "scrypt$16384$8$1$$",
    ],
)
def test_verify_password_rejects_malformed_hash(stored) -> None:
    assert user_auth.verify_password(USER_TEST_PASSWORD, stored) is False


# ==========================================
# Route email đã bị gỡ
# ==========================================
@pytest.mark.parametrize("path", ["/api/auth/register", "/api/auth/login"])
def test_email_auth_routes_are_removed(api_db, client, path) -> None:
    response = client.post(path, json={"email": "sv@stu.ptit.edu.vn", "password": USER_TEST_PASSWORD})
    assert response.status_code in (404, 405)


# ==========================================
# Đăng nhập mã SV: 401 đồng nhất, chặn dò
# ==========================================
def test_wrong_password_and_unknown_code_get_identical_401(api_db) -> None:
    seed_student_user(api_db, student_code=CODE)

    wrong_password = _login(TestClient(app), "sai-mat-khau-roi")
    unknown_code = _login(TestClient(app), "sai-mat-khau-roi", code="B21DCCN999")

    assert wrong_password.status_code == unknown_code.status_code == 401
    assert wrong_password.json() == unknown_code.json()
    assert "ptit_user" not in wrong_password.headers.get("set-cookie", "")


def test_unknown_code_still_runs_a_password_hash(api_db, client, monkeypatch) -> None:
    """Mã SV không tồn tại vẫn băm mật khẩu để thời gian phản hồi không lộ mã nào có tài khoản."""
    calls = []
    real_burn = user_auth.burn_password_check
    monkeypatch.setattr(user_auth, "burn_password_check", lambda pw: calls.append(pw) or real_burn(pw))

    assert _login(client, "abcdefgh", code="B21DCCN999").status_code == 401
    assert calls == ["abcdefgh"]


def test_login_bruteforce_is_throttled_without_locking_others(api_db) -> None:
    seed_student_user(api_db, student_code=CODE)
    seed_student_user(api_db, student_code="B21DCCN568")
    attacker = TestClient(app)

    for _ in range(settings.user_auth_max_failures):
        assert _login(attacker, "sai-mat-khau").status_code == 401

    # Cùng IP + mã SV: kể cả mật khẩu đúng cũng 429 trong cửa sổ.
    blocked = _login(attacker)
    assert blocked.status_code == 429
    assert "thử lại" in blocked.json()["detail"]

    # Tài khoản khác trên cùng IP không bị khoá.
    assert _login(attacker, code="B21DCCN568").status_code == 200


def test_login_throttle_behind_trusted_proxy_uses_real_client_ip(api_db, monkeypatch) -> None:
    """R-01 FE-06: sau proxy tin cậy, client khác (IP thật khác) vẫn đăng nhập được."""
    monkeypatch.setattr(settings, "trusted_proxy_ips", "testclient,10.0.0.0/8")
    seed_student_user(api_db, student_code=CODE)

    attacker = TestClient(app, headers={"X-Forwarded-For": "203.0.113.66"})
    for _ in range(settings.user_auth_max_failures):
        assert _login(attacker, "sai").status_code == 401
    assert _login(attacker).status_code == 429

    # Chủ tài khoản ở IP khác (qua hai lớp proxy tin cậy) không bị ảnh hưởng.
    owner = TestClient(app, headers={"X-Forwarded-For": "198.51.100.7, 10.1.2.3"})
    assert _login(owner).status_code == 200


def test_forwarded_for_is_ignored_from_untrusted_peer(api_db, monkeypatch) -> None:
    """Gọi thẳng backend không giả được IP: XFF bị bỏ qua khi peer không phải proxy tin cậy."""
    monkeypatch.setattr(settings, "trusted_proxy_ips", "10.0.0.1")
    seed_student_user(api_db, student_code=CODE)

    for index in range(settings.user_auth_max_failures):
        spoofing = TestClient(app, headers={"X-Forwarded-For": f"203.0.113.{index}"})
        assert _login(spoofing, "sai").status_code == 401
    fresh_spoof = TestClient(app, headers={"X-Forwarded-For": "198.51.100.200"})
    assert _login(fresh_spoof).status_code == 429


def test_successful_login_clears_failure_counter(api_db) -> None:
    seed_student_user(api_db, student_code=CODE)
    device = TestClient(app)
    for _ in range(settings.user_auth_max_failures - 1):
        _login(device, "sai")
    assert _login(device).status_code == 200
    assert _login(device, "sai").status_code == 401


# ==========================================
# Phiên: me / logout / cookie hỏng
# ==========================================
def test_me_without_cookie_is_unauthenticated(api_db, client) -> None:
    response = client.get("/api/auth/me")
    assert response.status_code == 200
    assert response.json() == {"authenticated": False, "user": None}


def test_me_returns_student_profile_after_login(api_db) -> None:
    seed_student_user(api_db, student_code=CODE, cohort="D21", major="CN")
    test_client = TestClient(app)
    assert _login(test_client).status_code == 200

    me = test_client.get("/api/auth/me").json()

    assert me["authenticated"] is True
    assert (me["user"]["student_code"], me["user"]["cohort"], me["user"]["major"]) == (CODE, "D21", "CN")


@pytest.mark.parametrize("cookie_mode", ["garbage", "tampered", "expired", "deleted_user", "admin_token"])
def test_me_treats_invalid_cookie_as_logged_out(api_db, admin_credentials, cookie_mode) -> None:
    test_client, user_id = student_client_for(api_db, student_code=CODE)
    if cookie_mode == "garbage":
        _set_user_cookie(test_client, "khong.phai.token")
    elif cookie_mode == "tampered":
        token = user_auth.sign_user_token(user_id, time.time() + 3600)
        head, signature = token.rsplit(".", 1)
        _set_user_cookie(test_client, f"{head}.{'A' if signature[0] != 'A' else 'B'}{signature[1:]}")
    elif cookie_mode == "expired":
        _set_user_cookie(test_client, user_auth.sign_user_token(user_id, time.time() - 60))
    elif cookie_mode == "deleted_user":
        with api_db() as db:
            db.delete(db.get(User, user_id))
            db.commit()
    elif cookie_mode == "admin_token":
        token, _ = auth.issue_admin_session()
        _set_user_cookie(test_client, token)

    response = test_client.get("/api/auth/me")

    assert response.status_code == 200
    assert response.json()["authenticated"] is False
    assert response.json()["user"] is None


def test_token_for_other_user_id_cannot_be_forged(api_db) -> None:
    """Đổi user_id trong token giữ nguyên chữ ký → chữ ký sai → chưa đăng nhập."""
    test_client, user_id = student_client_for(api_db, student_code=CODE)
    victim_id = seed_student_user(api_db, student_code="B21DCCN568")
    token = user_auth.sign_user_token(user_id, time.time() + 3600)
    _set_user_cookie(test_client, token.replace(user_id, victim_id))

    assert test_client.get("/api/auth/me").json()["authenticated"] is False


def test_logout_clears_user_cookie_without_issuing_other_cookies(api_db) -> None:
    seed_student_user(api_db, student_code=CODE)
    test_client = TestClient(app)
    assert _login(test_client).status_code == 200

    response = test_client.post("/api/auth/logout")

    assert response.status_code == 200
    assert response.json()["authenticated"] is False
    cookies = response.headers.get_list("set-cookie")
    assert len(cookies) == 1
    assert cookies[0].startswith("ptit_user=") and "max-age=0" in cookies[0].lower()
    assert test_client.get("/api/auth/me").json()["authenticated"] is False


def test_logout_without_session_still_succeeds(api_db, client) -> None:
    response = client.post("/api/auth/logout")
    assert response.status_code == 200
    assert response.json()["authenticated"] is False


# ==========================================
# Cookie người dùng không leo thang thành admin
# ==========================================
@pytest.mark.parametrize(("method", "path", "kwargs"), ADMIN_ROUTE_TABLE)
def test_user_cookie_cannot_open_admin_routes(
    method, path, kwargs, admin_credentials, admin_route_mocks, api_db  # noqa: F811
) -> None:
    test_client, _ = student_client_for(api_db, student_code=CODE)
    # Thêm cả cookie ptit_admin chứa token người dùng: khóa ký khác nhau nên vẫn bị từ chối.
    test_client.cookies.set(
        auth.ADMIN_COOKIE_NAME,
        test_client.cookies.get(user_auth.USER_COOKIE_NAME),
        path=auth.ADMIN_COOKIE_PATH,
    )

    response = test_client.request(method, path, **kwargs)

    assert response.status_code == 401, (method, path, response.text)
    assert response.json()["detail"] == auth.ADMIN_401_DETAIL


def test_admin_login_throttle_behind_trusted_proxy_does_not_lock_other_clients(
    admin_credentials, monkeypatch
) -> None:
    """R-01 FE-06: client gửi sai 5 lần không khoá admin ở IP khác qua proxy."""
    monkeypatch.setattr(settings, "trusted_proxy_ips", "testclient")
    attacker = TestClient(app, headers={"X-Forwarded-For": "10.0.0.66"})
    for _ in range(auth.LOGIN_MAX_FAILURES):
        assert attacker.post("/api/admin/login", json=_admin_body("sai")).status_code == 401
    assert attacker.post("/api/admin/login", json=_admin_body()).status_code == 429

    admin = TestClient(app, headers={"X-Forwarded-For": "10.0.0.1"})
    assert admin.post("/api/admin/login", json=_admin_body()).status_code == 200
