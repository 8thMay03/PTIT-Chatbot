"""Lưu cấu hình runtime admin đổi trên UI vào Postgres để còn sau khi restart.

Bảng ``app_config_overrides`` chỉ chứa phần KHÁC giá trị `.env` lúc khởi động
(`_INITIAL_SETTINGS`): đổi một trường về đúng giá trị `.env` thì dòng bị xoá và
trường đó lại theo `.env`. Thứ tự ưu tiên khi khởi động: DB > `.env` > mặc định.

- Chỉ trường trong ``PERSISTED_FIELDS`` được ghi/đọc. Cấu hình xác thực, allowlist
  URL, DATABASE_URL, embedding... không bao giờ lấy từ DB.
- Secret (``SECRET_FIELDS``) chỉ lưu dưới dạng bản mã (app.core.config_crypto).
  Thiếu ``CONFIG_ENCRYPTION_KEY`` thì từ chối lưu, không bao giờ ghi bản rõ.
- Ghi DB lỗi thì phục hồi settings trong bộ nhớ: UI không thấy "đã lưu" cho thứ
  sẽ mất khi restart.
"""

from __future__ import annotations

import logging
from collections.abc import Generator, Iterator
from contextlib import contextmanager
from datetime import datetime, timezone

from sqlalchemy import delete, select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.core.config import (
    _INITIAL_SETTINGS,
    ConfigValidationError,
    enforce_fixed_chunks_flag,
    get_runtime_config_dict,
    reset_runtime_config,
    settings,
    update_runtime_config,
    validate_llm_url,
)
from app.core.config_crypto import SecretDecryptionError, SecretEncryptionUnavailable, decrypt_secret, encrypt_secret
from app.db.models import AppConfigOverride
from app.db.session import SessionLocal

logger = logging.getLogger(__name__)

SECRET_FIELDS = frozenset(
    {
        "openai_api_key",
        "gemini_api_key",
        "azure_openai_api_key",
        "openai_compatible_api_key",
        "reranker_api_key",
        "query_llm_api_key",
    }
)

# Các trường PUT /config đổi được (update_runtime_config), trừ embedding: model nhúng
# nạp một lần lúc khởi động và quyết định số chiều vector nên chỉ đổi qua `.env`.
PERSISTED_FIELDS = SECRET_FIELDS | frozenset(
    {
        "llm_provider",
        "llm_temperature",
        "llm_timeout",
        "llm_max_retries",
        "openai_model",
        "openai_base_url",
        "gemini_model",
        "azure_openai_endpoint",
        "azure_openai_deployment_name",
        "azure_openai_api_version",
        "openai_compatible_base_url",
        "openai_compatible_model",
        "multi_query_enabled",
        "multi_query_use_llm",
        "multi_query_count",
        "query_rewrite_use_llm",
        "query_correction_enabled",
        "query_decomposition_enabled",
        "query_decomposition_max_queries",
        "retrieval_default_top_k",
        "hybrid_vector_weight",
        "hybrid_folded_vector_weight",
        "hybrid_candidate_multiplier",
        "hybrid_rrf_k",
        "bm25_segmentation_enabled",
        "official_priority_enabled",
        "advisory_enabled",
        "reranker_enabled",
        "reranker_provider",
        "reranker_model",
        "reranker_base_url",
        "reranker_candidate_multiplier",
        "reranker_vector_weight",
        "reranker_bm25_weight",
        "reranker_lexical_weight",
        "conversation_memory_enabled",
        "conversation_memory_max_messages",
        "conversation_memory_max_chars",
        "llm_turn_deadline_seconds",
        "llm_reasoning_stream_enabled",
        "related_questions_count",
        "related_check_enabled",
        "cache_ttl_days",
        "guardrail_scope_enabled",
        "normalization_enabled",
        "follow_up_rewrite_enabled",
        "audience_priority_enabled",
        "retrieval_mode",
        "chunk_strategy",
        "fixed_chunks_enabled",
        "cache_enabled",
        "retrieval_min_vector_score",
        "retrieval_min_group_vector_score",
        "scan_detection_enabled",
        "audience_context_enabled",
        "retrieval_min_bm25_score",
        "retrieval_min_bm25_norm_score",
        "retrieval_min_bm25_folded_norm_score",
        "retrieval_min_rerank_score",
        "llm_profile_id",
        "reranker_profile_id",
        "embedding_profile_id",
        "query_llm_profile_id",
        "query_llm_provider",
        "query_llm_model",
        "query_llm_base_url",
        "query_llm_endpoint",
        "query_llm_deployment_name",
        "query_llm_api_version",
        "query_llm_reasoning_effort",
        "graph_curriculum_enabled",
        "graph_regulation_enabled",
        "graph_aggregate_enabled",
        "graph_llm_profile_id",
    }
)

# Trường do một profile LLM/reranker quyết định (app.core.model_profiles). PUT /config
# đổi trực tiếp các trường này thì cấu hình không còn khớp profile → bỏ chọn profile.
LLM_PROFILE_FIELDS = (
    "llm_provider",
    "openai_model",
    "openai_base_url",
    "openai_api_key",
    "gemini_model",
    "gemini_api_key",
    "azure_openai_api_key",
    "azure_openai_endpoint",
    "azure_openai_deployment_name",
    "azure_openai_api_version",
    "openai_compatible_base_url",
    "openai_compatible_api_key",
    "openai_compatible_model",
)
RERANKER_PROFILE_FIELDS = ("reranker_provider", "reranker_model", "reranker_base_url", "reranker_api_key")
# Trường copy từ profile LLM được chọn cho các bước xử lý truy vấn (không gồm mức suy luận).
QUERY_LLM_PROFILE_FIELDS = (
    "query_llm_provider",
    "query_llm_model",
    "query_llm_base_url",
    "query_llm_api_key",
    "query_llm_endpoint",
    "query_llm_deployment_name",
    "query_llm_api_version",
)

# URL LLM/reranker đọc từ DB vẫn phải qua allowlist hiện hành: allowlist trong `.env` có
# thể đã bị thu hẹp sau lần lưu.
_URL_FIELDS = frozenset(
    {
        "openai_base_url",
        "openai_compatible_base_url",
        "azure_openai_endpoint",
        "reranker_base_url",
        "query_llm_base_url",
        "query_llm_endpoint",
    }
)

# Dòng metadata ghi lần lưu/khôi phục gần nhất. Không phải trường Settings nên không
# nằm trong PERSISTED_FIELDS; `load_overrides` bỏ qua và `save_overrides` giữ lại.
# Cần nguồn riêng vì lần lưu chỉ xoá dòng ghi đè (trường về giá trị `.env`) không để
# lại `updated_at` trên dòng nào khác.
SAVED_AT_KEY = "__settings_saved_at__"


def get_config_store_session() -> Generator[Session, None, None]:
    """Session cho bảng cấu hình, lấy từ `SessionLocal` của module này.

    Route và lúc khởi động cùng đi qua tên này nên test chỉ cần thay
    `config_store.SessionLocal` là không chạm DB dev (tests/conftest.py).
    """
    with SessionLocal() as session:
        yield session


def _now_iso() -> str:
    """Thời điểm lưu dạng ISO 8601 có múi giờ (UTC)."""
    return datetime.now(timezone.utc).isoformat()


def _write_saved_at(session: Session, rows: dict[str, AppConfigOverride] | None = None) -> str:
    """Ghi/cập nhật dòng metadata thời điểm lưu; trả về giá trị vừa ghi."""
    stamp = _now_iso()
    if rows is None:
        rows = {row.key: row for row in session.scalars(select(AppConfigOverride))}
    row = rows.get(SAVED_AT_KEY)
    if row is None:
        session.add(AppConfigOverride(key=SAVED_AT_KEY, value=stamp))
    else:
        row.value = stamp
        row.encrypted_value = None
    return stamp


def read_saved_at(session: Session) -> datetime | None:
    """Đọc thời điểm lưu/khôi phục gần nhất; ``None`` nếu chưa từng lưu hoặc DB lỗi.

    GET /config vẫn trả cấu hình đang chạy khi bảng cấu hình không đọc được.
    """
    try:
        row = session.get(AppConfigOverride, SAVED_AT_KEY)
    except SQLAlchemyError as exc:
        logger.warning("Không đọc được thời điểm lưu cấu hình: %s", exc)
        return None
    value = row.value if row is not None else None
    if not isinstance(value, str):
        return None
    try:
        parsed = datetime.fromisoformat(value)
    except ValueError:
        return None
    return parsed if parsed.tzinfo is not None else parsed.replace(tzinfo=timezone.utc)


def save_overrides(session: Session) -> None:
    """Đồng bộ bảng với settings hiện tại: ghi trường khác `.env`, xoá trường đã về `.env`.

    Raise ``SecretEncryptionUnavailable`` (trước khi ghi gì) nếu cần lưu secret mà
    không có khoá; lỗi DB raise ``SQLAlchemyError``. Caller lo rollback.
    """
    desired: dict[str, tuple[object | None, str | None]] = {}
    for field in sorted(PERSISTED_FIELDS):
        current = getattr(settings, field)
        if current == _INITIAL_SETTINGS.get(field):
            continue
        if field in SECRET_FIELDS:
            # Mã hoá lại mỗi lần lưu: sau khi xoay khoá, mọi secret chuyển sang khoá mới.
            desired[field] = (None, encrypt_secret(current) if current is not None else None)
        else:
            desired[field] = (current, None)

    rows = {row.key: row for row in session.scalars(select(AppConfigOverride))}
    for key, row in rows.items():
        if key == SAVED_AT_KEY:
            continue
        if key not in desired:
            session.delete(row)
    for key, (value, encrypted_value) in desired.items():
        row = rows.get(key)
        if row is None:
            session.add(AppConfigOverride(key=key, value=value, encrypted_value=encrypted_value))
        elif row.value != value or row.encrypted_value != encrypted_value:
            row.value = value
            row.encrypted_value = encrypted_value
    _write_saved_at(session, rows)
    session.commit()


@contextmanager
def settings_transaction(session: Session) -> Iterator[None]:
    """Đổi settings trong khối rồi lưu DB; lỗi bất kỳ thì rollback DB và phục hồi settings.

    Khối chỉ đổi settings (và thêm thay đổi khác vào ``session``); ``save_overrides``
    chạy ở cuối và commit tất cả trong một transaction.
    """
    previous = settings.model_dump()
    try:
        yield
        save_overrides(session)
    except BaseException:
        session.rollback()
        for field, value in previous.items():
            setattr(settings, field, value)
        raise


def apply_config_update(session: Session, payload: dict) -> dict:
    """Áp payload PUT /config vào settings rồi lưu DB; lỗi thì settings giữ nguyên như trước."""
    with settings_transaction(session):
        before = {field: getattr(settings, field) for field in LLM_PROFILE_FIELDS + RERANKER_PROFILE_FIELDS}
        update_runtime_config(payload)
        if any(getattr(settings, field) != before[field] for field in LLM_PROFILE_FIELDS):
            settings.llm_profile_id = None
        if any(getattr(settings, field) != before[field] for field in RERANKER_PROFILE_FIELDS):
            settings.reranker_profile_id = None
    return get_runtime_config_dict()


def reset_config(session: Session) -> dict:
    """Xoá mọi override trong DB rồi đưa settings về `.env`. DB lỗi thì không reset gì.

    Dòng metadata vẫn được ghi lại để "Lần lưu gần nhất" phản ánh lần khôi phục này.
    """
    try:
        session.execute(delete(AppConfigOverride))
        _write_saved_at(session, {})
        session.commit()
    except SQLAlchemyError:
        session.rollback()
        raise
    return reset_runtime_config()


def load_overrides(session: Session) -> list[str]:
    """Áp các override trong DB lên settings; trả về danh sách trường đã áp.

    Dòng không dùng được (trường ngoài whitelist, secret không giải mã được, URL
    ngoài allowlist) bị bỏ qua kèm cảnh báo; trường đó giữ giá trị `.env`.
    """
    applied: list[str] = []
    for row in session.scalars(select(AppConfigOverride)):
        key = row.key
        if key == SAVED_AT_KEY:
            # Metadata của UI, không phải override cấu hình.
            continue
        if key not in PERSISTED_FIELDS:
            logger.warning("Bỏ qua cấu hình '%s' trong DB: trường không được phép lưu.", key)
            continue
        if key in SECRET_FIELDS:
            if row.encrypted_value is None:
                value = None
            else:
                try:
                    value = decrypt_secret(row.encrypted_value)
                except (SecretDecryptionError, SecretEncryptionUnavailable) as exc:
                    logger.warning("Bỏ qua secret '%s' trong DB: %s Dùng giá trị trong .env.", key, exc)
                    continue
        else:
            value = row.value
        if key in _URL_FIELDS:
            try:
                validate_llm_url(value)
            except ConfigValidationError as exc:
                logger.warning("Bỏ qua cấu hình '%s' trong DB: %s", key, exc)
                continue
        setattr(settings, key, value)
        applied.append(key)
    return applied


def load_persisted_config() -> None:
    """Gọi lúc khởi động. DB chưa sẵn sàng thì chạy tiếp bằng cấu hình `.env`."""
    try:
        with SessionLocal() as session:
            applied = load_overrides(session)
    except SQLAlchemyError as exc:
        logger.warning("Không đọc được cấu hình đã lưu trong DB, dùng .env: %s", exc)
        applied = []
    if enforce_fixed_chunks_flag():
        logger.warning(
            "CHUNK_STRATEGY = fixed nhưng FIXED_CHUNKS_ENABLED đang tắt: dùng legal. "
            "Bật FIXED_CHUNKS_ENABLED và đồng bộ bộ đoạn cố định nếu cần đo bộ fixed."
        )
    if applied:
        # Chỉ ghi tên trường, không ghi giá trị (có thể là API key).
        logger.info("Đã áp %d cấu hình đã lưu từ DB: %s", len(applied), ", ".join(sorted(applied)))
