"""scripts.materialize_env_overrides: chuyển `.env` vào DB và chỉ ra dòng `.env` xoá được an toàn.

Bảng cấu hình chạy trên SQLite tạm (fixture ``config_store_db`` trong conftest).
"""

from __future__ import annotations

import uuid

import pytest
from cryptography.fernet import Fernet
from sqlalchemy import select

from app.core.config import Settings, code_default, settings
from app.core.config_crypto import decrypt_secret
from app.db.models import AppConfigOverride, ModelProfile
from scripts import materialize_env_overrides as materialize
from scripts.materialize_env_overrides import (
    DEFAULT,
    IN_DB,
    LEGACY,
    SECRET_SKIPPED,
    WRITE,
)

TEST_KEY = "sk-materialize-test-0123456789"


@pytest.fixture(autouse=True)
def encryption_key(monkeypatch) -> str:
    key = Fernet.generate_key().decode()
    monkeypatch.setattr(settings, "config_encryption_key", key)
    return key


def _env(**overrides) -> tuple[dict, set[str]]:
    """Giá trị hiệu lực như `.env` chỉ đặt ``overrides`` (tên trường Settings)."""
    values = {name: code_default(name) for name in Settings.model_fields}
    # Mặc định embedding là openai: dùng provider không dự phòng OPENAI_API_KEY trừ khi test cần.
    values["embedding_provider"] = "sentence-transformers"
    values.update(overrides)
    return values, set(overrides)


def _profile(kind: str, provider: str, name: str, *, params: dict | None = None, key: str | None = None) -> ModelProfile:
    return ModelProfile(
        id=str(uuid.uuid4()),
        kind=kind,
        name=name,
        provider=provider,
        model="m",
        params=params or {},
        encrypted_api_key=key,
    )


def _row(key: str, value: object) -> AppConfigOverride:
    return AppConfigOverride(key=key, value=value, encrypted_value=None)


def _plan(env, *, rows=(), profiles=(), can_encrypt=True) -> materialize.Plan:
    values, set_fields = env
    return materialize.build_plan(
        values, set_fields, {row.key: row for row in rows}, list(profiles), can_encrypt=can_encrypt
    )


def _item(plan: materialize.Plan, field: str) -> materialize.FieldPlan:
    return next(item for item in plan.fields if item.field == field)


def _db_rows(session_factory) -> dict[str, AppConfigOverride]:
    with session_factory() as session:
        return {row.key: row for row in session.scalars(select(AppConfigOverride))}


# ==========================================
# Chọn trường cần chuyển
# ==========================================
def test_value_different_from_code_default_is_written_and_removable() -> None:
    plan = _plan(_env(retrieval_default_top_k=6, cache_ttl_days=7, llm_temperature=0.4))

    assert _item(plan, "retrieval_default_top_k").action == WRITE
    assert _item(plan, "llm_temperature").action == WRITE
    # Trùng mặc định code: không ghi, dòng vẫn xoá được.
    assert _item(plan, "cache_ttl_days").action == DEFAULT
    assert set(plan.removable_aliases) == {"RETRIEVAL_DEFAULT_TOP_K", "CACHE_TTL_DAYS", "LLM_TEMPERATURE"}
    # Trường không đặt trong `.env` không có dòng để liệt kê.
    assert all(item.field != "related_questions_count" for item in plan.fields)


def test_env_only_field_is_never_written_or_removable() -> None:
    # HYBRID_RRF_K chỉ đặt trong `.env`: xoá dòng thì giá trị âm thầm về mặc định code.
    plan = _plan(_env(hybrid_rrf_k=30))

    assert all(item.field != "hybrid_rrf_k" for item in plan.fields)
    assert plan.writes == []
    assert "HYBRID_RRF_K" not in plan.removable_aliases


def test_field_with_db_row_is_skipped() -> None:
    plan = _plan(_env(retrieval_default_top_k=6), rows=[_row("retrieval_default_top_k", 8)])

    item = _item(plan, "retrieval_default_top_k")
    assert item.action == IN_DB
    assert item.removable
    assert plan.writes == []


def test_legacy_fields_are_not_written() -> None:
    plan = _plan(_env(retrieval_min_bm25_score=5.0, retrieval_min_vector_score=0.30))

    assert _item(plan, "retrieval_min_bm25_score").action == LEGACY
    assert _item(plan, "retrieval_min_vector_score").action == LEGACY
    assert plan.writes == []
    assert set(plan.removable_aliases) == {"RETRIEVAL_MIN_BM25_SCORE", "RETRIEVAL_MIN_VECTOR_SCORE"}


def test_real_vector_threshold_is_written() -> None:
    plan = _plan(_env(retrieval_min_vector_score=0.5))

    assert _item(plan, "retrieval_min_vector_score").action == WRITE


def test_blank_line_on_field_defaulting_to_none_matches_default() -> None:
    # `OPENAI_API_KEY=` và `OPENAI_BASE_URL=   ` cho chuỗi rỗng, không phải None.
    plan = _plan(_env(openai_api_key="", openai_base_url="   ", azure_openai_endpoint=""))

    for field in ("openai_api_key", "openai_base_url", "azure_openai_endpoint"):
        assert _item(plan, field).action == DEFAULT
        assert _item(plan, field).removable
    assert plan.writes == []


def test_llm_fields_are_written_even_with_profile_selected() -> None:
    # Lúc khởi động hồ sơ không được nạp lại: override + `.env` là nguồn duy nhất.
    plan = _plan(
        _env(llm_provider="gemini", gemini_model="gemini-2.5-pro"),
        rows=[_row("llm_profile_id", "profile-1"), _row("reranker_profile_id", "profile-2")],
    )

    assert _item(plan, "llm_provider").action == WRITE
    assert _item(plan, "gemini_model").action == WRITE


# ==========================================
# Allowlist URL
# ==========================================
def test_url_being_moved_keeps_its_line_and_suggests_allowlist() -> None:
    plan = _plan(_env(openai_compatible_base_url="http://10.0.0.5:8000/v1"))

    item = _item(plan, "openai_compatible_base_url")
    assert item.action == WRITE
    assert not item.removable
    assert "http://10.0.0.5:8000" in item.reasons[-1]
    assert list(plan.missing_origins) == ["http://10.0.0.5:8000"]
    assert "dòng sắp chuyển OPENAI_COMPATIBLE_BASE_URL" in plan.missing_origins["http://10.0.0.5:8000"]
    assert "http://10.0.0.5:8000" in plan.suggested_allowlist.split(",")


def test_existing_db_url_override_keeps_env_line_that_allows_it() -> None:
    # Admin lưu reranker_base_url trước đây; origin chỉ lọt allowlist nhờ RERANKER_BASE_URL.
    plan = _plan(
        _env(reranker_base_url="http://10.0.0.7:9000/v1"),
        rows=[_row("reranker_base_url", "http://10.0.0.7:9000/v2")],
    )

    item = _item(plan, "reranker_base_url")
    assert item.action == IN_DB
    assert not item.removable
    assert plan.missing_origins == {"http://10.0.0.7:9000": ["override DB reranker_base_url"]}


def test_profile_url_keeps_env_line_that_allows_it() -> None:
    profile = _profile("llm", "openai_compatible", "GPU", params={"base_url": "http://gpu.local:8000/v1"})
    plan = _plan(
        _env(openai_base_url="http://gpu.local:8000/v1"),
        rows=[_row("openai_base_url", "https://api.openai.com/v1")],
        profiles=[profile],
    )

    item = _item(plan, "openai_base_url")
    assert item.action == IN_DB
    assert not item.removable
    assert plan.missing_origins == {"http://gpu.local:8000": ["hồ sơ llm 'GPU'"]}


def test_suggested_allowlist_includes_builtin_origins_in_use() -> None:
    reranker = _profile("reranker", "jina", "Jina", params={"base_url": "https://api.jina.ai/v1"})
    plan = _plan(_env(openai_compatible_base_url="http://10.0.0.5:8000/v1"), profiles=[reranker])

    suggested = plan.suggested_allowlist.split(",")
    # Allowlist khác rỗng thay toàn bộ mặc định: phải giữ cả origin dựng sẵn đang dùng.
    assert "https://api.jina.ai" in suggested
    assert "http://10.0.0.5:8000" in suggested
    # OLLAMA_BASE_URL vẫn ở `.env` nên origin của nó cũng phải có.
    assert "http://localhost:11434" in suggested


def test_explicit_allowlist_makes_url_lines_removable() -> None:
    plan = _plan(
        _env(
            openai_compatible_base_url="http://10.0.0.5:8000/v1",
            llm_base_url_allowlist="http://10.0.0.5:8000,https://api.jina.ai",
        )
    )

    assert _item(plan, "openai_compatible_base_url").removable
    assert plan.missing_origins == {}
    assert plan.suggested_allowlist is None


def test_url_on_builtin_origin_is_removable() -> None:
    plan = _plan(_env(reranker_base_url="https://api.jina.ai/v1"))

    assert _item(plan, "reranker_base_url").removable
    assert plan.missing_origins == {}


# ==========================================
# Khoá dự phòng
# ==========================================
def test_llm_profile_without_key_keeps_env_key() -> None:
    plan = _plan(
        _env(openai_api_key=TEST_KEY, gemini_api_key=TEST_KEY),
        profiles=[
            _profile("llm", "openai", "OpenAI không khoá"),
            _profile("llm", "gemini", "Gemini có khoá", key="ciphertext"),
        ],
    )

    openai_key = _item(plan, "openai_api_key")
    assert openai_key.action == WRITE
    assert not openai_key.removable
    assert "OpenAI không khoá" in openai_key.reasons[-1]
    assert _item(plan, "gemini_api_key").removable


def test_compatible_llm_profile_does_not_use_env_key() -> None:
    plan = _plan(
        _env(openai_compatible_api_key=TEST_KEY),
        profiles=[_profile("llm", "openai_compatible", "Local")],
    )

    assert _item(plan, "openai_compatible_api_key").removable


def test_openai_embedding_profile_without_key_keeps_openai_key() -> None:
    plan = _plan(_env(openai_api_key=TEST_KEY), profiles=[_profile("embedding", "openai", "Embed")])

    assert not _item(plan, "openai_api_key").removable


def test_openai_embedding_profile_with_embedding_key_does_not_need_openai_key() -> None:
    plan = _plan(
        _env(openai_api_key=TEST_KEY, embedding_api_key="emb-key"),
        profiles=[_profile("embedding", "openai", "Embed")],
    )

    assert _item(plan, "openai_api_key").removable


def test_env_openai_embedding_without_embedding_key_keeps_openai_key() -> None:
    plan = _plan(_env(openai_api_key=TEST_KEY, embedding_provider="openai"))

    item = _item(plan, "openai_api_key")
    assert not item.removable
    assert "EMBEDDING_PROVIDER=openai" in item.reasons[-1]


def test_every_fallback_reason_is_listed_at_once() -> None:
    plan = _plan(
        _env(openai_api_key=TEST_KEY, embedding_provider="openai"),
        profiles=[_profile("llm", "openai", "Chat"), _profile("embedding", "openai", "Embed")],
    )

    reasons = _item(plan, "openai_api_key").reasons
    assert any("hồ sơ LLM 'Chat'" in reason for reason in reasons)
    assert any("hồ sơ embedding 'Embed'" in reason for reason in reasons)
    assert any("EMBEDDING_PROVIDER=openai" in reason for reason in reasons)


def test_blank_embedding_key_counts_as_missing() -> None:
    # `EMBEDDING_API_KEY=   ` (khoảng trắng) không phải khoá: OPENAI_API_KEY vẫn là khoá dự phòng.
    plan = _plan(_env(openai_api_key=TEST_KEY, embedding_api_key="   ", embedding_provider="openai"))

    assert not _item(plan, "openai_api_key").removable


# ==========================================
# Secret, ghi DB
# ==========================================
def test_secret_without_encryption_key_is_skipped_and_kept() -> None:
    plan = _plan(_env(reranker_api_key=TEST_KEY), can_encrypt=False)

    item = _item(plan, "reranker_api_key")
    assert item.action == SECRET_SKIPPED
    assert not item.removable
    assert plan.writes == []


def test_apply_writes_rows_encrypts_secrets_and_is_idempotent(config_store_db) -> None:
    env = _env(retrieval_default_top_k=6, reranker_api_key=TEST_KEY, cache_ttl_days=7)
    plan = _plan(env)

    with config_store_db() as session:
        written = materialize.apply_plan(session, plan)

    assert set(written) == {"retrieval_default_top_k", "reranker_api_key"}
    rows = _db_rows(config_store_db)
    assert rows["retrieval_default_top_k"].value == 6
    assert rows["reranker_api_key"].value is None
    assert TEST_KEY not in rows["reranker_api_key"].encrypted_value
    assert decrypt_secret(rows["reranker_api_key"].encrypted_value) == TEST_KEY
    assert "cache_ttl_days" not in rows

    # Chạy lại: mọi trường đã có dòng DB, không ghi thêm.
    again = _plan(env, rows=rows.values())
    assert again.writes == []
    with config_store_db() as session:
        assert materialize.apply_plan(session, again) == []
    assert set(_db_rows(config_store_db)) == set(rows)


def test_applied_rows_are_loaded_at_startup(config_store_db, monkeypatch) -> None:
    from app.core import config_store

    plan = _plan(_env(retrieval_default_top_k=6, llm_turn_deadline_seconds=120.0))
    with config_store_db() as session:
        materialize.apply_plan(session, plan)

    monkeypatch.setattr(settings, "retrieval_default_top_k", 4)
    monkeypatch.setattr(settings, "llm_turn_deadline_seconds", 60.0)
    with config_store_db() as session:
        applied = config_store.load_overrides(session)

    assert {"retrieval_default_top_k", "llm_turn_deadline_seconds"} <= set(applied)
    assert settings.retrieval_default_top_k == 6
    assert settings.llm_turn_deadline_seconds == 120.0


def test_main_dry_run_never_prints_secrets_or_writes(config_store_db, monkeypatch, capsys) -> None:
    monkeypatch.setattr(materialize, "env_snapshot", lambda: _env(openai_api_key=TEST_KEY, retrieval_default_top_k=6))

    assert materialize.main([]) == 0

    out = capsys.readouterr().out
    assert TEST_KEY not in out
    assert "OPENAI_API_KEY | (secret) | ghi DB" in out
    assert "RETRIEVAL_DEFAULT_TOP_K | 6 | ghi DB | có" in out
    assert _db_rows(config_store_db) == {}


def test_main_apply_writes(config_store_db, monkeypatch, capsys) -> None:
    monkeypatch.setattr(materialize, "env_snapshot", lambda: _env(retrieval_default_top_k=6))

    assert materialize.main(["--apply"]) == 0

    assert _db_rows(config_store_db)["retrieval_default_top_k"].value == 6
    assert "Đã ghi 1 trường: retrieval_default_top_k" in capsys.readouterr().out
