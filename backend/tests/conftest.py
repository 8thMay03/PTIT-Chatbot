"""Fixtures dùng chung cho test backend (FE-06).

- ``admin_credentials``: bật email + mật khẩu admin trên settings CHỈ trong phạm vi test
  (monkeypatch tự phục hồi); test không dùng fixture này vẫn thấy hành vi fail
  closed mặc định.
- ``login_admin``: đăng nhập admin cho một TestClient bất kỳ.
- ``client``: TestClient cookie jar riêng, chưa đăng nhập.
- ``admin_client``: TestClient đã có cookie phiên admin hợp lệ.
- ``api_db``: thay dependency ``get_session`` và ``get_session_factory`` bằng SQLite
  tạm trong ``tmp_path`` để test hội thoại không ghi vào DB dev.
- ``register_user`` / ``login_user``: đăng ký/đăng nhập tài khoản người dùng cho một
  TestClient (landing-user-auth); cần ``api_db``.
- ``_isolated_chat_limits`` (autouse): hạn mức chat và khóa "một lượt đang chạy" (BE-10)
  sạch mỗi test; ngưỡng vẫn là mặc định, test cần gửi nhiều câu thì tự nâng ngưỡng.
- ``config_store_db`` (autouse): bảng cấu hình đã lưu (PUT /config, lifespan) và kho
  mô hình (``model_profiles``) trỏ sang SQLite tạm, dọn sau mỗi test; không test nào
  đọc/ghi cấu hình trong DB dev.
- ``_no_startup_vector_adoption`` (autouse): lifespan không gán chữ ký embedding cho đoạn
  trong DB dev (``pipeline.adopt_unsigned_vectors``).
- ``_ready_embedding`` (autouse): embedder dùng chung (BE-13) là ``HashEmbeddingModel``
  ``VECTOR_DIM`` chiều, đã ``ready``; suite không cần key embedding thật và không gọi
  mạng. Settings ``embedding_*`` (bị đổi khi test chọn profile embedding) được khôi phục.
  Test cần trạng thái thật thì gọi ``embedding_runtime.reset()``.
- ``_isolated_llm_provider_cache`` (autouse): cache provider LLM theo dấu vân tay cấu hình
  (BE-12) rỗng mỗi test, để provider/đăng ký của test trước không lọt sang test sau.
- ``_no_real_http`` (autouse): chặn request mạng thật qua ``httpx.HTTPTransport`` (SDK
  OpenAI, Gemini provider). Test tiêm ``httpx.MockTransport``; TestClient không bị ảnh hưởng.
"""

from __future__ import annotations

import time
from uuid import uuid4

import httpx
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, delete, select
from sqlalchemy.orm import sessionmaker

from app.core import auth, rate_limit, user_auth
from app.core import config_store, model_profiles
from app.core.config import settings
from app.core.student_identity import parse_student_code
from app.db import get_session, get_session_factory
from app.db.models import AppConfigOverride, Base, ModelProfile, User
from app.embeddings import HashEmbeddingModel, embedding_runtime
from app.llm import reset_llm_provider_cache
from app.main import app

ADMIN_TEST_EMAIL = "admin@ptit.edu.vn"
ADMIN_TEST_PASSWORD = "unit-test-admin-password"
ADMIN_TEST_SECRET = "unit-test-session-secret"
USER_TEST_PASSWORD = "mat-khau-sinh-vien-1"
# Băm một lần cho cả suite để seed sinh viên nhanh trong mọi test.
_TEST_USER_PASSWORD_HASH = user_auth.hash_password(USER_TEST_PASSWORD)


@pytest.fixture(autouse=True)
def _no_related_questions(monkeypatch):
    """Không sinh câu hỏi liên quan (CN04) trong test chat; test riêng tự bật lại."""
    monkeypatch.setattr(settings, "related_questions_count", 0)


@pytest.fixture(autouse=True)
def _isolated_admin_login_state():
    """Mỗi test bắt đầu/kết thúc với bộ đếm chặn dò mật khẩu sạch (admin và người dùng)."""
    auth.reset_login_attempts()
    yield
    auth.reset_login_attempts()


@pytest.fixture(autouse=True)
def _isolated_chat_limits():
    """Mỗi test bắt đầu/kết thúc với bộ đếm hạn mức chat và khóa lượt chat sạch."""
    rate_limit.reset_chat_limits()
    yield
    rate_limit.reset_chat_limits()


@pytest.fixture(autouse=True)
def _no_real_http(monkeypatch):
    def _blocked(self, request):
        raise RuntimeError(f"Test không được gọi mạng thật: {request.method} {request.url.host}")

    monkeypatch.setattr(httpx.HTTPTransport, "handle_request", _blocked)


@pytest.fixture(autouse=True)
def _isolated_llm_provider_cache():
    reset_llm_provider_cache()
    yield
    reset_llm_provider_cache()


@pytest.fixture(autouse=True)
def _no_startup_vector_adoption(monkeypatch):
    """Lifespan gán chữ ký embedding cho đoạn cũ trong DB thật; test có lifespan không được chạm DB dev."""
    from app.ingestion import pipeline

    monkeypatch.setattr(pipeline, "adopt_unsigned_vectors", lambda: 0)


@pytest.fixture(autouse=True)
def _ready_embedding():
    # Chọn profile embedding đổi embedder ngay (ghi settings embedding_*): khôi phục sau mỗi test.
    fields = model_profiles._EMBEDDING_SETTINGS_FIELDS
    saved = {field: getattr(settings, field) for field in fields}
    embedding_runtime.override(HashEmbeddingModel(dimensions=settings.vector_dim))
    yield
    embedding_runtime.reset()
    for field, value in saved.items():
        setattr(settings, field, value)


@pytest.fixture(scope="session")
def _config_store_session_factory(tmp_path_factory):
    engine = create_engine(
        f"sqlite:///{(tmp_path_factory.mktemp('config-store') / 'config.db').as_posix()}",
        connect_args={"check_same_thread": False},
    )
    AppConfigOverride.__table__.create(engine)
    ModelProfile.__table__.create(engine)
    yield sessionmaker(bind=engine, autoflush=False, autocommit=False, future=True)
    engine.dispose()


@pytest.fixture(autouse=True)
def config_store_db(_config_store_session_factory, monkeypatch):
    """Session factory của bảng cấu hình đã lưu, trỏ sang SQLite tạm dùng chung, rỗng mỗi test."""
    monkeypatch.setattr(config_store, "SessionLocal", _config_store_session_factory)
    yield _config_store_session_factory
    with _config_store_session_factory() as session:
        session.execute(delete(AppConfigOverride))
        session.execute(delete(ModelProfile))
        session.commit()
    model_profiles._set_running_embedding(None, None)


@pytest.fixture
def admin_credentials(monkeypatch):
    monkeypatch.setattr(settings, "admin_email", ADMIN_TEST_EMAIL)
    monkeypatch.setattr(settings, "admin_password", ADMIN_TEST_PASSWORD)
    monkeypatch.setattr(settings, "admin_session_secret", ADMIN_TEST_SECRET)


@pytest.fixture
def login_admin(admin_credentials):
    """Đăng nhập admin trên TestClient được truyền vào rồi trả lại client đó."""

    def _login(test_client: TestClient) -> TestClient:
        response = test_client.post(
            "/api/admin/login", json={"email": ADMIN_TEST_EMAIL, "password": ADMIN_TEST_PASSWORD}
        )
        assert response.status_code == 200, response.text
        return test_client

    return _login


@pytest.fixture
def client():
    """TestClient với cookie jar riêng, chưa đăng nhập admin."""
    return TestClient(app)


@pytest.fixture
def admin_client(login_admin):
    """TestClient đã đăng nhập admin (cookie ptit_admin hợp lệ)."""
    return login_admin(TestClient(app))


@pytest.fixture
def api_db(tmp_path):
    """Chạy app với get_session/get_session_factory trỏ sang SQLite tạm; trả về session factory để seed dữ liệu."""
    engine = create_engine(
        f"sqlite:///{(tmp_path / 'api-test.db').as_posix()}",
        connect_args={"check_same_thread": False},
    )
    Base.metadata.create_all(engine)
    test_session_factory = sessionmaker(
        bind=engine, autoflush=False, autocommit=False, future=True
    )

    def override_get_session():
        with test_session_factory() as session:
            yield session

    app.dependency_overrides[get_session] = override_get_session
    app.dependency_overrides[get_session_factory] = lambda: test_session_factory
    try:
        yield test_session_factory
    finally:
        app.dependency_overrides.pop(get_session, None)
        app.dependency_overrides.pop(get_session_factory, None)
        engine.dispose()


@pytest.fixture
def register_user(api_db):
    """Đăng ký tài khoản trên TestClient được truyền vào; trả response JSON."""

    def _register(
        test_client: TestClient,
        email: str = "sv@stu.ptit.edu.vn",
        password: str = USER_TEST_PASSWORD,
        full_name: str = "Nguyễn Văn A",
    ) -> dict:
        response = test_client.post(
            "/api/auth/register",
            json={"email": email, "password": password, "full_name": full_name},
        )
        assert response.status_code == 201, response.text
        return response.json()

    return _register


@pytest.fixture
def login_user(api_db):
    """Đăng nhập tài khoản có sẵn trên TestClient được truyền vào; trả response JSON."""

    def _login(
        test_client: TestClient,
        email: str = "sv@stu.ptit.edu.vn",
        password: str = USER_TEST_PASSWORD,
    ) -> dict:
        response = test_client.post("/api/auth/login", json={"email": email, "password": password})
        assert response.status_code == 200, response.text
        return response.json()

    return _login


def seed_student_user(
    session_factory,
    *,
    student_code: str = "B21DCCN000",
    email: str | None = None,
    full_name: str = "Sinh viên thử",
    cohort: str | None = None,
    major: str | None = None,
    is_active: bool = True,
) -> str:
    """Tạo (hoặc lấy lại) 1 tài khoản sinh viên trong ``session_factory`` và trả về ``user.id``."""
    with session_factory() as session:
        existing = session.scalar(select(User).where(User.student_code == student_code))
        if existing is not None:
            return existing.id
        user = User(
            id=f"u-{uuid4().hex[:12]}",
            email=email,
            student_code=student_code,
            full_name=full_name,
            password_hash=_TEST_USER_PASSWORD_HASH,
            auth_source="password",
            role="student",
            cohort=cohort,
            major=major,
            is_active=is_active,
        )
        session.add(user)
        session.commit()
        return user.id


def issue_student_token(
    session_factory,
    *,
    student_code: str = "B21DCCN000",
    email: str | None = None,
    full_name: str = "Sinh viên thử",
    cohort: str | None = None,
    major: str | None = None,
    is_active: bool = True,
) -> tuple[str, str]:
    """Seed sinh viên và ký token cookie ``ptit_user`` -> ``(user_id, token)``."""
    user_id = seed_student_user(
        session_factory,
        student_code=student_code,
        email=email,
        full_name=full_name,
        cohort=cohort,
        major=major,
        is_active=is_active,
    )
    token = user_auth.sign_user_token(user_id, time.time() + 24 * 3600)
    return user_id, token


def student_client_for(
    session_factory,
    test_client: TestClient | None = None,
    *,
    student_code: str = "B21DCCN000",
    email: str | None = None,
    full_name: str = "Sinh viên thử",
    cohort: str | None = None,
    major: str | None = None,
    **client_kwargs,
) -> tuple[TestClient, str]:
    """Gắn cookie phiên sinh viên hợp lệ vào ``test_client`` (hoặc client mới)."""
    user_id, token = issue_student_token(
        session_factory,
        student_code=student_code,
        email=email,
        full_name=full_name,
        cohort=cohort,
        major=major,
    )
    client = test_client or TestClient(app, **client_kwargs)
    client.cookies.set(user_auth.USER_COOKIE_NAME, token, path=user_auth.USER_COOKIE_PATH)
    return client, user_id


@pytest.fixture
def student_client(api_db):
    """TestClient đã đăng nhập 1 sinh viên thử trong ``api_db``."""
    client, _user_id = student_client_for(api_db)
    return client


@pytest.fixture
def make_student_client(api_db):
    """Tạo TestClient mới đã đăng nhập sinh viên theo mã SV truyền vào."""
    counter = {"seq": 1}

    def _make(code: str | None = None, **client_kwargs) -> TestClient:
        resolved = code or f"B21DCCN{counter['seq']:03d}"
        counter["seq"] += 1
        client, _user_id = student_client_for(api_db, student_code=resolved, **client_kwargs)
        return client

    return _make
