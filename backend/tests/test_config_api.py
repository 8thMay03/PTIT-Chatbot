from unittest.mock import MagicMock, patch

import pytest
from fastapi.testclient import TestClient

from app.core.config import Settings, settings
from app.main import app

client = TestClient(app)


@pytest.fixture(autouse=True)
def _admin_session(login_admin):
    """Mọi test trong file gọi API quản trị (config/retrieval): đăng nhập admin.

    require_admin vẫn hoạt động thật — fixture chỉ đi qua luồng login chuẩn.
    """
    login_admin(client)
    yield
    client.cookies.clear()


def test_get_config_returns_full_structure() -> None:
    response = client.get("/api/config")
    assert response.status_code == 200
    data = response.json()

    assert "llm" in data
    assert "retrieval" in data
    assert "reranker" in data
    assert "guardrails" in data
    assert "available_providers" in data

    assert data["llm"]["provider"] == settings.llm_provider
    assert "openai" in data["available_providers"]["llm"]
    assert "gemini" in data["available_providers"]["llm"]
    assert "heuristic" in data["available_providers"]["reranker"]
    assert "cross-encoder" in data["available_providers"]["reranker"]
    assert data["available_providers"]["reranker"] == [
        "heuristic",
        "cross-encoder",
        "rerank_api",
        "cohere",
        "jina",
        "voyage",
        "pinecone",
        "tei",
        "qwen",
    ]


def test_update_config_llm_and_toggles() -> None:
    payload = {
        "llm": {
            "provider": "gemini",
            "gemini_model": "gemini-1.5-pro",
            "temperature": 0.35,
        },
        "retrieval": {
            "multi_query_enabled": False,
            "top_k": 6,
            "hybrid_vector_weight": 0.8,
        },
        "reranker": {
            "enabled": False,
            "provider": "cross-encoder",
            "candidate_multiplier": 5,
        },
        "guardrails": {
            "scope_enabled": False,
            "min_vector_score": 0.25,
        },
    }

    response = client.put("/api/config", json=payload)
    assert response.status_code == 200
    data = response.json()

    assert data["llm"]["provider"] == "gemini"
    assert data["llm"]["gemini_model"] == "gemini-1.5-pro"
    assert data["llm"]["temperature"] == 0.35
    assert data["retrieval"]["multi_query_enabled"] is False
    assert data["retrieval"]["top_k"] == 6
    assert data["retrieval"]["hybrid_vector_weight"] == 0.8
    assert data["reranker"]["enabled"] is False
    assert data["reranker"]["provider"] == "cross-encoder"
    assert data["guardrails"]["scope_enabled"] is False
    assert data["guardrails"]["min_vector_score"] == 0.25

    # Verify global settings updated
    assert settings.llm_provider == "gemini"
    assert settings.multi_query_enabled is False
    assert settings.reranker_enabled is False
    assert settings.guardrail_scope_enabled is False


def test_reset_config_restores_defaults() -> None:
    expected_default_temp = Settings().llm_temperature

    # Change something
    client.put("/api/config", json={"llm": {"temperature": 1.75}, "retrieval": {"top_k": 9}})
    assert settings.llm_temperature == 1.75
    assert settings.retrieval_default_top_k == 9

    # Reset
    response = client.post("/api/config/reset")
    assert response.status_code == 200
    data = response.json()

    assert data["llm"]["temperature"] == expected_default_temp
    assert settings.llm_temperature == expected_default_temp
    assert settings.retrieval_default_top_k == Settings().retrieval_default_top_k


def test_test_llm_endpoint_success() -> None:
    with patch("app.llm.providers.openai_provider.OpenAIProvider.generate", return_value="OK PTIT"):
        with patch("app.llm.providers.openai_provider.OpenAIProvider.is_configured", return_value=True):
            payload = {
                "provider": "openai",
                "model": "gpt-4.1-mini",
                "api_key": "sk-testkey1234567890",
            }
            response = client.post("/api/config/test-llm", json=payload)
            assert response.status_code == 200
            data = response.json()
            assert data["success"] is True
            assert "OK PTIT" in data["sample_output"]
            assert data["latency_ms"] is not None


def test_test_llm_endpoint_unconfigured() -> None:
    payload = {
        "provider": "gemini",
        "api_key": "",
    }
    with patch("app.core.config.settings.gemini_api_key", None):
        response = client.post("/api/config/test-llm", json=payload)
        assert response.status_code == 200
        data = response.json()
        assert data["success"] is False
        assert "chưa được cấu hình" in data["message"]


def test_retrieval_test_endpoint_returns_disabled_guardrail(monkeypatch) -> None:
    """PUT guardrails.scope_enabled=false then /retrieval/test must not 500."""
    from app.api import routes

    original = settings.guardrail_scope_enabled

    response = client.put("/api/config", json={"guardrails": {"scope_enabled": False}})
    assert response.status_code == 200
    assert settings.guardrail_scope_enabled is False

    from app.generation.query_rewriter import VietnameseQueryRewriter

    class _Rewriter(VietnameseQueryRewriter):
        def rewrite(self, question, history=None, budget=None, correction=None):
            return question

    class _MultiQuery:
        def generate(self, query, budget=None):
            return [query]

    class _Retriever:
        def retrieve(self, query, top_k, dataset_ids=None):
            return [{"text": "Nội dung không liên quan", "vector_score": 0.1, "bm25_score": 0.5}]

    monkeypatch.setattr(routes.rag_chain, "query_rewriter", _Rewriter())
    monkeypatch.setattr(routes.rag_chain, "multi_query_generator", _MultiQuery())
    monkeypatch.setattr(routes.rag_chain, "retriever", _Retriever())
    monkeypatch.setattr(settings, "reranker_enabled", False)

    try:
        resp = client.post("/api/retrieval/test", json={"query": "Thủ đô của Nhật Bản là gì?", "top_k": 4})
    finally:
        settings.guardrail_scope_enabled = original

    assert resp.status_code == 200
    assert resp.json()["retrieval_debug"]["guardrail"] == {
        "allowed": True,
        "reason": "disabled",
    }


def test_chat_endpoint_returns_200_when_scope_guardrail_disabled(api_db, student_client, monkeypatch) -> None:
    """PUT guardrails.scope_enabled=false then /chat must return HTTP 200."""
    from types import SimpleNamespace

    from app.api import routes
    from app.generation.rag_chain import NO_CONTEXT_ANSWER

    original = settings.guardrail_scope_enabled

    response = client.put("/api/config", json={"guardrails": {"scope_enabled": False}})
    assert response.status_code == 200
    assert settings.guardrail_scope_enabled is False

    monkeypatch.setattr(routes, "ensure_conversation", lambda *a, **k: SimpleNamespace(id="conv-1"))
    monkeypatch.setattr(routes, "get_recent_conversation_history", lambda *a, **k: [])
    monkeypatch.setattr(routes, "add_message", lambda *a, **k: SimpleNamespace(id="msg-1"))
    monkeypatch.setattr(routes, "add_message_sources", lambda *a, **k: None)
    monkeypatch.setattr(settings, "conversation_memory_enabled", False)

    from app.generation.query_rewriter import VietnameseQueryRewriter

    class _Rewriter(VietnameseQueryRewriter):
        def rewrite(self, question, history=None, budget=None, correction=None):
            return question

    class _MultiQuery:
        def generate(self, query, budget=None):
            return [query]

    class _WeakRetriever:
        def retrieve(self, query, top_k, dataset_ids=None):
            return [{"text": "Nội dung không liên quan", "vector_score": 0.1, "bm25_score": 0.5}]

    monkeypatch.setattr(routes.rag_chain, "query_rewriter", _Rewriter())
    monkeypatch.setattr(routes.rag_chain, "multi_query_generator", _MultiQuery())
    monkeypatch.setattr(routes.rag_chain, "retriever", _WeakRetriever())
    monkeypatch.setattr(settings, "reranker_enabled", False)

    try:
        resp = student_client.post("/api/chat", json={"message": "Thủ đô của Nhật Bản là gì?"})
    finally:
        settings.guardrail_scope_enabled = original

    assert resp.status_code == 200
    assert resp.json()["answer"] == NO_CONTEXT_ANSWER


@pytest.fixture
def calibrated_gate(monkeypatch):
    """Gate dùng bảng hiệu chỉnh của text-embedding-3-small, độc lập với `.env` local."""
    monkeypatch.setattr(settings, "embedding_model", "text-embedding-3-small")
    monkeypatch.setattr(settings, "retrieval_min_vector_score", None)
    monkeypatch.setattr(settings, "retrieval_min_bm25_norm_score", 0.25)
    monkeypatch.setattr(settings, "retrieval_min_bm25_score", 2.0)
    monkeypatch.setattr(settings, "retrieval_min_bm25_folded_norm_score", 0.40)


def test_get_config_reports_effective_gate_thresholds(calibrated_gate) -> None:
    from app.generation.confidence import VECTOR_THRESHOLDS

    guardrails = client.get("/api/config").json()["guardrails"]

    assert guardrails["min_vector_score"] == VECTOR_THRESHOLDS["text-embedding-3-small"]
    assert guardrails["vector_threshold_source"] == "calibrated"
    assert guardrails["min_bm25_norm_score"] == 0.25
    assert guardrails["min_bm25_folded_norm_score"] == 0.40
    # Trường cũ vẫn có cho UI hiện tại.
    assert guardrails["min_bm25_score"] == 2.0


def test_get_config_reports_the_group_selection_threshold(calibrated_gate) -> None:
    """QT2 (ticket 11): ngưỡng chọn nhóm hiện được và mặc định thấp hơn ngưỡng căn cứ."""
    guardrails = client.get("/api/config").json()["guardrails"]

    assert guardrails["min_group_vector_score"] == settings.retrieval_min_group_vector_score
    assert guardrails["min_group_vector_score"] < guardrails["min_vector_score"]
    assert client.get("/api/config").json()["tuning_defaults"]["guardrails.min_group_vector_score"] == 0.36


def test_group_selection_threshold_round_trips_and_is_persisted(restore_settings, monkeypatch) -> None:
    from app.core.config_store import PERSISTED_FIELDS

    assert "retrieval_min_group_vector_score" in PERSISTED_FIELDS
    response = client.put("/api/config", json={"guardrails": {"min_group_vector_score": 0.44}})

    assert response.status_code == 200, response.text
    assert response.json()["guardrails"]["min_group_vector_score"] == 0.44
    assert settings.retrieval_min_group_vector_score == 0.44


@pytest.mark.parametrize("value", [1.5, -0.2, True])
def test_group_selection_threshold_out_of_range_is_422(restore_settings, value) -> None:
    before = settings.retrieval_min_group_vector_score

    response = client.put("/api/config", json={"guardrails": {"min_group_vector_score": value}})

    assert response.status_code == 422
    assert settings.retrieval_min_group_vector_score == before


def test_saving_displayed_thresholds_does_not_freeze_vector_override(calibrated_gate) -> None:
    # UI hiện tại gửi lại mọi ngưỡng đang hiển thị mỗi lần lưu.
    shown = client.get("/api/config").json()["guardrails"]
    response = client.put(
        "/api/config",
        json={"guardrails": {"min_vector_score": shown["min_vector_score"], "min_bm25_score": shown["min_bm25_score"]}},
    )

    assert response.status_code == 200
    assert settings.retrieval_min_vector_score is None
    assert response.json()["guardrails"]["vector_threshold_source"] == "calibrated"


def test_legacy_vector_default_from_old_ui_is_ignored(calibrated_gate) -> None:
    response = client.put("/api/config", json={"guardrails": {"min_vector_score": 0.30}})

    assert settings.retrieval_min_vector_score is None
    assert response.json()["guardrails"]["vector_threshold_source"] == "calibrated"


def test_update_bm25_norm_threshold_and_raw_bm25_stays_accepted(calibrated_gate) -> None:
    response = client.put(
        "/api/config",
        json={"guardrails": {"min_bm25_norm_score": 0.4, "min_bm25_score": 7.5, "min_vector_score": 0.55}},
    )

    guardrails = response.json()["guardrails"]
    assert guardrails["min_bm25_norm_score"] == 0.4
    assert guardrails["min_bm25_score"] == 7.5
    assert guardrails["min_vector_score"] == 0.55
    assert guardrails["vector_threshold_source"] == "override"


def test_update_folded_bm25_threshold_is_clamped_and_null_disables(calibrated_gate, monkeypatch) -> None:
    from app.core.config import _INITIAL_SETTINGS

    monkeypatch.setitem(_INITIAL_SETTINGS, "retrieval_min_bm25_folded_norm_score", 0.40)
    response = client.put("/api/config", json={"guardrails": {"min_bm25_folded_norm_score": 0.45}})
    assert response.json()["guardrails"]["min_bm25_folded_norm_score"] == 0.45

    response = client.put("/api/config", json={"guardrails": {"min_bm25_folded_norm_score": 1.7}})
    assert response.json()["guardrails"]["min_bm25_folded_norm_score"] == 1.0

    response = client.put("/api/config", json={"guardrails": {"min_bm25_folded_norm_score": -0.2}})
    assert response.json()["guardrails"]["min_bm25_folded_norm_score"] == 0.0

    # Bỏ trường thì giữ nguyên; null tắt tín hiệu bỏ dấu (D-05), không về giá trị `.env`.
    response = client.put("/api/config", json={"guardrails": {"min_bm25_norm_score": 0.25}})
    assert response.json()["guardrails"]["min_bm25_folded_norm_score"] == 0.0
    response = client.put("/api/config", json={"guardrails": {"min_bm25_folded_norm_score": None}})
    assert response.status_code == 200
    assert response.json()["guardrails"]["min_bm25_folded_norm_score"] is None
    assert settings.retrieval_min_bm25_folded_norm_score is None


def test_null_vector_threshold_clears_override(calibrated_gate, monkeypatch) -> None:
    from app.core.config import _INITIAL_SETTINGS
    from app.generation.confidence import VECTOR_THRESHOLDS

    monkeypatch.setitem(_INITIAL_SETTINGS, "retrieval_min_vector_score", None)
    client.put("/api/config", json={"guardrails": {"min_vector_score": 0.55}})
    assert settings.retrieval_min_vector_score == 0.55

    response = client.put("/api/config", json={"guardrails": {"min_vector_score": None}})

    assert response.status_code == 200
    guardrails = response.json()["guardrails"]
    assert settings.retrieval_min_vector_score is None
    assert guardrails["vector_threshold_source"] == "calibrated"
    assert guardrails["min_vector_score"] == VECTOR_THRESHOLDS["text-embedding-3-small"]
    assert guardrails["calibrated_min_vector_score"] == VECTOR_THRESHOLDS["text-embedding-3-small"]


def test_null_vector_threshold_on_uncalibrated_model_disables_signal(calibrated_gate, monkeypatch) -> None:
    from app.core.config import _INITIAL_SETTINGS

    monkeypatch.setitem(_INITIAL_SETTINGS, "retrieval_min_vector_score", None)
    monkeypatch.setattr(settings, "embedding_model", "unit-test-uncalibrated-embedding")
    monkeypatch.setattr(settings, "retrieval_min_vector_score", 0.5)

    guardrails = client.put("/api/config", json={"guardrails": {"min_vector_score": None}}).json()["guardrails"]

    assert guardrails["vector_threshold_source"] == "uncalibrated"
    assert guardrails["min_vector_score"] is None
    assert guardrails["calibrated_min_vector_score"] is None


def test_null_rerank_threshold_clears_override(calibrated_gate, monkeypatch) -> None:
    from app.core.config import _INITIAL_SETTINGS
    from app.generation.confidence import RERANK_THRESHOLDS

    model = "cross-encoder/mmarco-mMiniLMv2-L12-H384-v1"
    monkeypatch.setitem(_INITIAL_SETTINGS, "retrieval_min_rerank_score", None)
    monkeypatch.setattr(settings, "reranker_enabled", True)
    monkeypatch.setattr(settings, "reranker_provider", "cross-encoder")
    monkeypatch.setattr(settings, "reranker_model", model)
    monkeypatch.setattr(settings, "retrieval_min_rerank_score", -0.5)
    assert client.get("/api/config").json()["guardrails"]["rerank_threshold_source"] == "override"

    guardrails = client.put("/api/config", json={"guardrails": {"min_rerank_score": None}}).json()["guardrails"]

    assert settings.retrieval_min_rerank_score is None
    assert guardrails["min_rerank_score"] == RERANK_THRESHOLDS[model]
    assert guardrails["rerank_threshold_source"] == "calibrated"


def test_rerank_api_gate_ignores_cross_encoder_table(calibrated_gate, monkeypatch) -> None:
    from app.core.config import _INITIAL_SETTINGS

    # Trùng tên mô hình đã hiệu chỉnh cho cross-encoder vẫn không dùng bảng (D-03).
    monkeypatch.setitem(_INITIAL_SETTINGS, "retrieval_min_rerank_score", None)
    monkeypatch.setattr(settings, "reranker_enabled", True)
    monkeypatch.setattr(settings, "reranker_provider", "rerank_api")
    monkeypatch.setattr(settings, "reranker_model", "cross-encoder/mmarco-mMiniLMv2-L12-H384-v1")
    monkeypatch.setattr(settings, "retrieval_min_rerank_score", None)

    guardrails = client.get("/api/config").json()["guardrails"]
    assert guardrails["rerank_threshold_source"] == "uncalibrated"
    assert guardrails["min_rerank_score"] is None
    assert guardrails["calibrated_min_rerank_score"] is None

    guardrails = client.put("/api/config", json={"guardrails": {"min_rerank_score": 0.4}}).json()["guardrails"]
    assert guardrails["rerank_threshold_source"] == "override"
    assert guardrails["min_rerank_score"] == 0.4


def test_omitted_thresholds_keep_overrides(calibrated_gate, monkeypatch) -> None:
    monkeypatch.setattr(settings, "retrieval_min_vector_score", 0.55)
    monkeypatch.setattr(settings, "retrieval_min_rerank_score", -0.5)

    response = client.put("/api/config", json={"retrieval": {"top_k": settings.retrieval_default_top_k}})

    assert response.status_code == 200
    assert settings.retrieval_min_vector_score == 0.55
    assert settings.retrieval_min_rerank_score == -0.5
    assert response.json()["guardrails"]["vector_threshold_source"] == "override"


def test_query_rewrite_toggle_round_trips() -> None:
    original = settings.query_rewrite_use_llm
    try:
        response = client.put("/api/config", json={"retrieval": {"query_rewrite_use_llm": True}})
        assert response.status_code == 200
        assert response.json()["retrieval"]["query_rewrite_use_llm"] is True
        assert client.get("/api/config").json()["retrieval"]["query_rewrite_use_llm"] is True
        assert settings.query_rewrite_use_llm is True
    finally:
        settings.query_rewrite_use_llm = original


def test_query_correction_toggle_round_trips() -> None:
    original = settings.query_correction_enabled
    try:
        for value in (True, False):
            response = client.put("/api/config", json={"retrieval": {"query_correction_enabled": value}})
            assert response.status_code == 200
            assert response.json()["retrieval"]["query_correction_enabled"] is value
            assert client.get("/api/config").json()["retrieval"]["query_correction_enabled"] is value
            assert settings.query_correction_enabled is value

        # None (hoặc bỏ khóa) giữ nguyên giá trị đang chạy.
        settings.query_correction_enabled = True
        response = client.put("/api/config", json={"retrieval": {"query_correction_enabled": None}})
        assert response.status_code == 200
        assert settings.query_correction_enabled is True
    finally:
        settings.query_correction_enabled = original


def test_query_decomposition_toggle_round_trips_in_both_blocks() -> None:
    original_enabled = settings.query_decomposition_enabled
    original_max = settings.query_decomposition_max_queries
    try:
        response = client.put("/api/config", json={"experiment": {"query_decomposition_enabled": True}})
        assert response.status_code == 200, response.text
        data = response.json()
        # Tab Chatbot đọc khối experiment; client cũ đọc khối retrieval.
        assert data["experiment"]["query_decomposition_enabled"] is True
        assert data["retrieval"]["query_decomposition_enabled"] is True
        assert settings.query_decomposition_enabled is True
        assert client.get("/api/config").json()["experiment"]["query_decomposition_enabled"] is True

        response = client.put(
            "/api/config",
            json={"retrieval": {"query_decomposition_enabled": False, "query_decomposition_max_queries": 4}},
        )
        assert response.status_code == 200, response.text
        data = response.json()
        assert data["experiment"]["query_decomposition_enabled"] is False
        assert data["retrieval"]["query_decomposition_enabled"] is False
        assert data["retrieval"]["query_decomposition_max_queries"] == 4
        assert settings.query_decomposition_max_queries == 4

        # Bỏ khoá thì giữ nguyên; null cũng vậy (không phải ngưỡng có thể xoá).
        response = client.put(
            "/api/config", json={"retrieval": {"query_decomposition_enabled": None, "query_decomposition_max_queries": None}}
        )
        assert response.status_code == 200
        assert settings.query_decomposition_max_queries == 4
    finally:
        settings.query_decomposition_enabled = original_enabled
        settings.query_decomposition_max_queries = original_max


@pytest.mark.parametrize(("sent", "stored"), [(1, 2), (0, 2), (2, 2), (5, 5), (6, 5), (9, 5)])
def test_query_decomposition_max_queries_is_clamped(sent, stored) -> None:
    original = settings.query_decomposition_max_queries
    try:
        response = client.put("/api/config", json={"retrieval": {"query_decomposition_max_queries": sent}})
        assert response.status_code == 200, response.text
        assert response.json()["retrieval"]["query_decomposition_max_queries"] == stored
        assert settings.query_decomposition_max_queries == stored
    finally:
        settings.query_decomposition_max_queries = original


def test_query_decomposition_defaults_are_off() -> None:
    assert Settings().query_decomposition_enabled is False
    assert Settings().query_decomposition_max_queries == 3


def test_hybrid_vector_weight_default_matches_api_schema(monkeypatch) -> None:
    from app.api.schemas import RetrievalConfigPayload

    monkeypatch.delenv("HYBRID_VECTOR_WEIGHT", raising=False)
    assert Settings(_env_file=None).hybrid_vector_weight == 0.5
    assert RetrievalConfigPayload.model_fields["hybrid_vector_weight"].default == 0.5


def test_chunk_defaults_match_eval_index(monkeypatch) -> None:
    # Không có .env/biến môi trường: mặc định code là kích thước của index và bộ eval D26.
    for name in ("CHUNK_SIZE", "CHUNK_OVERLAP", "CHILD_CHUNK_SIZE", "CHILD_CHUNK_OVERLAP"):
        monkeypatch.delenv(name, raising=False)
    defaults = Settings(_env_file=None)

    assert (defaults.chunk_size, defaults.chunk_overlap) == (2048, 256)
    assert (defaults.child_chunk_size, defaults.child_chunk_overlap) == (1024, 128)


def test_get_config_updated_at_is_null_then_iso_with_timezone(calibrated_gate, monkeypatch) -> None:
    from datetime import datetime

    from app.core import config_store
    from app.core.config import _INITIAL_SETTINGS

    monkeypatch.setitem(_INITIAL_SETTINGS, "retrieval_default_top_k", 4)
    monkeypatch.setattr(settings, "retrieval_default_top_k", 4)
    monkeypatch.setattr(config_store, "_now_iso", lambda: "2026-11-17T01:00:00+00:00")

    assert client.get("/api/config").json()["updated_at"] is None

    updated_at = client.put("/api/config", json={"retrieval": {"top_k": 7}}).json()["updated_at"]
    parsed = datetime.fromisoformat(updated_at)
    assert parsed.tzinfo is not None
    assert parsed.isoformat() == "2026-11-17T01:00:00+00:00"


def test_reset_config_returns_new_updated_at(calibrated_gate, monkeypatch) -> None:
    from datetime import datetime

    from app.core import config_store
    from app.core.config import _INITIAL_SETTINGS

    monkeypatch.setitem(_INITIAL_SETTINGS, "retrieval_default_top_k", 4)
    monkeypatch.setattr(settings, "retrieval_default_top_k", 4)
    stamps = iter(["2026-11-17T02:00:00+00:00", "2026-11-17T02:05:00+00:00"])
    monkeypatch.setattr(config_store, "_now_iso", lambda: next(stamps))

    client.put("/api/config", json={"retrieval": {"top_k": 7}})
    reset = client.post("/api/config/reset").json()

    assert datetime.fromisoformat(reset["updated_at"]).isoformat() == "2026-11-17T02:05:00+00:00"


# ==========================================
# Tab Tham số: trường mới của GET/PUT /config
# ==========================================
@pytest.fixture
def restore_settings():
    """PUT /config đổi settings toàn cục: trả lại nguyên trạng sau test."""
    snapshot = settings.model_dump()
    yield
    for field, value in snapshot.items():
        setattr(settings, field, value)


def test_get_config_exposes_tuning_blocks() -> None:
    data = client.get("/api/config").json()

    assert data["retrieval"]["hybrid_folded_vector_weight"] == settings.hybrid_folded_vector_weight
    assert data["reranker"]["lexical_weight"] == settings.reranker_lexical_weight
    assert data["conversation"] == {
        "memory_enabled": settings.conversation_memory_enabled,
        "max_messages": settings.conversation_memory_max_messages,
        "max_chars": settings.conversation_memory_max_chars,
    }
    assert data["answer"] == {
        "turn_deadline_seconds": settings.llm_turn_deadline_seconds,
        "reasoning_stream_enabled": settings.llm_reasoning_stream_enabled,
        "related_questions_count": settings.related_questions_count,
        "related_check_enabled": settings.related_check_enabled,
        "cache_ttl_days": settings.cache_ttl_days,
        "advisory_enabled": settings.advisory_enabled,
    }
    assert data["chunking"] == {
        "chunk_size": settings.chunk_size,
        "chunk_overlap": settings.chunk_overlap,
        "parent_child_enabled": settings.parent_child_chunking_enabled,
        "child_chunk_size": settings.child_chunk_size,
        "child_chunk_overlap": settings.child_chunk_overlap,
        "min_child_chunk_chars": settings.min_child_chunk_chars,
        "chunk_strategy": settings.chunk_strategy,
        "fixed_chunks_enabled": settings.fixed_chunks_enabled,
        "scan_detection_enabled": settings.scan_detection_enabled,
        "applies": "next_chunk",
    }


def test_tuning_defaults_are_code_defaults_not_env(monkeypatch) -> None:
    from app.core.config import TUNING_FIELDS

    monkeypatch.setattr(settings, "hybrid_rrf_k", 99)
    defaults = client.get("/api/config").json()["tuning_defaults"]

    assert set(defaults) == set(TUNING_FIELDS)
    assert defaults["retrieval.hybrid_rrf_k"] == 60
    assert defaults["retrieval.hybrid_folded_vector_weight"] == 0.3
    assert defaults["guardrails.min_bm25_folded_norm_score"] == 0.40
    assert defaults["guardrails.min_vector_score"] is None
    assert defaults["answer.turn_deadline_seconds"] == 60.0
    assert defaults["conversation.memory_enabled"] is True
    # int giữ nguyên kiểu, không thành 60.0.
    assert isinstance(defaults["retrieval.hybrid_rrf_k"], int)


def test_put_tuning_fields_updates_settings(restore_settings) -> None:
    payload = {
        "retrieval": {"hybrid_folded_vector_weight": 0.2, "hybrid_candidate_multiplier": 6, "hybrid_rrf_k": 30},
        "reranker": {"vector_weight": 0.5, "bm25_weight": 0.3, "lexical_weight": 0.2},
        "conversation": {"memory_enabled": False, "max_messages": 10, "max_chars": 8000},
        "answer": {
            "turn_deadline_seconds": 120,
            "reasoning_stream_enabled": False,
            "related_questions_count": 2,
            "cache_ttl_days": 30,
        },
    }
    response = client.put("/api/config", json=payload)
    assert response.status_code == 200, response.text
    data = response.json()

    assert data["retrieval"]["hybrid_candidate_multiplier"] == 6
    assert data["conversation"]["max_chars"] == 8000
    assert data["answer"]["turn_deadline_seconds"] == 120.0
    assert settings.hybrid_folded_vector_weight == 0.2
    assert settings.hybrid_rrf_k == 30
    assert settings.reranker_vector_weight == 0.5
    assert settings.conversation_memory_enabled is False
    assert settings.conversation_memory_max_messages == 10
    assert settings.llm_turn_deadline_seconds == 120.0
    assert isinstance(settings.llm_turn_deadline_seconds, float)
    assert settings.llm_reasoning_stream_enabled is False
    assert settings.related_questions_count == 2
    assert settings.cache_ttl_days == 30


@pytest.mark.parametrize(
    "payload",
    [
        {"retrieval": {"hybrid_rrf_k": 0}},
        {"retrieval": {"hybrid_rrf_k": 1001}},
        {"retrieval": {"hybrid_candidate_multiplier": 11}},
        {"retrieval": {"hybrid_folded_vector_weight": 1.5}},
        {"reranker": {"lexical_weight": -0.1}},
        {"conversation": {"max_messages": 51}},
        {"conversation": {"max_chars": -1}},
        {"answer": {"turn_deadline_seconds": 4.9}},
        {"answer": {"turn_deadline_seconds": 291}},
        {"answer": {"related_questions_count": 6}},
        {"answer": {"cache_ttl_days": 0}},
    ],
)
def test_put_tuning_field_out_of_range_is_422_and_changes_nothing(payload, restore_settings) -> None:
    before = settings.model_dump()
    # Trường hợp lệ đi kèm cũng không được ghi.
    payload = {**payload, "llm": {"temperature": 1.3}}

    response = client.put("/api/config", json=payload)

    assert response.status_code == 422, response.text
    assert settings.model_dump() == before


@pytest.mark.parametrize(
    "payload",
    [
        {"retrieval": {"hybrid_rrf_k": True}},
        {"retrieval": {"hybrid_folded_vector_weight": False}},
        {"reranker": {"vector_weight": True}},
        {"conversation": {"max_messages": True}},
        {"answer": {"turn_deadline_seconds": True}},
        {"answer": {"cache_ttl_days": 7.5}},
        {"answer": {"cache_ttl_days": "7"}},
        {"conversation": {"memory_enabled": 1}},
        {"answer": {"reasoning_stream_enabled": "false"}},
    ],
)
def test_put_tuning_field_wrong_type_is_422(payload, restore_settings) -> None:
    before = settings.model_dump()

    response = client.put("/api/config", json=payload)

    assert response.status_code == 422, response.text
    assert settings.model_dump() == before


@pytest.mark.parametrize(
    "payload",
    [
        {"retrieval": {"hybrid_candidate_multiplier": None}},
        {"retrieval": {"hybrid_rrf_k": None}},
        {"reranker": {"bm25_weight": None}},
        {"conversation": {"memory_enabled": None}},
        {"conversation": {"max_chars": None}},
        {"answer": {"turn_deadline_seconds": None}},
        {"answer": {"reasoning_stream_enabled": None}},
        {"answer": {"related_questions_count": None}},
        {"answer": {"cache_ttl_days": None}},
    ],
)
def test_put_explicit_null_for_non_nullable_tuning_field_is_422(payload, restore_settings) -> None:
    before = settings.model_dump()

    response = client.put("/api/config", json=payload)

    assert response.status_code == 422, response.text
    assert settings.model_dump() == before


def test_update_runtime_config_rejects_bad_numbers_directly(restore_settings) -> None:
    from app.core.config import ConfigValidationError, update_runtime_config

    with pytest.raises(ConfigValidationError):
        update_runtime_config({"answer": {"cache_ttl_days": True}})
    with pytest.raises(ConfigValidationError):
        update_runtime_config({"retrieval": {"hybrid_folded_vector_weight": float("nan")}})


def test_null_folded_vector_weight_sets_none_and_default_restores(restore_settings) -> None:
    response = client.put("/api/config", json={"retrieval": {"hybrid_folded_vector_weight": None}})
    assert response.status_code == 200, response.text
    assert response.json()["retrieval"]["hybrid_folded_vector_weight"] is None
    assert settings.hybrid_folded_vector_weight is None

    default = client.get("/api/config").json()["tuning_defaults"]["retrieval.hybrid_folded_vector_weight"]
    response = client.put("/api/config", json={"retrieval": {"hybrid_folded_vector_weight": default}})
    assert response.json()["retrieval"]["hybrid_folded_vector_weight"] == 0.3


def test_omitted_tuning_fields_are_unchanged(restore_settings, monkeypatch) -> None:
    monkeypatch.setattr(settings, "hybrid_folded_vector_weight", 0.25)
    monkeypatch.setattr(settings, "llm_turn_deadline_seconds", 90.0)

    response = client.put("/api/config", json={"answer": {"cache_ttl_days": 14}})

    assert response.status_code == 200, response.text
    assert settings.hybrid_folded_vector_weight == 0.25
    assert settings.llm_turn_deadline_seconds == 90.0


def test_reset_restores_tuning_fields_including_turn_deadline(restore_settings) -> None:
    from app.core.config import _INITIAL_SETTINGS

    client.put(
        "/api/config",
        json={
            "answer": {"turn_deadline_seconds": 200, "cache_ttl_days": 45},
            "retrieval": {"hybrid_rrf_k": 500, "hybrid_folded_vector_weight": None},
            "conversation": {"max_messages": 40},
        },
    )
    assert settings.llm_turn_deadline_seconds == 200.0

    response = client.post("/api/config/reset")

    assert response.status_code == 200
    fresh = Settings()
    assert settings.llm_turn_deadline_seconds == fresh.llm_turn_deadline_seconds
    assert settings.llm_turn_deadline_seconds == _INITIAL_SETTINGS["llm_turn_deadline_seconds"]
    assert settings.cache_ttl_days == fresh.cache_ttl_days
    assert settings.hybrid_rrf_k == fresh.hybrid_rrf_k
    assert settings.hybrid_folded_vector_weight == fresh.hybrid_folded_vector_weight
    assert settings.conversation_memory_max_messages == fresh.conversation_memory_max_messages
    assert response.json()["answer"]["turn_deadline_seconds"] == fresh.llm_turn_deadline_seconds


def test_no_persisted_field_is_excluded_from_reset() -> None:
    from app.core.config import _RESET_EXCLUDED_FIELDS
    from app.core.config_store import PERSISTED_FIELDS

    assert not PERSISTED_FIELDS & _RESET_EXCLUDED_FIELDS


def test_every_tunable_field_is_persisted_and_in_schema() -> None:
    from app.api.schemas import UpdateConfigRequest
    from app.core.config import TUNABLE_RANGES
    from app.core.config_store import PERSISTED_FIELDS

    for (block, key), spec in TUNABLE_RANGES.items():
        assert spec.field in PERSISTED_FIELDS, spec.field
        block_model = UpdateConfigRequest.model_fields[block].annotation.__args__[0]
        assert key in block_model.model_fields, f"{block}.{key}"


def test_every_tunable_field_is_returned_by_get_config(restore_settings) -> None:
    """Trường chỉnh được phải trả **đúng giá trị đang chạy**, không chỉ có mặt.

    Bug bắt được: `audience_context_enabled` có trong TUNABLE_RANGES và schema nhưng thiếu
    trong `get_runtime_config_dict()`. Vì payload có mặc định, GET vẫn trả đủ khóa nhưng luôn
    trả `True`, nên tắt cờ rồi GET lại vẫn thấy bật. Vì vậy phải so giá trị, không chỉ so khóa.
    """
    from app.core.config import TUNABLE_RANGES

    # Hai ngưỡng gate trả **giá trị hiệu lực** (bảng hiệu chỉnh theo model hoặc ghi đè), không
    # phải giá trị thô trong Settings; đã có test riêng cho chúng.
    effective_only = {"guardrails.min_vector_score", "guardrails.min_rerank_score"}
    for (block, key), spec in TUNABLE_RANGES.items():
        if f"{block}.{key}" in effective_only:
            continue
        current = getattr(settings, spec.field)
        data = client.get("/api/config").json()
        assert key in (data.get(block) or {}), f"GET /config thiếu {block}.{key}"
        assert data[block][key] == current, f"{block}.{key}: GET trả {data[block][key]}, settings là {current}"


def test_every_tunable_flag_reaches_the_next_get(restore_settings) -> None:
    """Mỗi cờ A1: tắt qua PUT rồi GET phải thấy tắt (không bị mặc định schema che)."""
    from app.core.config import TUNABLE_RANGES

    flags = [(block, key, spec) for (block, key), spec in TUNABLE_RANGES.items() if spec.kind is bool]
    assert flags, "không có cờ nào để kiểm"
    for block, key, spec in flags:
        original = getattr(settings, spec.field)
        client.put("/api/config", json={block: {key: not original}})
        seen = client.get("/api/config").json()[block][key]
        client.put("/api/config", json={block: {key: original}})
        assert seen is (not original), f"{block}.{key}: GET trả {seen}, mong đợi {not original}"


def test_every_config_payload_key_is_returned_by_get_config() -> None:
    """Mọi khóa khai trong hợp đồng GET /config phải có giá trị thật, không chỉ có trong schema."""
    from app.api import schemas

    data = client.get("/api/config").json()
    blocks = {
        "llm": schemas.LLMConfigPayload,
        "retrieval": schemas.RetrievalConfigPayload,
        "reranker": schemas.RerankerConfigPayload,
        "guardrails": schemas.GuardrailsConfigPayload,
        "conversation": schemas.ConversationConfigPayload,
        "answer": schemas.AnswerConfigPayload,
        "chunking": schemas.ChunkingConfigPayload,
        "embedding": schemas.EmbeddingConfigPayload,
        "experiment": schemas.ExperimentConfigPayload,
    }
    missing = {
        block: sorted(set(model.model_fields) - set(data.get(block) or {}))
        for block, model in blocks.items()
        if set(model.model_fields) - set(data.get(block) or {})
    }
    assert not missing, f"GET /config thiếu khóa: {missing}"


@pytest.mark.parametrize(
    ("block", "key"),
    [
        ("retrieval", "bm25_segmentation_enabled"),
        ("retrieval", "official_priority_enabled"),
        ("retrieval", "audience_context_enabled"),
        ("experiment", "official_priority_enabled"),
        ("experiment", "audience_context_enabled"),
        ("answer", "advisory_enabled"),
        ("chunking", "scan_detection_enabled"),
        ("guardrails", "scope_enabled"),
    ],
)
def test_flag_round_trips_through_get_config(restore_settings, block, key) -> None:
    """Bật/tắt từng cờ A1: giá trị PUT vào phải hiện lại ngay ở GET (không cần restart)."""
    original = client.get("/api/config").json()[block][key]

    turned_off = client.put("/api/config", json={block: {key: False}})
    assert turned_off.status_code == 200, turned_off.text
    assert turned_off.json()[block][key] is False
    assert client.get("/api/config").json()[block][key] is False

    back = client.put("/api/config", json={block: {key: original}})
    assert back.json()[block][key] is original


def test_tuning_change_applies_to_next_retrieval_without_restart(restore_settings) -> None:
    """Trường được đọc lúc dùng: đổi qua PUT thì lần gọi kế tiếp thấy giá trị mới."""
    from app.retrieval.retriever import _vector_weight

    folded = [{"bm25_index": "folded"}]
    client.put("/api/config", json={"retrieval": {"hybrid_folded_vector_weight": 0.1}})
    assert _vector_weight(folded) == 0.1
    client.put("/api/config", json={"retrieval": {"hybrid_folded_vector_weight": None}})
    assert _vector_weight(folded) == settings.hybrid_vector_weight
