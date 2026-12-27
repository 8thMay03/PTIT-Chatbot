"""Mô hình LLM riêng cho các bước xử lý truy vấn (sửa câu, rewrite, multi-query LLM).

- Không chọn profile thì các bước truy vấn dùng model chat; chọn thì dùng provider dựng từ
  profile, model chat giữ nguyên.
- Mức suy luận (mặc định "none") gửi kèm mỗi bước; model từ chối thì gọi lại không kèm và
  lần sau không gửi.
- ``POST /api/model-profiles/query-llm`` chọn/bỏ chọn, lưu DB và nạp lại sau restart; profile
  đang được chọn không xoá được, sửa thì áp lại.

Bảng chạy trên SQLite tạm (fixture ``config_store_db`` trong conftest).
"""

from __future__ import annotations

import pytest
from cryptography.fernet import Fernet

from app.core import config_store
from app.core.config import _INITIAL_SETTINGS, settings
from app.db.models import AppConfigOverride
from app.generation import llm as generation_llm
from app.generation.query_rewriter import VietnameseQueryRewriter
from app.llm import (
    BaseLLMProvider,
    OpenAICompatibleProvider,
    get_llm_provider,
    get_query_llm_provider,
)
from app.llm.factory import reset_llm_provider_cache
from app.llm.providers.gemini_provider import GeminiProvider

TEST_API_KEY = "sk-unit-test-query-llm-key-0123456789"
QUERY_BASE_URL = "https://api.openai.com/v1"


@pytest.fixture(autouse=True)
def _restore_settings():
    snapshot = settings.model_dump()
    reset_llm_provider_cache()
    generation_llm._rejected_query_efforts.clear()
    yield
    for field, value in snapshot.items():
        setattr(settings, field, value)
    reset_llm_provider_cache()
    generation_llm._rejected_query_efforts.clear()


@pytest.fixture
def encryption_key(monkeypatch) -> str:
    key = Fernet.generate_key().decode()
    monkeypatch.setattr(settings, "config_encryption_key", key)
    return key


def _create(client, **body) -> dict:
    response = client.post("/api/model-profiles", json=body)
    assert response.status_code == 201, response.text
    data = response.json()
    return next(p for p in data["profiles"] if p["kind"] == body["kind"] and p["name"] == body["name"])


def _compatible_llm(client, name="Query mini", **extra) -> dict:
    body = {
        "kind": "llm",
        "name": name,
        "provider": "openai_compatible",
        "model": "query-mini",
        "base_url": QUERY_BASE_URL,
        **extra,
    }
    return _create(client, **body)


def _select(client, profile_id, reasoning_effort="none"):
    return client.post(
        "/api/model-profiles/query-llm",
        json={"profile_id": profile_id, "reasoning_effort": reasoning_effort},
    )


def _simulate_restart() -> None:
    for field in config_store.PERSISTED_FIELDS:
        setattr(settings, field, _INITIAL_SETTINGS[field])
    with config_store.SessionLocal() as session:
        config_store.load_overrides(session)


class RecordingLLM(BaseLLMProvider):
    """Ghi kwargs mỗi lần gọi; ``reject_effort`` mô phỏng model trả 400 khi có reasoning_effort."""

    def __init__(self, reply: str = "truy vấn từ LLM", reject_effort: bool = False) -> None:
        super().__init__(model_name="recording-model")
        self.reply = reply
        self.reject_effort = reject_effort
        self.calls: list[dict] = []

    def is_configured(self) -> bool:
        return True

    def generate(self, messages, **kwargs) -> str:
        self.calls.append(kwargs)
        if self.reject_effort and "reasoning_effort" in kwargs:
            error = RuntimeError("Unsupported parameter: 'reasoning_effort'")
            error.status_code = 400
            raise error
        return self.reply

    def generate_stream(self, messages, **kwargs):
        yield self.reply


# ==========================================
# Provider của bước truy vấn
# ==========================================
def test_query_provider_is_chat_provider_without_profile() -> None:
    settings.query_llm_profile_id = None
    assert get_query_llm_provider() is get_llm_provider()


def test_query_provider_built_from_query_fields_leaves_chat_provider(monkeypatch) -> None:
    settings.llm_provider = "openai_compatible"
    settings.openai_compatible_model = "chat-model"
    settings.openai_compatible_base_url = "https://chat.example/v1"
    settings.query_llm_profile_id = "profile-1"
    settings.query_llm_provider = "openai_compatible"
    settings.query_llm_model = "query-mini"
    settings.query_llm_base_url = QUERY_BASE_URL
    settings.query_llm_api_key = TEST_API_KEY

    provider = get_query_llm_provider()

    assert isinstance(provider, OpenAICompatibleProvider)
    assert provider.model_name == "query-mini"
    assert provider.base_url == QUERY_BASE_URL
    assert provider.api_key == TEST_API_KEY
    assert get_query_llm_provider() is provider
    assert get_llm_provider().model_name == "chat-model"

    settings.query_llm_model = "query-mini-2"
    assert get_query_llm_provider().model_name == "query-mini-2"


def test_rewriter_uses_query_provider(monkeypatch) -> None:
    llm = RecordingLLM()
    monkeypatch.setattr("app.generation.query_rewriter.get_query_llm_provider", lambda: llm)
    settings.query_rewrite_use_llm = True

    assert VietnameseQueryRewriter().rewrite("Học phí bao nhiêu?") == "truy vấn từ LLM"
    assert llm.calls and llm.calls[0]["max_tokens"] == 100


# ==========================================
# Mức suy luận
# ==========================================
def test_query_step_sends_reasoning_effort_and_disables_thinking() -> None:
    settings.query_llm_reasoning_effort = "none"
    llm = OpenAICompatibleProvider(base_url=QUERY_BASE_URL, model_name="m")
    captured: list[dict] = []
    llm.generate = lambda messages, **kwargs: captured.append(kwargs) or "ok"  # type: ignore[method-assign]

    assert generation_llm.generate_query_step(llm, [], max_tokens=50) == "ok"
    assert captured[0]["reasoning_effort"] == "none"
    assert captured[0]["extra_body"] == {"chat_template_kwargs": {"enable_thinking": False}}
    assert captured[0]["max_tokens"] == 50


def test_query_step_without_effort_sends_nothing() -> None:
    settings.query_llm_reasoning_effort = None
    llm = RecordingLLM()
    generation_llm.generate_query_step(llm, [], max_tokens=50)
    assert "reasoning_effort" not in llm.calls[0]
    assert "extra_body" not in llm.calls[0]


def test_query_step_low_effort_keeps_thinking_switch_untouched() -> None:
    settings.query_llm_reasoning_effort = "low"
    llm = OpenAICompatibleProvider(base_url=QUERY_BASE_URL, model_name="m")
    captured: list[dict] = []
    llm.generate = lambda messages, **kwargs: captured.append(kwargs) or "ok"  # type: ignore[method-assign]
    generation_llm.generate_query_step(llm, [], max_tokens=50)
    assert captured[0]["reasoning_effort"] == "low"
    assert "extra_body" not in captured[0]


def test_rejected_effort_on_compatible_server_keeps_thinking_switch() -> None:
    settings.query_llm_reasoning_effort = "none"
    llm = OpenAICompatibleProvider(base_url=QUERY_BASE_URL, model_name="m")
    captured: list[dict] = []

    def generate(messages, **kwargs):
        captured.append(kwargs)
        if "reasoning_effort" in kwargs:
            error = RuntimeError("Unsupported parameter: 'reasoning_effort'")
            error.status_code = 400
            raise error
        return "ok"

    llm.generate = generate  # type: ignore[method-assign]
    assert generation_llm.generate_query_step(llm, [], max_tokens=50) == "ok"
    assert "reasoning_effort" not in captured[1]
    assert captured[1]["extra_body"] == {"chat_template_kwargs": {"enable_thinking": False}}

    assert generation_llm.generate_query_step(llm, [], max_tokens=50) == "ok"
    assert len(captured) == 3
    assert captured[2]["extra_body"] == {"chat_template_kwargs": {"enable_thinking": False}}


def test_rejected_effort_retries_without_it_and_is_remembered() -> None:
    settings.query_llm_reasoning_effort = "none"
    llm = RecordingLLM(reject_effort=True)

    assert generation_llm.generate_query_step(llm, [], max_tokens=50) == "truy vấn từ LLM"
    assert [("reasoning_effort" in call) for call in llm.calls] == [True, False]

    assert generation_llm.generate_query_step(llm, [], max_tokens=50) == "truy vấn từ LLM"
    assert [("reasoning_effort" in call) for call in llm.calls] == [True, False, False]


def test_other_errors_are_not_retried() -> None:
    settings.query_llm_reasoning_effort = "none"

    class Failing(RecordingLLM):
        def generate(self, messages, **kwargs) -> str:
            self.calls.append(kwargs)
            error = RuntimeError("rate limited")
            error.status_code = 429
            raise error

    llm = Failing()
    with pytest.raises(RuntimeError):
        generation_llm.generate_query_step(llm, [], max_tokens=50)
    assert len(llm.calls) == 1


@pytest.mark.parametrize(
    ("model", "expected"),
    [
        ("gemini-2.5-flash", {"thinkingBudget": 0}),
        ("gemini-3-flash", {"thinkingLevel": "low"}),
    ],
)
def test_gemini_maps_none_effort(model, expected) -> None:
    assert GeminiProvider(api_key="k", model_name=model)._thinking_config("none", None) == expected


# ==========================================
# API chọn mô hình xử lý truy vấn
# ==========================================
def test_select_query_llm_requires_admin(client) -> None:
    assert _select(client, None).status_code == 401


def test_select_query_llm_applies_now_and_after_restart(admin_client, config_store_db, encryption_key) -> None:
    chat_model = settings.openai_compatible_model
    profile = _compatible_llm(admin_client, api_key=TEST_API_KEY)

    response = _select(admin_client, profile["id"], "low")
    assert response.status_code == 200, response.text
    assert response.json()["query_llm"] == {"profile_id": profile["id"], "reasoning_effort": "low"}
    assert response.json()["active"]["llm"] is None
    assert settings.query_llm_provider == "openai_compatible"
    assert settings.query_llm_model == "query-mini"
    assert settings.query_llm_base_url == QUERY_BASE_URL
    assert settings.query_llm_api_key == TEST_API_KEY
    assert settings.openai_compatible_model == chat_model

    with config_store_db() as session:
        overrides = {row.key: row for row in session.query(AppConfigOverride)}
    assert overrides["query_llm_profile_id"].value == profile["id"]
    assert overrides["query_llm_reasoning_effort"].value == "low"
    assert overrides["query_llm_api_key"].value is None
    assert TEST_API_KEY not in (overrides["query_llm_api_key"].encrypted_value or "")

    _simulate_restart()
    assert settings.query_llm_profile_id == profile["id"]
    assert settings.query_llm_model == "query-mini"
    assert settings.query_llm_api_key == TEST_API_KEY
    assert settings.query_llm_reasoning_effort == "low"


def test_select_null_restores_chat_model_and_effort_can_be_unset(admin_client, config_store_db) -> None:
    profile = _compatible_llm(admin_client)
    assert _select(admin_client, profile["id"]).status_code == 200

    response = _select(admin_client, None, None)
    assert response.status_code == 200, response.text
    assert response.json()["query_llm"] == {"profile_id": None, "reasoning_effort": None}
    assert settings.query_llm_profile_id is None
    assert settings.query_llm_model is None
    assert settings.query_llm_reasoning_effort is None
    assert get_query_llm_provider() is get_llm_provider()


def test_compatible_query_profile_without_key_does_not_reuse_env_key(
    admin_client, config_store_db, monkeypatch
) -> None:
    monkeypatch.setitem(_INITIAL_SETTINGS, "openai_compatible_api_key", "sk-env-compatible")
    profile = _compatible_llm(admin_client)
    assert _select(admin_client, profile["id"]).status_code == 200
    assert settings.query_llm_api_key is None


def test_openai_query_profile_without_key_uses_env_key(admin_client, config_store_db, monkeypatch) -> None:
    monkeypatch.setitem(_INITIAL_SETTINGS, "openai_api_key", "sk-from-env-file")
    profile = _create(admin_client, kind="llm", name="GPT", provider="openai", model="gpt-unit-test-mini")
    assert _select(admin_client, profile["id"]).status_code == 200
    assert settings.query_llm_api_key == "sk-from-env-file"


@pytest.mark.parametrize(
    ("body", "status"),
    [
        ({"profile_id": "missing", "reasoning_effort": "none"}, 404),
        ({"profile_id": None, "reasoning_effort": "extreme"}, 422),
        ({"profile_id": None}, 422),
    ],
)
def test_select_query_llm_rejects_invalid_request(admin_client, config_store_db, body, status) -> None:
    response = admin_client.post("/api/model-profiles/query-llm", json=body)
    assert response.status_code == status
    assert settings.query_llm_profile_id is None


def test_select_profile_of_other_kind_is_rejected(admin_client, config_store_db) -> None:
    profile = _create(admin_client, kind="reranker", name="CE", provider="cross-encoder", model="ce")
    assert _select(admin_client, profile["id"]).status_code == 422
    assert settings.query_llm_profile_id is None


def test_select_rechecks_allowlist(admin_client, config_store_db, monkeypatch) -> None:
    monkeypatch.setattr(settings, "llm_base_url_allowlist", "https://api.openai.com,https://query.example")
    profile = _compatible_llm(admin_client, base_url="https://query.example/v1")
    settings.llm_base_url_allowlist = "https://api.openai.com"
    assert _select(admin_client, profile["id"]).status_code == 422
    assert settings.query_llm_profile_id is None


def test_update_reapplies_and_delete_requires_switch(admin_client, config_store_db) -> None:
    profile = _compatible_llm(admin_client)
    assert _select(admin_client, profile["id"]).status_code == 200

    response = admin_client.put(
        f"/api/model-profiles/{profile['id']}",
        json={"name": "Query mini", "provider": "openai_compatible", "model": "query-mini-2", "base_url": QUERY_BASE_URL},
    )
    assert response.status_code == 200, response.text
    assert settings.query_llm_model == "query-mini-2"

    assert admin_client.delete(f"/api/model-profiles/{profile['id']}").status_code == 409
    assert _select(admin_client, None).status_code == 200
    assert admin_client.delete(f"/api/model-profiles/{profile['id']}").status_code == 200


def test_profile_used_for_chat_and_query_updates_both(admin_client, config_store_db) -> None:
    profile = _compatible_llm(admin_client)
    assert admin_client.post(
        "/api/model-profiles/activate", json={"kind": "llm", "profile_id": profile["id"]}
    ).status_code == 200
    assert _select(admin_client, profile["id"]).status_code == 200

    response = admin_client.put(
        f"/api/model-profiles/{profile['id']}",
        json={"name": "Query mini", "provider": "openai_compatible", "model": "both-2", "base_url": QUERY_BASE_URL},
    )
    assert response.status_code == 200, response.text
    assert settings.openai_compatible_model == "both-2"
    assert settings.query_llm_model == "both-2"


def test_reset_config_clears_query_selection(admin_client, config_store_db) -> None:
    profile = _compatible_llm(admin_client)
    assert _select(admin_client, profile["id"], "high").status_code == 200
    assert admin_client.post("/api/config/reset").status_code == 200
    data = admin_client.get("/api/model-profiles").json()
    assert data["query_llm"] == {"profile_id": None, "reasoning_effort": _INITIAL_SETTINGS["query_llm_reasoning_effort"]}
    assert settings.query_llm_model is None
