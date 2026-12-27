"""Cấu hình admin đổi trên UI được lưu vào DB và còn sau khi restart (persist-runtime-config).

- PUT /config ghi phần khác `.env` vào bảng app_config_overrides; về đúng `.env` thì xoá dòng.
- API key chỉ lưu dạng bản mã Fernet; thiếu CONFIG_ENCRYPTION_KEY thì từ chối, không ghi bản rõ.
- Lỗi lưu (thiếu khoá, DB lỗi) để settings đang chạy y như trước request.
- Khởi động (lifespan) áp lại override; dòng không dùng được bị bỏ qua, không làm sập app.

Bảng cấu hình chạy trên SQLite tạm (fixture ``config_store_db`` trong conftest).
"""

from __future__ import annotations

import re

import pytest
from cryptography.fernet import Fernet
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.exc import OperationalError

from app.core import config_store
from app.core.config import _INITIAL_SETTINGS, Settings, settings
from app.core.config_crypto import encrypt_secret
from app.db.models import AppConfigOverride
from app.main import app

TEST_API_KEY = "sk-unit-test-plaintext-key-0123456789"


@pytest.fixture(autouse=True)
def _no_related_questions():
    """Ghi đè fixture cùng tên trong conftest: related_questions_count giờ được lưu vào DB,
    đặt về 0 sẽ thành một dòng override lạ trong mọi test ở đây."""


@pytest.fixture(autouse=True)
def _restore_settings():
    """PUT /config đổi settings toàn cục: trả lại nguyên trạng sau mỗi test."""
    snapshot = settings.model_dump()
    yield
    for field, value in snapshot.items():
        setattr(settings, field, value)


@pytest.fixture
def encryption_key(monkeypatch) -> str:
    key = Fernet.generate_key().decode()
    monkeypatch.setattr(settings, "config_encryption_key", key)
    return key


@pytest.fixture
def no_encryption_key(monkeypatch) -> None:
    monkeypatch.setattr(settings, "config_encryption_key", None)


def _rows(session_factory) -> dict[str, AppConfigOverride]:
    """Các dòng override cấu hình; bỏ dòng metadata thời điểm lưu."""
    with session_factory() as session:
        return {
            row.key: row
            for row in session.scalars(select(AppConfigOverride))
            if row.key != config_store.SAVED_AT_KEY
        }


def _saved_at(session_factory) -> str | None:
    with session_factory() as session:
        row = session.get(AppConfigOverride, config_store.SAVED_AT_KEY)
        return row.value if row is not None else None


def _different(field: str, *candidates):
    """Giá trị khác `.env` hiện tại, để test không phụ thuộc .env máy chạy."""
    return next(value for value in candidates if value != _INITIAL_SETTINGS[field])


def _simulate_restart() -> list[str]:
    """Đưa settings về `.env` rồi chạy bước nạp lúc khởi động."""
    for field in config_store.PERSISTED_FIELDS:
        setattr(settings, field, _INITIAL_SETTINGS[field])
    with config_store.SessionLocal() as session:
        return config_store.load_overrides(session)


# ==========================================
# Lưu trường thường
# ==========================================
def test_put_config_persists_changes_and_survives_restart(admin_client, config_store_db, no_encryption_key) -> None:
    top_k = _different("retrieval_default_top_k", 7, 8)
    temperature = _different("llm_temperature", 1.25, 1.5)

    response = admin_client.put(
        "/api/config",
        json={"retrieval": {"top_k": top_k}, "llm": {"temperature": temperature}},
    )
    assert response.status_code == 200, response.text

    rows = _rows(config_store_db)
    assert rows["retrieval_default_top_k"].value == top_k
    assert rows["llm_temperature"].value == temperature
    assert rows["llm_temperature"].encrypted_value is None
    # Chỉ trường đã đổi so với .env được ghi.
    assert set(rows) == {"retrieval_default_top_k", "llm_temperature"}

    applied = _simulate_restart()
    assert set(applied) == {"retrieval_default_top_k", "llm_temperature"}
    assert settings.retrieval_default_top_k == top_k
    assert settings.llm_temperature == temperature


def test_value_back_to_env_removes_row(admin_client, config_store_db) -> None:
    top_k = _different("retrieval_default_top_k", 7, 8)
    admin_client.put("/api/config", json={"retrieval": {"top_k": top_k}})
    assert "retrieval_default_top_k" in _rows(config_store_db)

    response = admin_client.put(
        "/api/config", json={"retrieval": {"top_k": _INITIAL_SETTINGS["retrieval_default_top_k"]}}
    )
    assert response.status_code == 200
    assert "retrieval_default_top_k" not in _rows(config_store_db)


def test_query_correction_flag_persists_and_survives_restart(admin_client, config_store_db) -> None:
    enabled = not _INITIAL_SETTINGS["query_correction_enabled"]

    response = admin_client.put("/api/config", json={"retrieval": {"query_correction_enabled": enabled}})
    assert response.status_code == 200, response.text
    assert _rows(config_store_db)["query_correction_enabled"].value is enabled

    assert _simulate_restart() == ["query_correction_enabled"]
    assert settings.query_correction_enabled is enabled
    assert admin_client.get("/api/config").json()["retrieval"]["query_correction_enabled"] is enabled


def test_audience_priority_flag_persists_and_survives_restart(admin_client, config_store_db) -> None:
    enabled = not _INITIAL_SETTINGS["audience_priority_enabled"]

    response = admin_client.put("/api/config", json={"experiment": {"audience_priority_enabled": enabled}})
    assert response.status_code == 200, response.text
    assert _rows(config_store_db)["audience_priority_enabled"].value is enabled
    assert settings.audience_priority_enabled is enabled

    assert _simulate_restart() == ["audience_priority_enabled"]
    assert admin_client.get("/api/config").json()["experiment"]["audience_priority_enabled"] is enabled


def test_group_selection_threshold_persists_and_survives_restart(admin_client, config_store_db) -> None:
    """QT2: ngưỡng chọn nhóm đặt được qua PUT /config và còn sau khi khởi động lại."""
    value = _different("retrieval_min_group_vector_score", 0.33, 0.44)

    response = admin_client.put("/api/config", json={"guardrails": {"min_group_vector_score": value}})
    assert response.status_code == 200, response.text
    assert _rows(config_store_db)["retrieval_min_group_vector_score"].value == value
    assert settings.retrieval_min_group_vector_score == value

    assert _simulate_restart() == ["retrieval_min_group_vector_score"]
    assert admin_client.get("/api/config").json()["guardrails"]["min_group_vector_score"] == value


def test_query_decomposition_flags_persist_and_survive_restart(admin_client, config_store_db) -> None:
    enabled = not _INITIAL_SETTINGS["query_decomposition_enabled"]
    max_queries = _different("query_decomposition_max_queries", 2, 5)

    response = admin_client.put(
        "/api/config",
        json={"experiment": {"query_decomposition_enabled": enabled},
              "retrieval": {"query_decomposition_max_queries": max_queries}},
    )
    assert response.status_code == 200, response.text

    rows = _rows(config_store_db)
    assert rows["query_decomposition_enabled"].value is enabled
    assert rows["query_decomposition_max_queries"].value == max_queries

    applied = _simulate_restart()
    assert set(applied) == {"query_decomposition_enabled", "query_decomposition_max_queries"}
    assert settings.query_decomposition_enabled is enabled
    assert settings.query_decomposition_max_queries == max_queries


def test_reset_restores_query_decomposition_defaults(admin_client, config_store_db) -> None:
    admin_client.put(
        "/api/config",
        json={"experiment": {"query_decomposition_enabled": not _INITIAL_SETTINGS["query_decomposition_enabled"]}},
    )
    assert "query_decomposition_enabled" in _rows(config_store_db)

    response = admin_client.post("/api/config/reset")
    assert response.status_code == 200
    data = response.json()
    assert data["experiment"]["query_decomposition_enabled"] is _INITIAL_SETTINGS["query_decomposition_enabled"]
    assert data["retrieval"]["query_decomposition_max_queries"] == _INITIAL_SETTINGS["query_decomposition_max_queries"]
    assert "query_decomposition_enabled" not in _rows(config_store_db)


def test_reset_clears_saved_config(admin_client, config_store_db) -> None:
    admin_client.put("/api/config", json={"retrieval": {"top_k": _different("retrieval_default_top_k", 7, 8)}})
    assert _rows(config_store_db)

    response = admin_client.post("/api/config/reset")
    assert response.status_code == 200
    assert _rows(config_store_db) == {}
    assert _simulate_restart() == []


# ==========================================
# Lần lưu gần nhất trên UI (D-08)
# ==========================================
def test_updated_at_survives_restart_and_is_not_an_override(
    admin_client, config_store_db, monkeypatch
) -> None:
    monkeypatch.setitem(_INITIAL_SETTINGS, "retrieval_default_top_k", 4)
    monkeypatch.setattr(settings, "retrieval_default_top_k", 4)
    monkeypatch.setattr(config_store, "_now_iso", lambda: "2026-11-17T03:00:00+00:00")

    admin_client.put("/api/config", json={"retrieval": {"top_k": 7}})
    assert _saved_at(config_store_db) == "2026-11-17T03:00:00+00:00"

    applied = _simulate_restart()

    assert applied == ["retrieval_default_top_k"]
    updated_at = admin_client.get("/api/config").json()["updated_at"]
    assert updated_at.startswith("2026-11-17T03:00:00")


def test_save_that_only_removes_an_override_still_updates_timestamp(
    admin_client, config_store_db, monkeypatch
) -> None:
    monkeypatch.setitem(_INITIAL_SETTINGS, "retrieval_default_top_k", 4)
    monkeypatch.setattr(settings, "retrieval_default_top_k", 4)
    stamps = iter(["2026-11-17T04:00:00+00:00", "2026-11-17T04:05:00+00:00"])
    monkeypatch.setattr(config_store, "_now_iso", lambda: next(stamps))

    admin_client.put("/api/config", json={"retrieval": {"top_k": 7}})
    assert "retrieval_default_top_k" in _rows(config_store_db)

    response = admin_client.put("/api/config", json={"retrieval": {"top_k": 4}})

    assert response.status_code == 200
    # Trường về đúng giá trị `.env`: dòng bị xoá, nhưng lần lưu vẫn có dấu thời gian.
    assert "retrieval_default_top_k" not in _rows(config_store_db)
    assert _saved_at(config_store_db) == "2026-11-17T04:05:00+00:00"


# ==========================================
# Secret: luôn mã hoá
# ==========================================
def test_api_key_is_stored_encrypted_only(admin_client, config_store_db, encryption_key) -> None:
    response = admin_client.put("/api/config", json={"llm": {"openai_api_key": TEST_API_KEY}})
    assert response.status_code == 200, response.text
    # Response không bao giờ trả key.
    assert TEST_API_KEY not in response.text

    row = _rows(config_store_db)["openai_api_key"]
    assert row.value is None
    assert row.encrypted_value
    assert TEST_API_KEY not in row.encrypted_value
    # Bản rõ không xuất hiện ở bất kỳ đâu trong file DB.
    with config_store_db() as session:
        db_path = session.get_bind().url.database
    with open(db_path, "rb") as db_file:
        assert TEST_API_KEY.encode() not in db_file.read()

    settings.openai_api_key = _INITIAL_SETTINGS["openai_api_key"]
    assert "openai_api_key" in _simulate_restart()
    assert settings.openai_api_key == TEST_API_KEY


def test_generic_api_key_field_is_encrypted_for_active_provider(admin_client, config_store_db, encryption_key) -> None:
    response = admin_client.put(
        "/api/config", json={"llm": {"provider": "gemini", "api_key": TEST_API_KEY}}
    )
    assert response.status_code == 200, response.text
    row = _rows(config_store_db)["gemini_api_key"]
    assert row.value is None
    assert TEST_API_KEY not in row.encrypted_value


def test_api_key_without_encryption_key_is_rejected_and_nothing_changes(
    admin_client, config_store_db, no_encryption_key
) -> None:
    before = settings.model_dump()
    response = admin_client.put(
        "/api/config",
        json={"llm": {"openai_api_key": TEST_API_KEY, "temperature": _different("llm_temperature", 1.25, 1.5)}},
    )

    assert response.status_code == 422
    assert "CONFIG_ENCRYPTION_KEY" in response.json()["detail"]
    assert settings.model_dump() == before
    assert _rows(config_store_db) == {}


def test_invalid_encryption_key_is_rejected(admin_client, config_store_db, monkeypatch) -> None:
    monkeypatch.setattr(settings, "config_encryption_key", "khong-phai-khoa-fernet")
    response = admin_client.put("/api/config", json={"llm": {"openai_api_key": TEST_API_KEY}})
    assert response.status_code == 422
    assert "không hợp lệ" in response.json()["detail"]
    # Không lộ giá trị khoá trong thông báo lỗi.
    assert "khong-phai-khoa-fernet" not in response.text
    assert _rows(config_store_db) == {}


def test_non_secret_changes_save_without_encryption_key(admin_client, config_store_db, no_encryption_key) -> None:
    response = admin_client.put("/api/config", json={"reranker": {"enabled": not _INITIAL_SETTINGS["reranker_enabled"]}})
    assert response.status_code == 200
    assert "reranker_enabled" in _rows(config_store_db)


def test_get_config_reports_encryption_status(admin_client, monkeypatch) -> None:
    monkeypatch.setattr(settings, "config_encryption_key", None)
    assert admin_client.get("/api/config").json()["persistence"] == {"secret_encryption_enabled": False}

    monkeypatch.setattr(settings, "config_encryption_key", Fernet.generate_key().decode())
    assert admin_client.get("/api/config").json()["persistence"] == {"secret_encryption_enabled": True}


def test_key_rotation_decrypts_old_and_reencrypts_with_new(admin_client, config_store_db, monkeypatch) -> None:
    old_key = Fernet.generate_key().decode()
    new_key = Fernet.generate_key().decode()
    monkeypatch.setattr(settings, "config_encryption_key", old_key)
    admin_client.put("/api/config", json={"llm": {"openai_api_key": TEST_API_KEY}})

    monkeypatch.setattr(settings, "config_encryption_key", f"{new_key},{old_key}")
    assert "openai_api_key" in _simulate_restart()
    assert settings.openai_api_key == TEST_API_KEY

    # Lần lưu kế tiếp mã hoá lại bằng khoá mới; bỏ khoá cũ vẫn đọc được.
    admin_client.put("/api/config", json={"retrieval": {"top_k": _different("retrieval_default_top_k", 7, 8)}})
    monkeypatch.setattr(settings, "config_encryption_key", new_key)
    assert "openai_api_key" in _simulate_restart()
    assert settings.openai_api_key == TEST_API_KEY


# ==========================================
# Lỗi DB: không "lưu nửa vời"
# ==========================================
def test_db_failure_returns_503_and_keeps_running_config(admin_client, config_store_db, monkeypatch) -> None:
    def broken_save(session):
        raise OperationalError("UPDATE app_config_overrides", {}, Exception("db down"))

    monkeypatch.setattr(config_store, "save_overrides", broken_save)
    before = settings.model_dump()

    response = admin_client.put(
        "/api/config", json={"retrieval": {"top_k": _different("retrieval_default_top_k", 7, 8)}}
    )
    assert response.status_code == 503
    assert settings.model_dump() == before


# ==========================================
# Nạp lúc khởi động
# ==========================================
def test_load_skips_unusable_rows_and_applies_the_rest(config_store_db, monkeypatch) -> None:
    monkeypatch.setattr(settings, "config_encryption_key", Fernet.generate_key().decode())
    undecryptable = encrypt_secret(TEST_API_KEY)
    monkeypatch.setattr(settings, "config_encryption_key", Fernet.generate_key().decode())
    monkeypatch.setattr(settings, "llm_base_url_allowlist", "https://api.openai.com")
    top_k = _different("retrieval_default_top_k", 7, 8)

    with config_store_db() as session:
        session.add_all(
            [
                AppConfigOverride(key="openai_api_key", encrypted_value=undecryptable),
                AppConfigOverride(key="openai_base_url", value="https://evil.example.com/v1"),
                AppConfigOverride(key="admin_password", value="mat-khau-tu-db"),
                AppConfigOverride(key="retrieval_default_top_k", value=top_k),
            ]
        )
        session.commit()

    applied = _simulate_restart()

    assert applied == ["retrieval_default_top_k"]
    assert settings.retrieval_default_top_k == top_k
    assert settings.openai_api_key == _INITIAL_SETTINGS["openai_api_key"]
    assert settings.openai_base_url == _INITIAL_SETTINGS["openai_base_url"]
    assert settings.admin_password != "mat-khau-tu-db"


def test_lifespan_applies_saved_config(config_store_db) -> None:
    top_k = _different("retrieval_default_top_k", 7, 8)
    with config_store_db() as session:
        session.add(AppConfigOverride(key="retrieval_default_top_k", value=top_k))
        session.commit()

    with TestClient(app):
        assert settings.retrieval_default_top_k == top_k


def test_startup_survives_unavailable_db(monkeypatch) -> None:
    def broken_factory():
        raise OperationalError("SELECT", {}, Exception("db down"))

    monkeypatch.setattr(config_store, "SessionLocal", broken_factory)
    before = settings.model_dump()
    config_store.load_persisted_config()
    assert settings.model_dump() == before


# ==========================================
# Whitelist
# ==========================================
def test_secret_looking_fields_are_always_encrypted() -> None:
    secret_like = {f for f in config_store.PERSISTED_FIELDS if re.search(r"key|secret|password|token", f)}
    assert secret_like <= config_store.SECRET_FIELDS


def test_security_settings_are_never_persisted() -> None:
    forbidden = {
        "admin_password",
        "admin_session_secret",
        "user_session_secret",
        "config_encryption_key",
        "llm_base_url_allowlist",
        "trusted_proxy_ips",
        "database_url",
        "cookie_secure",
    }
    assert not (forbidden & config_store.PERSISTED_FIELDS)
    assert config_store.PERSISTED_FIELDS <= set(Settings.model_fields)


def test_gate_thresholds_persist_without_freezing_echoed_vector_value(
    admin_client, config_store_db, monkeypatch
) -> None:
    # `.env` của test: vector theo bảng hiệu chỉnh (không đặt), bm25_norm mặc định.
    monkeypatch.setitem(_INITIAL_SETTINGS, "retrieval_min_vector_score", None)
    monkeypatch.setattr(settings, "retrieval_min_vector_score", None)
    monkeypatch.setattr(settings, "embedding_model", "text-embedding-3-small")
    norm = _different("retrieval_min_bm25_norm_score", 0.4, 0.45)
    shown = admin_client.get("/api/config").json()["guardrails"]

    response = admin_client.put(
        "/api/config",
        json={"guardrails": {"min_vector_score": shown["min_vector_score"], "min_bm25_norm_score": norm}},
    )
    assert response.status_code == 200, response.text

    rows = _rows(config_store_db)
    assert rows["retrieval_min_bm25_norm_score"].value == norm
    assert "retrieval_min_vector_score" not in rows

    _simulate_restart()
    assert settings.retrieval_min_bm25_norm_score == norm


def test_folded_bm25_threshold_persists(admin_client, config_store_db) -> None:
    folded = _different("retrieval_min_bm25_folded_norm_score", 0.45, 0.5)

    response = admin_client.put("/api/config", json={"guardrails": {"min_bm25_folded_norm_score": folded}})
    assert response.status_code == 200, response.text

    assert _rows(config_store_db)["retrieval_min_bm25_folded_norm_score"].value == folded
    _simulate_restart()
    assert settings.retrieval_min_bm25_folded_norm_score == folded

    # null lưu giá trị None (tắt tín hiệu bỏ dấu, D-05); còn sau restart.
    response = admin_client.put("/api/config", json={"guardrails": {"min_bm25_folded_norm_score": None}})
    assert response.status_code == 200, response.text
    if _INITIAL_SETTINGS["retrieval_min_bm25_folded_norm_score"] is None:
        assert "retrieval_min_bm25_folded_norm_score" not in _rows(config_store_db)
    else:
        assert _rows(config_store_db)["retrieval_min_bm25_folded_norm_score"].value is None
    _simulate_restart()
    assert settings.retrieval_min_bm25_folded_norm_score is None


def test_null_threshold_removes_override_row_and_survives_restart(
    admin_client, config_store_db, monkeypatch
) -> None:
    monkeypatch.setitem(_INITIAL_SETTINGS, "retrieval_min_vector_score", None)
    monkeypatch.setitem(_INITIAL_SETTINGS, "retrieval_min_rerank_score", None)
    monkeypatch.setattr(settings, "retrieval_min_vector_score", None)
    monkeypatch.setattr(settings, "retrieval_min_rerank_score", None)
    monkeypatch.setattr(settings, "embedding_model", "text-embedding-3-small")
    response = admin_client.put(
        "/api/config", json={"guardrails": {"min_vector_score": 0.55, "min_rerank_score": -0.5}}
    )
    assert response.status_code == 200, response.text
    rows = _rows(config_store_db)
    assert rows["retrieval_min_vector_score"].value == 0.55
    assert rows["retrieval_min_rerank_score"].value == -0.5

    response = admin_client.put(
        "/api/config", json={"guardrails": {"min_vector_score": None, "min_rerank_score": None}}
    )
    assert response.status_code == 200, response.text
    assert response.json()["guardrails"]["vector_threshold_source"] == "calibrated"
    rows = _rows(config_store_db)
    assert "retrieval_min_vector_score" not in rows
    assert "retrieval_min_rerank_score" not in rows

    _simulate_restart()
    assert settings.retrieval_min_vector_score is None
    assert settings.retrieval_min_rerank_score is None


def test_omitted_threshold_keeps_saved_override(admin_client, config_store_db, monkeypatch) -> None:
    monkeypatch.setitem(_INITIAL_SETTINGS, "retrieval_min_vector_score", None)
    monkeypatch.setattr(settings, "retrieval_min_vector_score", None)
    monkeypatch.setattr(settings, "embedding_model", "text-embedding-3-small")
    admin_client.put("/api/config", json={"guardrails": {"min_vector_score": 0.55}})
    norm = _different("retrieval_min_bm25_norm_score", 0.4, 0.45)

    response = admin_client.put("/api/config", json={"guardrails": {"min_bm25_norm_score": norm}})
    assert response.status_code == 200, response.text

    rows = _rows(config_store_db)
    assert rows["retrieval_min_vector_score"].value == 0.55
    _simulate_restart()
    assert settings.retrieval_min_vector_score == 0.55


# ==========================================
# Tab Tham số: trường mới lưu bền
# ==========================================
def test_tuning_fields_persist_and_survive_restart(admin_client, config_store_db) -> None:
    expected = {
        "hybrid_candidate_multiplier": _different("hybrid_candidate_multiplier", 6, 7),
        "hybrid_rrf_k": _different("hybrid_rrf_k", 30, 40),
        "reranker_lexical_weight": _different("reranker_lexical_weight", 0.25, 0.3),
        "conversation_memory_enabled": not _INITIAL_SETTINGS["conversation_memory_enabled"],
        "conversation_memory_max_chars": _different("conversation_memory_max_chars", 9000, 9500),
        "llm_turn_deadline_seconds": _different("llm_turn_deadline_seconds", 120.0, 150.0),
        "llm_reasoning_stream_enabled": not _INITIAL_SETTINGS["llm_reasoning_stream_enabled"],
        "related_questions_count": _different("related_questions_count", 1, 2),
        "cache_ttl_days": _different("cache_ttl_days", 30, 31),
    }
    response = admin_client.put(
        "/api/config",
        json={
            "retrieval": {
                "hybrid_candidate_multiplier": expected["hybrid_candidate_multiplier"],
                "hybrid_rrf_k": expected["hybrid_rrf_k"],
            },
            "reranker": {"lexical_weight": expected["reranker_lexical_weight"]},
            "conversation": {
                "memory_enabled": expected["conversation_memory_enabled"],
                "max_chars": expected["conversation_memory_max_chars"],
            },
            "answer": {
                "turn_deadline_seconds": expected["llm_turn_deadline_seconds"],
                "reasoning_stream_enabled": expected["llm_reasoning_stream_enabled"],
                "related_questions_count": expected["related_questions_count"],
                "cache_ttl_days": expected["cache_ttl_days"],
            },
        },
    )
    assert response.status_code == 200, response.text

    rows = _rows(config_store_db)
    assert set(rows) == set(expected)
    assert {field: rows[field].value for field in expected} == expected

    applied = _simulate_restart()
    assert set(applied) == set(expected)
    assert {field: getattr(settings, field) for field in expected} == expected


def test_none_folded_vector_weight_persists(admin_client, config_store_db, monkeypatch) -> None:
    monkeypatch.setitem(_INITIAL_SETTINGS, "hybrid_folded_vector_weight", 0.3)
    monkeypatch.setattr(settings, "hybrid_folded_vector_weight", 0.3)

    response = admin_client.put("/api/config", json={"retrieval": {"hybrid_folded_vector_weight": None}})
    assert response.status_code == 200, response.text

    row = _rows(config_store_db)["hybrid_folded_vector_weight"]
    assert row.value is None
    assert row.encrypted_value is None
    applied = _simulate_restart()
    assert "hybrid_folded_vector_weight" in applied
    assert settings.hybrid_folded_vector_weight is None

    # Về đúng giá trị khởi động thì dòng bị xoá.
    response = admin_client.put("/api/config", json={"retrieval": {"hybrid_folded_vector_weight": 0.3}})
    assert response.status_code == 200, response.text
    assert "hybrid_folded_vector_weight" not in _rows(config_store_db)


def test_rejected_tuning_update_writes_nothing(admin_client, config_store_db) -> None:
    response = admin_client.put(
        "/api/config",
        json={"answer": {"cache_ttl_days": 500}, "retrieval": {"top_k": _different("retrieval_default_top_k", 7, 8)}},
    )

    assert response.status_code == 422
    assert _rows(config_store_db) == {}


def test_reset_clears_tuning_overrides(admin_client, config_store_db) -> None:
    deadline = _different("llm_turn_deadline_seconds", 120.0, 150.0)
    admin_client.put("/api/config", json={"answer": {"turn_deadline_seconds": deadline}})
    assert "llm_turn_deadline_seconds" in _rows(config_store_db)

    response = admin_client.post("/api/config/reset")

    assert response.status_code == 200
    assert _rows(config_store_db) == {}
    assert settings.llm_turn_deadline_seconds == Settings().llm_turn_deadline_seconds


# ==========================================
# A1: cờ cải tiến lõi RAG (tab Tham số)
# ==========================================
def test_a1_flags_persist_and_survive_restart(admin_client, config_store_db) -> None:
    expected = {
        "bm25_segmentation_enabled": not _INITIAL_SETTINGS["bm25_segmentation_enabled"],
        "official_priority_enabled": not _INITIAL_SETTINGS["official_priority_enabled"],
        "advisory_enabled": not _INITIAL_SETTINGS["advisory_enabled"],
    }
    response = admin_client.put(
        "/api/config",
        json={
            "retrieval": {
                "bm25_segmentation_enabled": expected["bm25_segmentation_enabled"],
                "official_priority_enabled": expected["official_priority_enabled"],
            },
            "answer": {"advisory_enabled": expected["advisory_enabled"]},
        },
    )
    assert response.status_code == 200, response.text

    rows = _rows(config_store_db)
    assert {field: rows[field].value for field in expected} == expected

    applied = _simulate_restart()
    assert set(applied) == set(expected)
    assert {field: getattr(settings, field) for field in expected} == expected
    assert response.json()["retrieval"]["bm25_segmentation_enabled"] is expected["bm25_segmentation_enabled"]
    assert response.json()["answer"]["advisory_enabled"] is expected["advisory_enabled"]


def test_a1_flags_reset_to_defaults(admin_client, config_store_db) -> None:
    admin_client.put(
        "/api/config",
        json={"retrieval": {"bm25_segmentation_enabled": not _INITIAL_SETTINGS["bm25_segmentation_enabled"]}},
    )
    assert "bm25_segmentation_enabled" in _rows(config_store_db)

    response = admin_client.post("/api/config/reset")

    assert response.status_code == 200
    assert _rows(config_store_db) == {}
    assert settings.bm25_segmentation_enabled is _INITIAL_SETTINGS["bm25_segmentation_enabled"]


# ==========================================
# Bộ đoạn chia cố định (FIXED_CHUNKS_ENABLED, ADR 0002)
# ==========================================
def test_fixed_strategy_is_rejected_while_fixed_chunks_disabled(admin_client, config_store_db, monkeypatch) -> None:
    monkeypatch.setattr(settings, "fixed_chunks_enabled", False)
    monkeypatch.setattr(settings, "chunk_strategy", "legal")

    for payload in ({"chunking": {"chunk_strategy": "fixed"}}, {"experiment": {"chunk_strategy": "fixed"}}):
        response = admin_client.put("/api/config", json=payload)

        assert response.status_code == 422
        assert "FIXED_CHUNKS_ENABLED" in response.json()["detail"]
        assert settings.chunk_strategy == "legal"
        assert "chunk_strategy" not in _rows(config_store_db)


def test_enabling_fixed_chunks_with_fixed_strategy_in_one_save_persists(admin_client, config_store_db, monkeypatch) -> None:
    monkeypatch.setattr(settings, "fixed_chunks_enabled", False)
    monkeypatch.setattr(settings, "chunk_strategy", "legal")

    response = admin_client.put(
        "/api/config", json={"chunking": {"fixed_chunks_enabled": True, "chunk_strategy": "fixed"}}
    )

    assert response.status_code == 200, response.text
    assert response.json()["chunking"]["fixed_chunks_enabled"] is True
    assert response.json()["chunking"]["chunk_strategy"] == "fixed"
    assert admin_client.get("/api/config").json()["chunking"]["fixed_chunks_enabled"] is True
    assert "fixed_chunks_enabled" in config_store.PERSISTED_FIELDS


def test_disabling_fixed_chunks_moves_strategy_back_to_legal(admin_client, config_store_db, monkeypatch) -> None:
    from app.retrieval import bm25 as bm25_module

    monkeypatch.setattr(settings, "fixed_chunks_enabled", True)
    monkeypatch.setattr(settings, "chunk_strategy", "fixed")
    before = bm25_module._cache_generation

    response = admin_client.put("/api/config", json={"chunking": {"fixed_chunks_enabled": False}})

    assert response.status_code == 200, response.text
    assert response.json()["chunking"]["chunk_strategy"] == "legal"
    assert settings.chunk_strategy == "legal"
    assert bm25_module._cache_generation > before


def test_startup_falls_back_to_legal_when_saved_fixed_strategy_has_flag_off(config_store_db, caplog) -> None:
    with config_store_db() as session:
        session.add(AppConfigOverride(key="chunk_strategy", value="fixed"))
        session.add(AppConfigOverride(key="fixed_chunks_enabled", value=False))
        session.commit()

    with caplog.at_level("WARNING", logger="app.core.config_store"):
        config_store.load_persisted_config()

    assert settings.fixed_chunks_enabled is False
    assert settings.chunk_strategy == "legal"
    assert "FIXED_CHUNKS_ENABLED" in caplog.text
