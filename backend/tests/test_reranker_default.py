"""Cross-encoder là bộ xếp hạng lại mặc định (A1, ticket 08 / CN12).

Cài mới, không đặt gì trong ``.env`` và chưa có cấu hình lưu thì bộ xếp hạng lại là
cross-encoder với model đã có ngưỡng hiệu chỉnh. Cấu hình đã lưu ở runtime config vẫn thắng
giá trị mặc định, và ``heuristic``/provider API vẫn chọn được trên trang quản trị.
"""

from __future__ import annotations

import logging

import pytest
from fastapi.testclient import TestClient

from app.core import config_store
from app.core.config import _INITIAL_SETTINGS, Settings, settings
from app.generation import confidence
from app.main import app

DEFAULT_MODEL = "cross-encoder/mmarco-mMiniLMv2-L12-H384-v1"
DOC_PATH = "docs/configuration.md"


@pytest.fixture
def restore_settings():
    snapshot = settings.model_dump()
    yield
    for field, value in snapshot.items():
        setattr(settings, field, value)


@pytest.fixture(autouse=True)
def _isolate_threshold_warning(monkeypatch):
    monkeypatch.setattr(confidence, "_warned", set())


def test_code_default_is_cross_encoder(monkeypatch) -> None:
    monkeypatch.delenv("RERANKER_PROVIDER", raising=False)

    defaults = Settings(_env_file=None)

    assert defaults.reranker_provider == "cross-encoder"
    # Không đổi model mặc định: ngưỡng hiệu chỉnh gắn với đúng model này.
    assert defaults.reranker_model == DEFAULT_MODEL


def test_api_schema_default_matches_settings(monkeypatch) -> None:
    from app.api.schemas import RerankerConfigPayload

    monkeypatch.delenv("RERANKER_PROVIDER", raising=False)
    assert RerankerConfigPayload.model_fields["provider"].default == "cross-encoder"
    assert Settings(_env_file=None).reranker_provider == "cross-encoder"


def test_get_config_reports_cross_encoder_by_default(admin_client, restore_settings, monkeypatch) -> None:
    # Đặt tường minh giá trị mặc định mới: test không phụ thuộc `.env` của máy chạy.
    monkeypatch.setattr(settings, "reranker_provider", "cross-encoder")
    data = admin_client.get("/api/config").json()

    assert data["reranker"]["provider"] == "cross-encoder"
    # Provider vẫn chọn được trên trang quản trị.
    assert "heuristic" in data["available_providers"]["reranker"]
    assert "cross-encoder" in data["available_providers"]["reranker"]


def test_default_provider_uses_calibrated_rerank_threshold(monkeypatch, restore_settings) -> None:
    monkeypatch.delenv("RERANKER_PROVIDER", raising=False)
    monkeypatch.delenv("RERANKER_MODEL", raising=False)
    defaults = Settings(_env_file=None)
    monkeypatch.setattr(settings, "embedding_model", "text-embedding-3-small")
    monkeypatch.setattr(settings, "reranker_enabled", True)
    monkeypatch.setattr(settings, "reranker_provider", defaults.reranker_provider)
    monkeypatch.setattr(settings, "reranker_model", defaults.reranker_model)
    monkeypatch.setattr(settings, "retrieval_min_rerank_score", None)

    gate = confidence.thresholds_from_settings()

    # Cross-encoder mặc định phải rơi vào bảng hiệu chỉnh, không phải "uncalibrated".
    assert gate.rerank_source == "calibrated"
    assert gate.min_rerank_score == confidence.RERANK_THRESHOLDS[DEFAULT_MODEL]


def test_switching_to_uncalibrated_cross_encoder_drops_the_signal(monkeypatch, restore_settings, caplog) -> None:
    """Chọn cross-encoder mà model không có trong bảng thì gate bỏ tín hiệu rerank kèm cảnh báo."""
    monkeypatch.setattr(settings, "reranker_enabled", True)
    monkeypatch.setattr(settings, "reranker_provider", "cross-encoder")
    monkeypatch.setattr(settings, "reranker_model", "unit-test/missing-model")
    monkeypatch.setattr(settings, "retrieval_min_rerank_score", None)
    monkeypatch.setattr(settings, "embedding_model", "text-embedding-3-small")
    # `_warn_once` nhớ khoá đã cảnh báo; xoá để lần gọi này thật sự phát cảnh báo.
    monkeypatch.setattr(confidence, "_warned", set())

    with caplog.at_level(logging.WARNING, logger="app.generation.confidence"):
        gate = confidence.thresholds_from_settings()

    assert gate.rerank_source == "uncalibrated"
    assert gate.min_rerank_score is None
    messages = [record.getMessage() for record in caplog.records if record.levelno == logging.WARNING]
    assert any("unit-test/missing-model" in message for message in messages), messages


def test_stored_heuristic_override_wins_the_new_default(config_store_db, restore_settings) -> None:
    """Một dòng ghi đè đúng bằng ``heuristic`` trong bảng cấu hình thắng mặc định mới."""
    with config_store_db() as session:
        config_store.apply_config_update(session, {"reranker": {"provider": "heuristic"}})
        session.commit()

    # Đúng đường khởi động: đọc cấu hình đã lưu đè lên mặc định của code.
    config_store.load_persisted_config()

    assert settings.reranker_provider == "heuristic"
    assert settings.reranker_model == DEFAULT_MODEL


@pytest.mark.parametrize("provider", ["heuristic", "cross-encoder", "rerank_api"])
def test_put_config_still_accepts_every_provider(admin_client, restore_settings, provider) -> None:
    data = admin_client.put("/api/config", json={"reranker": {"provider": provider}}).json()

    assert data["reranker"]["provider"] == provider
    # Có hiệu lực ngay: reranker đọc settings mỗi lần gọi.
    assert settings.reranker_provider == provider


def test_initial_settings_snapshot_carries_the_new_default(monkeypatch) -> None:
    """``_INITIAL_SETTINGS`` là baseline của ``save_overrides``: mặc định mới không tự thành override."""
    monkeypatch.delenv("RERANKER_PROVIDER", raising=False)
    assert _INITIAL_SETTINGS["reranker_provider"] == "cross-encoder"


def test_configured_reranker_provider_is_not_forced_back(config_store_db, restore_settings) -> None:
    """Provider API đã lưu không bị ghi đè khi khởi động lại."""
    with config_store_db() as session:
        config_store.apply_config_update(
            session, {"reranker": {"provider": "tei", "model": "BAAI/bge-reranker-v2-m3"}}
        )
        session.commit()

    config_store.load_persisted_config()

    assert (settings.reranker_provider, settings.reranker_model) == ("tei", "BAAI/bge-reranker-v2-m3")
