import json
import io
import logging
import re
import secrets
import time
import unicodedata
import zipfile
from collections.abc import AsyncIterator, Callable, Iterator
from concurrent.futures import Future, ThreadPoolExecutor
from concurrent.futures import TimeoutError as FutureTimeoutError
from contextlib import aclosing
from dataclasses import dataclass, field
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any, Literal
from urllib.parse import quote

import anyio
from anyio.lowlevel import RunVar
from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, Request, Response, UploadFile
from fastapi.responses import FileResponse, StreamingResponse
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from starlette.types import Receive, Scope, Send
from sqlalchemy.orm import Session

from app.api.schemas import (
    ActivateModelProfileRequest,
    SelectGraphLLMRequest,
    SelectQueryLLMRequest,
    AdminLoginRequest,
    AdminSessionResponse,
    AuthSessionResponse,
    AuthUser,
    BulkDeleteResponse,
    BulkDocumentsRequest,
    BulkDownloadRequest,
    BulkEmbedRequest,
    BulkEmbedResponse,
    BulkParseRequest,
    BulkParseResponse,
    ChatRequest,
    ChatResponse,
    ChunkAllResponse,
    ChunkItem,
    ConfigPersistenceInfo,
    ConversationDetail,
    ConversationItem,
    ConversationListResponse,
    ConversationMessage,
    ConversationMessageError,
    CreateModelProfileRequest,
    DatasetCreateRequest,
    DatasetDeleteResponse,
    DatasetItem,
    DatasetListResponse,
    DatasetParseResponse,
    DatasetUpdateRequest,
    DocumentChunksResponse,
    DocumentDeleteResponse,
    DocumentDetail,
    DocumentItem,
    DocumentListResponse,
    DocumentMarkdown,
    EmbeddingStatusResponse,
    EmbedJobResult,
    GraphJobResult,
    FullConfigResponse,
    IngestResponse,
    ListProviderModelsRequest,
    ListProviderModelsResponse,
    ModelRegistryResponse,
    MoveDocumentsRequest,
    MoveDocumentsResponse,
    ParseJobItem,
    ParseJobListResponse,
    RenameConversationRequest,
    RetrievalTestRequest,
    TestLLMRequest,
    TestLLMResponse,
    TestModelProfileLLMRequest,
    TestModelProfileEmbeddingRequest,
    TestModelProfileRerankerRequest,
    UpdateConfigRequest,
    UpdateMarkdownRequest,
    UpdateModelProfileRequest,
)
from app.core import auth, model_profiles, provider_models, rate_limit, user_auth
from app.core.auth import require_admin
from app.core.config import (
    PROJECT_ROOT,
    ConfigValidationError,
    get_runtime_config_dict,
    settings,
    validate_llm_url,
)
from app.core.config_crypto import SecretEncryptionUnavailable, is_secret_encryption_configured
from app.core.config_store import (
    apply_config_update,
    get_config_store_session,
    read_saved_at,
    reset_config as reset_stored_config,
)
from app.db import check_db_health, get_session, get_session_factory
from app.db.models import Document, Feedback, Message, User
from app.db.repositories import (
    DatasetConflict,
    DatasetNotFound,
    DEFAULT_CHUNK_STRATEGY,
    add_message,
    add_message_sources,
    count_stale_chunks_by_document,
    create_dataset,
    delete_conversation,
    delete_conversations_for_owner,
    delete_dataset_records,
    embedding_coverage,
    ensure_conversation,
    get_conversation,
    get_conversation_messages,
    get_document_citation_info,
    get_cache_epochs,
    get_dataset_with_stats,
    get_document_chunks,
    get_document_full_text,
    get_document_preview_text,
    get_document_with_chunk_count,
    get_enabled_dataset_ids,
    get_owned_conversation,
    get_recent_conversation_history,
    list_conversations,
    list_datasets_with_stats,
    list_documents,
    rename_conversation,
    serialize_document,
    serialize_markdown,
    update_dataset,
    update_message_metadata,
)
from app.embeddings import (
    EmbeddingAPIError,
    EmbeddingUnavailableError,
    OpenAIEmbeddingModel,
    embedding_runtime,
)
from app.embeddings.api_clients import (
    API_PROVIDERS,
    KEY_REQUIRED_PROVIDERS,
    PROVIDER_LABELS,
    QUERY_TIMEOUT_SECONDS,
    EmbeddingAPIConfig,
    embed_texts,
)
from app.api.routes_quyen import PUBLIC_ROUTES as QUYEN_PUBLIC_ROUTES
from app.api.routes_quyen import admin_user_id
from app.cache import answer_cache
from app.generation.answer_control import (
    build_advisory,
    classify_answer,
    eligible_related_chunks,
    generate_related_questions,
    pick_related_chunks_with_ranks,
)
from app.generation.citations import public_citations
from app.generation.llm import (
    _normalize_answer_citations,
    stream_answer_deltas_with_llm,
)
from app.generation.rag_chain import ANSWERED, ERROR, NO_CONTEXT, OUT_OF_SCOPE, UserContext, rag_chain
from app.generation.refusal import is_refusal
from app.generation.retrieval_trace import iter_retrieval_test, run_retrieval_test
from app.graph.sync import warm_up_in_background as warm_up_graph
from app.guardrails import filter_safe_history, refusal_answer
from app.ingestion import ingestion_pipeline
from app.suggestions.answering import answer_once, no_context_answer_for, sources_with_document_info
from app.suggestions.store import load_pool_chunks, row_related_pool, row_sources
from app.suggestions.verifier import check_related, find_served_answer, related_history
from app.ingestion.jobs import ParseJob, ParseJobConflict, parse_jobs
from app.ingestion.pipeline import DatasetConflict as PipelineDatasetConflict
from app.ingestion.pipeline import DatasetNotFound as PipelineDatasetNotFound
from app.ingestion.pipeline import DocumentStateError
from app.ingestion.uploads import (
    PREVIEW_CHAR_LIMIT,
    DocumentUploadError,
    read_preview,
    resolve_source_path,
)
from app.llm import CONTENT_DELTA, REASONING_DELTA, LLMBudget, LLMStreamError, StreamDelta, describe_error
from app.llm.factory import create_llm_provider_from_config
from app.parsers import (
    DocumentParseError,
    read_document_text,
    registry,
    resolve_parser_name,
)
from app.retrieval.bm25 import invalidate_bm25_cache
from app.retrieval.reranker import (
    API_RERANK_PROVIDERS,
    BASE_URL_RERANK_PROVIDERS,
    KEY_REQUIRED_RERANK_PROVIDERS,
    RERANK_PROVIDER_LABELS,
    RerankAPIError,
    call_rerank_api,
)

logger = logging.getLogger(__name__)
router = APIRouter()

# Route API công khai (prefix /api) theo plan FE-06. Route mới mặc định KHÔNG
# được thêm vào đây: phải gắn require_admin hoặc thêm vào danh sách này một cách
# có chủ đích; test quét app.routes (test_admin_auth) bảo đảm điều đó.
PUBLIC_API_ROUTES: frozenset[tuple[str, str]] = frozenset(
    {
        ("GET", "/api/health"),
        ("POST", "/api/chat"),
        ("POST", "/api/chat/stream"),
        ("GET", "/api/conversations"),
        ("DELETE", "/api/conversations"),
        ("GET", "/api/conversations/{conversation_id}"),
        ("PATCH", "/api/conversations/{conversation_id}"),
        ("DELETE", "/api/conversations/{conversation_id}"),
        ("POST", "/api/admin/login"),
        ("POST", "/api/admin/logout"),
        ("GET", "/api/admin/session"),
        ("POST", "/api/auth/logout"),
        ("GET", "/api/auth/me"),
    }
) | QUYEN_PUBLIC_ROUTES


@router.get("/health")
def health() -> dict[str, Any]:
    # Luôn HTTP 200 khi DB ổn (healthcheck docker chỉ xét mã HTTP). Route công khai nên
    # chỉ trả trạng thái embedding, không trả lý do lỗi (admin xem ở /model-profiles).
    db_health = check_db_health()
    embedding_state = embedding_runtime.status()["state"]
    is_ok = db_health.get("status") == "ok" and embedding_state == "ready"
    return {
        "status": "ok" if is_ok else "degraded",
        "database": db_health.get("database", "unknown"),
        "database_type": db_health.get("dialect", "unknown"),
        "embedding": embedding_state,
    }


# Mô hình nhúng chưa cấu hình hoặc lỗi (BE-13): chat công khai chỉ báo chung chung,
# route admin kèm lý do (không chứa chuỗi lỗi thô của SDK).
CHAT_EMBEDDING_UNAVAILABLE_DETAIL = (
    "Chatbot chưa sẵn sàng: mô hình nhúng (embedding) chưa được cấu hình hoặc đang lỗi. "
    "Vui lòng liên hệ quản trị viên."
)


def _embedding_unavailable(exc: EmbeddingUnavailableError) -> HTTPException:
    return HTTPException(status_code=503, detail=f"Mô hình nhúng chưa sẵn sàng: {exc.reason}")


# ==========================================
# Phiên quản trị (FE-06)
# ==========================================
ADMIN_NOT_CONFIGURED_DETAIL = "Chưa cấu hình ADMIN_EMAIL và ADMIN_PASSWORD."
USER_LOGIN_FAILED_DETAIL = "Email hoặc mật khẩu không đúng."
USER_THROTTLED_DETAIL = "Quá nhiều lần thử. Vui lòng thử lại sau ít phút."


def _admin_sign_in(request: Request, response: Response, email: str, password: str) -> float:
    """Kiểm email + mật khẩu admin, gắn cookie ptit_admin; trả thời điểm hết hạn.

    Chặn dò theo IP (``admin_login_limiter``); email không phải admin cũng tính là sai.
    """
    if auth.is_login_throttled(request):
        raise HTTPException(status_code=429, detail=USER_THROTTLED_DETAIL)
    # Mật khẩu admin so sánh hằng thời gian (rất nhanh); băm giả để thời gian phản hồi
    # giống đăng nhập người dùng, không dò được email admin qua thời gian.
    user_auth.burn_password_check(password)
    if not (auth.is_admin_email(email) and auth.verify_admin_password(password)):
        auth.register_failed_login(request)
        raise HTTPException(status_code=401, detail=USER_LOGIN_FAILED_DETAIL)
    auth.register_successful_login(request)
    token, expires_at = auth.issue_admin_session()
    auth.issue_admin_cookie(response, token)
    return expires_at


@router.post("/admin/login", response_model=AdminSessionResponse)
def admin_login(
    payload: AdminLoginRequest,
    request: Request,
    response: Response,
) -> AdminSessionResponse:
    """Đăng nhập quản trị bằng ADMIN_EMAIL / ADMIN_PASSWORD, cấp cookie ptit_admin."""
    if not auth.is_admin_configured():
        raise HTTPException(status_code=503, detail=ADMIN_NOT_CONFIGURED_DETAIL)
    expires_at = _admin_sign_in(request, response, payload.email, payload.password)
    return AdminSessionResponse(
        authenticated=True,
        expires_at=auth.iso_expires_at(expires_at),
        configured=True,
    )


@router.post("/admin/logout", response_model=AdminSessionResponse)
def admin_logout(response: Response) -> AdminSessionResponse:
    # Server không lưu phiên; đăng xuất chỉ xoá cookie và luôn thành công.
    auth.clear_admin_cookie(response)
    return AdminSessionResponse(authenticated=False, configured=auth.is_admin_configured())


@router.get("/admin/session", response_model=AdminSessionResponse)
def get_admin_session(request: Request) -> AdminSessionResponse:
    """Route công khai: trả trạng thái phiên, không bao giờ 401."""
    expires_at = auth.verify_admin_token(request.cookies.get(auth.ADMIN_COOKIE_NAME))
    return AdminSessionResponse(
        authenticated=expires_at is not None and auth.is_admin_configured(),
        expires_at=auth.iso_expires_at(expires_at) if expires_at is not None else None,
        configured=auth.is_admin_configured(),
    )


# ==========================================
# Phiên sinh viên
# ==========================================
def _auth_session_payload(user=None) -> AuthSessionResponse:
    return AuthSessionResponse(
        authenticated=user is not None,
        user=(
            AuthUser(
                id=user.id,
                email=user.email,
                full_name=user.full_name,
                student_code=user.student_code,
                cohort=user.cohort,
                major=user.major,
                role=user.role,
                created_at=user.created_at,
            )
            if user is not None
            else None
        ),
    )


@router.post("/auth/logout", response_model=AuthSessionResponse)
def logout_user(response: Response) -> AuthSessionResponse:
    # Không lưu phiên phía server: xoá cookie và luôn thành công.
    user_auth.clear_user_cookie(response)
    return _auth_session_payload(None)


@router.get("/auth/me", response_model=AuthSessionResponse)
def get_current_user(
    http_request: Request,
    session: Session = Depends(get_session),
) -> AuthSessionResponse:
    """Route công khai: cookie sai/hết hạn/user đã xoá đều là chưa đăng nhập, không 401."""
    return _auth_session_payload(user_auth.resolve_user(http_request, session))


@router.get("/config", response_model=FullConfigResponse, dependencies=[Depends(require_admin)])
def get_config(session: Session = Depends(get_config_store_session)) -> FullConfigResponse:
    return _config_response(get_runtime_config_dict(), read_saved_at(session))


def _config_response(data: dict, updated_at: datetime | None = None) -> FullConfigResponse:
    return FullConfigResponse(
        **data,
        persistence=ConfigPersistenceInfo(secret_encryption_enabled=is_secret_encryption_configured()),
        updated_at=updated_at,
    )


@router.put("/config", response_model=FullConfigResponse, dependencies=[Depends(require_admin)])
def update_config(
    request: UpdateConfigRequest,
    session: Session = Depends(get_config_store_session),
) -> FullConfigResponse:
    """Áp và lưu cấu hình vào DB; mọi lỗi đều để cấu hình đang chạy như trước request."""
    payload = request.model_dump(exclude_unset=True)
    try:
        updated = apply_config_update(session, payload)
    except (ConfigValidationError, SecretEncryptionUnavailable) as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except SQLAlchemyError as exc:
        logger.exception("Không lưu được cấu hình vào DB")
        raise HTTPException(
            status_code=503,
            detail="Không lưu được cấu hình vào cơ sở dữ liệu; cấu hình chưa thay đổi.",
        ) from exc
    _clear_answer_cache_after_config_change(session)
    warm_up_graph()
    return _config_response(updated, read_saved_at(session))


def _clear_answer_cache_after_config_change(session: Session) -> None:
    """Mục 2.7.1: mỗi lần đổi cấu hình, xóa toàn bộ bộ nhớ đệm để số đo không lẫn cấu hình trước."""
    from app.cache import answer_cache

    try:
        answer_cache.clear_all(session)
        session.commit()
    except SQLAlchemyError:
        session.rollback()
        logger.exception("Không xóa được bộ nhớ đệm sau khi đổi cấu hình")


@router.post("/config/reset", response_model=FullConfigResponse, dependencies=[Depends(require_admin)])
def reset_config(session: Session = Depends(get_config_store_session)) -> FullConfigResponse:
    try:
        reset_data = reset_stored_config(session)
    except SQLAlchemyError as exc:
        logger.exception("Không xoá được cấu hình đã lưu trong DB")
        raise HTTPException(
            status_code=503,
            detail="Không xoá được cấu hình đã lưu trong cơ sở dữ liệu; cấu hình chưa thay đổi.",
        ) from exc
    # Khôi phục mặc định cũng có thể đổi cờ (ví dụ cờ đồ thị) nên câu đã lưu không còn dùng được.
    _clear_answer_cache_after_config_change(session)
    return _config_response(reset_data, read_saved_at(session))


@router.post("/config/test-llm", response_model=TestLLMResponse, dependencies=[Depends(require_admin)])
def test_llm(request: TestLLMRequest) -> TestLLMResponse:
    _validate_test_llm_urls(request)
    return _run_llm_test(request, request.api_key)


def _validate_test_llm_urls(request: TestLLMRequest) -> None:
    # Kiểm URL trước khi tạo provider: request ngoài allowlist bị từ chối, key
    # đang lưu không bao giờ được gửi tới host lạ.
    try:
        validate_llm_url(request.base_url)
        validate_llm_url(request.endpoint)
    except ConfigValidationError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


def _run_llm_test(request: TestLLMRequest, api_key: str | None) -> TestLLMResponse:
    start_time = time.perf_counter()
    try:
        provider_instance = create_llm_provider_from_config(
            provider=request.provider,
            model=request.model,
            api_key=api_key,
            base_url=request.base_url,
            endpoint=request.endpoint,
            deployment_name=request.deployment_name,
            api_version=request.api_version,
            timeout=15.0,
        )
        if not provider_instance.is_configured():
            return TestLLMResponse(
                success=False,
                message=f"Provider '{request.provider}' chưa được cấu hình API Key hoặc Endpoint.",
            )

        prompt_messages = [
            {"role": "system", "content": "You are a test assistant."},
            {"role": "user", "content": "Reply with 'OK PTIT' in 3 words or less."},
        ]
        output = provider_instance.generate(prompt_messages, max_tokens=15, temperature=0.0)
        latency_ms = round((time.perf_counter() - start_time) * 1000, 1)
        return TestLLMResponse(
            success=True,
            message=f"Kết nối thành công tới {request.provider} ({request.model or 'mặc định'}).",
            latency_ms=latency_ms,
            sample_output=output.strip(),
        )
    except Exception as exc:
        latency_ms = round((time.perf_counter() - start_time) * 1000, 1)
        return TestLLMResponse(
            success=False,
            message=f"Lỗi khi kết nối tới {request.provider}: {str(exc)}",
            latency_ms=latency_ms,
        )



# ==========================================
# Kho mô hình (model-registry)
# ==========================================
def _registry_response(session: Session) -> ModelRegistryResponse:
    return ModelRegistryResponse(**model_profiles.registry_state(session))


def _run_registry_write(session: Session, action) -> ModelRegistryResponse:
    """Chạy thao tác ghi kho mô hình và đổi lỗi sang HTTP; lỗi thì DB/settings như trước."""
    try:
        action()
    except model_profiles.ProfileNotFound as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except model_profiles.ProfileConflict as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except (ConfigValidationError, SecretEncryptionUnavailable) as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except SQLAlchemyError as exc:
        logger.exception("Không lưu được kho mô hình vào DB")
        raise HTTPException(
            status_code=503,
            detail="Không lưu được cấu hình mô hình vào cơ sở dữ liệu; chưa có gì thay đổi.",
        ) from exc
    return _registry_response(session)


@router.get("/model-profiles", response_model=ModelRegistryResponse, dependencies=[Depends(require_admin)])
def list_model_profiles(session: Session = Depends(get_config_store_session)) -> ModelRegistryResponse:
    return _registry_response(session)


@router.post(
    "/model-profiles",
    response_model=ModelRegistryResponse,
    status_code=201,
    dependencies=[Depends(require_admin)],
)
def create_model_profile(
    request: CreateModelProfileRequest,
    session: Session = Depends(get_config_store_session),
) -> ModelRegistryResponse:
    data = request.model_dump(exclude={"kind"})
    return _run_registry_write(session, lambda: model_profiles.create_profile(session, request.kind, data))


@router.post(
    "/model-profiles/activate",
    response_model=ModelRegistryResponse,
    dependencies=[Depends(require_admin)],
)
def activate_model_profile(
    request: ActivateModelProfileRequest,
    session: Session = Depends(get_config_store_session),
) -> ModelRegistryResponse:
    return _run_registry_write(
        session, lambda: model_profiles.activate_profile(session, request.kind, request.profile_id)
    )


@router.post(
    "/model-profiles/query-llm",
    response_model=ModelRegistryResponse,
    dependencies=[Depends(require_admin)],
)
def select_query_llm_profile(
    request: SelectQueryLLMRequest,
    session: Session = Depends(get_config_store_session),
) -> ModelRegistryResponse:
    return _run_registry_write(
        session,
        lambda: model_profiles.select_query_llm(session, request.profile_id, request.reasoning_effort),
    )


@router.post(
    "/model-profiles/graph-llm",
    response_model=ModelRegistryResponse,
    dependencies=[Depends(require_admin)],
)
def select_graph_llm_profile(
    request: SelectGraphLLMRequest,
    session: Session = Depends(get_config_store_session),
) -> ModelRegistryResponse:
    return _run_registry_write(session, lambda: model_profiles.select_graph_llm(session, request.profile_id))


@router.post(
    "/model-profiles/test-llm",
    response_model=TestLLMResponse,
    dependencies=[Depends(require_admin)],
)
def test_model_profile_llm(
    request: TestModelProfileLLMRequest,
    session: Session = Depends(get_config_store_session),
) -> TestLLMResponse:
    _validate_test_llm_urls(request)
    try:
        api_key = model_profiles.resolve_llm_test_key(
            session, request.provider, request.profile_id, request.api_key
        )
    except model_profiles.ProfileNotFound as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ConfigValidationError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return _run_llm_test(request, api_key)


# Truy vấn mẫu cho "Kiểm tra kết nối" reranker: đoạn đầu liên quan, đoạn sau không.
_RERANKER_TEST_QUERY = "Học phí một tín chỉ là bao nhiêu?"
_RERANKER_TEST_DOCUMENTS = (
    "Học phí được tính theo số tín chỉ sinh viên đăng ký trong học kỳ.",
    "Thư viện mở cửa từ 7 giờ sáng đến 9 giờ tối các ngày trong tuần.",
)
_RERANKER_TEST_HINTS = {
    401: " Kiểm tra API key.",
    403: " Kiểm tra API key.",
    404: " Kiểm tra tên mô hình và Base URL (nhập tới trước /rerank).",
    429: " Dịch vụ đang giới hạn tần suất; thử lại sau.",
}


@router.post(
    "/model-profiles/test-reranker",
    response_model=TestLLMResponse,
    dependencies=[Depends(require_admin)],
)
def test_model_profile_reranker(
    request: TestModelProfileRerankerRequest,
    session: Session = Depends(get_config_store_session),
) -> TestLLMResponse:
    """Gửi một truy vấn mẫu với hai đoạn tới dịch vụ rerank; không lưu gì."""
    provider = request.provider
    if provider not in API_RERANK_PROVIDERS:
        raise HTTPException(status_code=422, detail="Chỉ kiểm tra kết nối được cho reranker gọi qua API.")
    label = RERANK_PROVIDER_LABELS[provider]
    # Hãng có URL cố định: bỏ Base URL client gửi để khoá không đi tới host khác.
    base_url = (request.base_url or "").strip() if provider in BASE_URL_RERANK_PROVIDERS else None
    model = (request.model or "").strip()
    if provider in BASE_URL_RERANK_PROVIDERS and not base_url:
        raise HTTPException(status_code=422, detail="Thiếu Base URL.")
    if not model:
        raise HTTPException(status_code=422, detail="Thiếu tên mô hình.")
    try:
        # Kiểm URL trước khi lấy khoá: khoá đã lưu không bao giờ bị gửi tới host lạ.
        validate_llm_url(base_url)
        api_key = model_profiles.resolve_reranker_test_key(session, provider, request.profile_id, request.api_key)
    except model_profiles.ProfileNotFound as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ConfigValidationError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    if not api_key and provider in KEY_REQUIRED_RERANK_PROVIDERS:
        raise HTTPException(status_code=422, detail="Nhập API key.")

    start_time = time.perf_counter()
    try:
        ranked = call_rerank_api(
            provider=provider,
            base_url=base_url,
            model=model,
            api_key=api_key,
            query=_RERANKER_TEST_QUERY,
            documents=list(_RERANKER_TEST_DOCUMENTS),
            top_n=len(_RERANKER_TEST_DOCUMENTS),
        )
    except RerankAPIError as exc:
        if provider == "qwen" and exc.status_code == 404:
            hint = " Kiểm tra tên mô hình và Base URL (nhập tới /api/v1, đúng vùng của API key)."
        else:
            hint = _RERANKER_TEST_HINTS.get(exc.status_code, "")
        return TestLLMResponse(
            success=False,
            message=f"Lỗi khi kết nối tới {label}: {exc.reason}.{hint}",
            latency_ms=round((time.perf_counter() - start_time) * 1000, 1),
        )
    latency_ms = round((time.perf_counter() - start_time) * 1000, 1)
    scores = ", ".join(f"#{index + 1}: {score:.3f}" for index, score in sorted(ranked, key=lambda item: -item[1]))
    return TestLLMResponse(
        success=True,
        message=f"Kết nối thành công tới {label} ({model}).",
        latency_ms=latency_ms,
        sample_output=f"Điểm liên quan {scores}",
    )


# Câu mẫu cho "Kiểm tra kết nối" embedding (nhúng như một câu hỏi).
_EMBEDDING_TEST_TEXT = "Học phí một tín chỉ là bao nhiêu?"
_EMBEDDING_TEST_PROVIDERS = ("openai", "ollama", *API_PROVIDERS)
_EMBEDDING_TEST_LABELS = {"openai": "OpenAI", "ollama": "Ollama", **PROVIDER_LABELS}
_EMBEDDING_TEST_HINTS = {
    401: " Kiểm tra API key.",
    403: " Kiểm tra API key.",
    404: " Kiểm tra tên mô hình và Base URL (nhập tới trước /embeddings).",
    429: " Dịch vụ đang giới hạn tần suất; thử lại sau.",
}


def _embed_test_sample(provider: str, model: str, api_key: str | None, base_url: str | None, dimension: int | None):
    """Nhúng câu mẫu; trả về (vector, None) hoặc (None, thông báo lỗi an toàn)."""
    label = f"{_EMBEDDING_TEST_LABELS[provider]} ({model})"
    try:
        if provider == "openai":
            openai_model = OpenAIEmbeddingModel(model, api_key, dimensions=dimension)
            openai_model.client = openai_model.client.with_options(timeout=QUERY_TIMEOUT_SECONDS, max_retries=0)
            vectors = openai_model.embed_query([_EMBEDDING_TEST_TEXT])
        else:
            # Ollama nhúng qua `/embeddings` chuẩn OpenAI, như embedder đang chạy (app.core.model_profiles).
            api_provider = "openai_compatible" if provider == "ollama" else provider
            config = EmbeddingAPIConfig(api_provider, model, api_key, base_url, dimension)
            vectors = embed_texts(config, [_EMBEDDING_TEST_TEXT], input_type="query")
    except EmbeddingAPIError as exc:
        return None, f"{exc.reason}{_EMBEDDING_TEST_HINTS.get(exc.status_code, '')}"
    except EmbeddingUnavailableError as exc:
        return None, exc.reason
    except Exception as exc:
        # Lỗi SDK OpenAI: chỉ dùng tên lớp và mã HTTP, chuỗi lỗi thô có thể chứa một phần khoá.
        status_code = getattr(exc, "status_code", None)
        detail = f"HTTP {status_code}" if isinstance(status_code, int) else type(exc).__name__
        hint = _EMBEDDING_TEST_HINTS.get(status_code, "")
        return None, f"Lỗi khi gọi embedding {label}: {detail}.{hint}"
    if not vectors or not vectors[0]:
        return None, f"Lỗi khi gọi embedding {label}: response sai định dạng."
    return vectors[0], None


@router.post(
    "/model-profiles/test-embedding",
    response_model=TestLLMResponse,
    dependencies=[Depends(require_admin)],
)
def test_model_profile_embedding(
    request: TestModelProfileEmbeddingRequest,
    session: Session = Depends(get_config_store_session),
) -> TestLLMResponse:
    """Nhúng một câu mẫu bằng mô hình qua API và báo số chiều nhận được; không lưu gì."""
    provider = request.provider.strip().lower()
    if provider not in _EMBEDDING_TEST_PROVIDERS:
        raise HTTPException(status_code=422, detail="Chỉ kiểm tra kết nối được cho mô hình nhúng qua API.")
    model = (request.model or "").strip()
    if not model:
        raise HTTPException(status_code=422, detail="Thiếu tên mô hình.")
    if provider == "ollama":
        # Hồ sơ Ollama không có Base URL: luôn gọi máy chủ OLLAMA_BASE_URL của backend.
        base_url = settings.ollama_base_url
    else:
        base_url = (request.base_url or "").strip() or None if provider == "openai_compatible" else None
    if provider == "openai_compatible" and not base_url:
        raise HTTPException(status_code=422, detail="Thiếu Base URL.")
    try:
        # Kiểm URL trước khi lấy khoá: khoá đã lưu không bao giờ bị gửi tới host lạ.
        validate_llm_url(base_url)
        api_key = model_profiles.resolve_embedding_test_key(session, provider, request.profile_id, request.api_key)
    except model_profiles.ProfileNotFound as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ConfigValidationError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    if not api_key and (provider in KEY_REQUIRED_PROVIDERS or provider == "openai"):
        raise HTTPException(status_code=422, detail="Thiếu API key.")

    start_time = time.perf_counter()
    vector, error = _embed_test_sample(provider, model, api_key, base_url, request.dimension)
    latency_ms = round((time.perf_counter() - start_time) * 1000, 1)
    if vector is None:
        return TestLLMResponse(success=False, message=error, latency_ms=latency_ms)

    size = len(vector)
    vector_dim = settings.vector_dim
    label = f"{_EMBEDDING_TEST_LABELS[provider]} ({model})"
    if request.dimension and size != request.dimension:
        return TestLLMResponse(
            success=False,
            message=(
                f"Kết nối được tới {label} nhưng dịch vụ trả vector {size} chiều, "
                f"khác số chiều đã nhập ({request.dimension})."
            ),
            latency_ms=latency_ms,
        )
    if size > vector_dim:
        return TestLLMResponse(
            success=False,
            message=f"Kết nối được tới {label} nhưng vector có {size} chiều, nhiều hơn VECTOR_DIM={vector_dim}.",
            latency_ms=latency_ms,
        )
    padding = f"; được đệm 0 tới VECTOR_DIM={vector_dim} khi lưu" if size < vector_dim else ""
    return TestLLMResponse(
        success=True,
        message=f"Kết nối thành công tới {label}.",
        latency_ms=latency_ms,
        sample_output=f"Vector {size} chiều{padding}.",
    )


@router.post(
    "/model-profiles/list-models",
    response_model=ListProviderModelsResponse,
    dependencies=[Depends(require_admin)],
)
def list_provider_models(
    request: ListProviderModelsRequest,
    session: Session = Depends(get_config_store_session),
) -> ListProviderModelsResponse:
    """Hỏi nhà cung cấp danh sách mô hình khả dụng cho hộp thoại thêm/sửa; không lưu gì."""
    kind, provider = request.kind, request.provider.strip().lower()
    if not provider_models.is_supported(kind, provider):
        raise HTTPException(status_code=422, detail="Nhà cung cấp này không hỗ trợ lấy danh sách mô hình.")
    mode = provider_models.base_url_mode(kind, provider)
    # Hãng có URL cố định: bỏ Base URL client gửi để khoá không đi tới host khác.
    base_url = (request.base_url or "").strip() or None if mode else None
    if mode == "required" and not base_url:
        raise HTTPException(status_code=422, detail="Nhập Base URL trước.")
    try:
        # Kiểm URL trước khi lấy khoá: khoá đã lưu không bao giờ bị gửi tới host lạ.
        validate_llm_url(base_url)
        api_key = model_profiles.resolve_list_models_key(session, kind, provider, request.profile_id, request.api_key)
    except model_profiles.ProfileNotFound as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ConfigValidationError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    try:
        models = provider_models.list_models(kind, provider, api_key=api_key, base_url=base_url)
    except provider_models.ModelListError as exc:
        return ListProviderModelsResponse(success=False, message=provider_models.error_message(exc))
    if not models:
        return ListProviderModelsResponse(success=True, message="Máy chủ không trả về mô hình phù hợp nào.")
    return ListProviderModelsResponse(success=True, models=models)


@router.put(
    "/model-profiles/{profile_id}",
    response_model=ModelRegistryResponse,
    dependencies=[Depends(require_admin)],
)
def update_model_profile(
    profile_id: str,
    request: UpdateModelProfileRequest,
    session: Session = Depends(get_config_store_session),
) -> ModelRegistryResponse:
    data = request.model_dump()
    return _run_registry_write(session, lambda: model_profiles.update_profile(session, profile_id, data))


@router.delete(
    "/model-profiles/{profile_id}",
    response_model=ModelRegistryResponse,
    dependencies=[Depends(require_admin)],
)
def delete_model_profile(
    profile_id: str,
    session: Session = Depends(get_config_store_session),
) -> ModelRegistryResponse:
    return _run_registry_write(session, lambda: model_profiles.delete_profile(session, profile_id))


@router.post("/retrieval/test", dependencies=[Depends(require_admin)])
def test_retrieval(
    request: RetrievalTestRequest,
    session_factory: Callable[[], Session] = Depends(get_session_factory),
) -> dict:
    if not request.query.strip():
        raise HTTPException(status_code=400, detail="Query must not be empty.")
    try:
        return run_retrieval_test(
            request.query,
            chain=rag_chain,
            pipeline=request.pipeline,
            top_k=request.top_k or settings.retrieval_default_top_k,
            dataset_ids=request.dataset_ids,
            generate=request.generate_answer,
            no_context_for=lambda retrieval_debug: _no_context_answer_for(session_factory, retrieval_debug),
        )
    except EmbeddingUnavailableError as exc:
        raise _embedding_unavailable(exc) from exc


RETRIEVAL_TEST_STREAM_ERROR_DETAIL = "Chạy thử bị lỗi ({error}). Xem log máy chủ để biết chi tiết."


@router.post("/retrieval/test/stream", dependencies=[Depends(require_admin)])
def test_retrieval_stream(
    request: RetrievalTestRequest,
    session_factory: Callable[[], Session] = Depends(get_session_factory),
) -> StreamingResponse:
    """Như ``/retrieval/test`` nhưng phát NDJSON từng bước ngay khi xong để màn Thử câu hỏi hiện dần.

    Event: ``step`` (``step``, ``elapsed_ms``, ``detail``) theo thứ tự pipeline, kết thúc bằng
    ``result`` (cùng dữ liệu với ``/retrieval/test``) hoặc ``error`` (``detail``).
    """
    if not request.query.strip():
        raise HTTPException(status_code=400, detail="Query must not be empty.")
    # Lỗi mô hình nhúng báo bằng mã 503 trước khi stream, như route không stream.
    try:
        embedding_runtime.get()
    except EmbeddingUnavailableError as exc:
        raise _embedding_unavailable(exc) from exc
    events = iter_retrieval_test(
        request.query,
        chain=rag_chain,
        pipeline=request.pipeline,
        top_k=request.top_k or settings.retrieval_default_top_k,
        dataset_ids=request.dataset_ids,
        generate=request.generate_answer,
        no_context_for=lambda retrieval_debug: _no_context_answer_for(session_factory, retrieval_debug),
    )

    async def event_stream() -> AsyncIterator[str]:
        try:
            while True:
                event = await anyio.to_thread.run_sync(next, events, None)
                if event is None:
                    break
                yield _ndjson(event)
        except EmbeddingUnavailableError as exc:
            yield _ndjson({"type": "error", "detail": _embedding_unavailable(exc).detail})
        except Exception as exc:
            logger.error("retrieval test stream failed", exc_info=exc)
            yield _ndjson({"type": "error", "detail": RETRIEVAL_TEST_STREAM_ERROR_DETAIL.format(error=type(exc).__name__)})

    return StreamingResponse(
        event_stream(),
        media_type="application/x-ndjson",
        headers={"X-Accel-Buffering": "no", "Cache-Control": "no-cache"},
    )


@router.post("/ingest", response_model=IngestResponse, dependencies=[Depends(require_admin)])
def ingest() -> IngestResponse:
    try:
        result = ingestion_pipeline.ingest_documents()
    except DocumentParseError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except EmbeddingUnavailableError as exc:
        raise _embedding_unavailable(exc) from exc
    return IngestResponse(**result)


@router.post("/ingest/chunk", response_model=ChunkAllResponse, dependencies=[Depends(require_admin)])
def chunk_all_documents() -> ChunkAllResponse:
    """Re-chunk every document from its stored Markdown, e.g. after changing chunk settings."""
    try:
        result = ingestion_pipeline.chunk_documents()
    except DocumentStateError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except EmbeddingUnavailableError as exc:
        raise _embedding_unavailable(exc) from exc
    return ChunkAllResponse(**result)


@router.get("/documents", response_model=DocumentListResponse, dependencies=[Depends(require_admin)])
def get_documents(
    dataset_id: str | None = Query(default=None),
    session: Session = Depends(get_session),
) -> DocumentListResponse:
    if dataset_id is not None:
        from app.db.models import Dataset as _Dataset

        if session.get(_Dataset, dataset_id) is None:
            raise HTTPException(status_code=404, detail="Không tìm thấy nhóm tri thức.")
    rows = list_documents(session, dataset_id=dataset_id)
    # Dòng tài liệu chỉ tính bộ legal, cùng phạm vi với chunk_count.
    stale = count_stale_chunks_by_document(
        session,
        embedding_runtime.signature(),
        document_ids=[document.id for document, _count in rows],
        strategy=DEFAULT_CHUNK_STRATEGY,
    )
    audiences = _document_audiences(session, [document.id for document, _count in rows])
    documents = [
        DocumentItem(
            **_document_payload(document, chunk_count, stale.get(document.id, 0)),
            audiences=audiences.get(document.id, []),
        )
        for document, chunk_count in rows
    ]
    return DocumentListResponse(documents=documents)


def _document_audiences(session: Session, document_ids: list[str]) -> dict[str, list[dict]]:
    from app.db.models import Audience

    result: dict[str, list[dict]] = {}
    if not document_ids:
        return result
    query = select(Audience).where(Audience.document_id.in_(document_ids), Audience.chunk_id.is_(None))
    for item in session.scalars(query):
        result.setdefault(item.document_id, []).append({"cohort": item.cohort, "major": item.major})
    return result


@router.get("/documents/{document_id}", response_model=DocumentDetail, dependencies=[Depends(require_admin)])
def get_document(document_id: str, session: Session = Depends(get_session)) -> DocumentDetail:
    row = get_document_with_chunk_count(session, document_id)
    if row is None:
        raise HTTPException(status_code=404, detail="Không tìm thấy tài liệu.")

    document, chunk_count = row
    source_p = resolve_source_path(document.source_path)
    if document.parsed_text is not None:
        # The stored parse result (or manual edit) is exactly what the chunk step reads.
        full_text = document.parsed_text
        preview = full_text
        if len(preview) > PREVIEW_CHAR_LIMIT:
            preview = preview[:PREVIEW_CHAR_LIMIT].rstrip() + "…"
    else:
        # Documents indexed before parse results were stored in the database.
        full_text, preview = _legacy_document_text(session, document, source_p)

    # Tự động đồng bộ lại source_path nếu file nằm ở thư mục con khác với đường dẫn cũ trong DB
    if source_p is not None and source_p.is_file():
        try:
            rel_posix = source_p.relative_to(PROJECT_ROOT.resolve()).as_posix()
            if rel_posix != document.source_path:
                document.source_path = rel_posix
                session.commit()
        except Exception:
            pass

    stale = count_stale_chunks_by_document(
        session, embedding_runtime.signature(), document_ids=[document.id], strategy=DEFAULT_CHUNK_STRATEGY
    )
    return DocumentDetail(
        **_document_payload(document, chunk_count, stale.get(document.id, 0)), preview=preview, full_text=full_text
    )


def _legacy_document_text(session: Session, document, source_p: Path | None) -> tuple[str | None, str | None]:
    stored_parser = (document.document_metadata or {}).get("parser")
    full_text = None
    if source_p is not None and source_p.is_file():
        try:
            parser_name = resolve_parser_name(source_p, stored_parser)
            full_text = read_document_text(source_p, convert=False, parser_name=parser_name)
        except Exception:
            full_text = None

    if not full_text:
        full_text = get_document_full_text(session, document.id)

    preview = read_preview(document.source_path, parser_name=stored_parser) or get_document_preview_text(
        session, document.id
    )
    if not full_text:
        full_text = preview
    return full_text, preview


@router.get("/documents/{document_id}/chunks", response_model=DocumentChunksResponse, dependencies=[Depends(require_admin)])
def get_document_chunks_api(
    document_id: str,
    offset: int = 0,
    limit: int = 200,
    strategy: Literal["legal", "fixed"] = DEFAULT_CHUNK_STRATEGY,
    session: Session = Depends(get_session),
) -> DocumentChunksResponse:
    row = get_document_with_chunk_count(session, document_id)
    if row is None:
        raise HTTPException(status_code=404, detail="Không tìm thấy tài liệu.")

    chunk_models = get_document_chunks(session, document_id, offset=offset, limit=limit, strategy=strategy)
    items = [
        ChunkItem(
            id=c.id,
            document_id=c.document_id,
            chunk_index=c.chunk_index,
            text=c.text,
            token_count=c.token_count,
            chunk_metadata=c.chunk_metadata,
            chunk_strategy=getattr(c, "chunk_strategy", None),
            start_offset=c.start_offset,
            end_offset=c.end_offset,
            section_path=getattr(c, "section_path", None),
            academic_year=getattr(c, "academic_year", None),
            expiry_date=getattr(c, "expiry_date", None),
            created_at=c.created_at,
        )
        for c in chunk_models
    ]
    from sqlalchemy import func

    from app.db.models import Chunk

    counts = dict(
        session.execute(
            select(Chunk.chunk_strategy, func.count(Chunk.id)).where(Chunk.document_id == document_id).group_by(Chunk.chunk_strategy)
        ).all()
    )
    return DocumentChunksResponse(total=counts.get(strategy, 0), chunks=items, strategy_counts=counts)


@router.get("/documents/{document_id}/file", dependencies=[Depends(require_admin)])
def download_document(
    document_id: str,
    inline: bool = Query(default=False),
    session: Session = Depends(get_session),
) -> FileResponse:
    row = get_document_with_chunk_count(session, document_id)
    if row is None:
        raise HTTPException(status_code=404, detail="Không tìm thấy tài liệu.")

    document, _chunk_count = row
    path = resolve_source_path(document.source_path)
    if path is None or not path.is_file():
        raise HTTPException(status_code=404, detail="File nguồn không còn trên đĩa.")

    media_type = "text/plain; charset=utf-8" if path.suffix.lower() in {".md", ".txt"} else None
    # inline: trình duyệt hiển thị bản gốc (vd. trình xem PDF) thay vì tải xuống.
    # nosniff giữ đúng kiểu đã khai báo để tệp người dùng tải lên không bị đoán thành HTML.
    return FileResponse(
        path,
        filename=path.name,
        media_type=media_type,
        content_disposition_type="inline" if inline else "attachment",
        headers={"X-Content-Type-Options": "nosniff"},
    )


@router.get("/parsers", dependencies=[Depends(require_admin)])
def parsers_for_file(file_name: str = Query(min_length=1)) -> dict:
    """Parsers able to read a file that has not been uploaded yet, by its extension."""
    return {"parsers": registry.list_parsers(Path(file_name))}


def _store_audiences(raw: str) -> list[dict]:
    try:
        data = json.loads(raw or "[]")
    except json.JSONDecodeError as exc:
        raise HTTPException(status_code=422, detail="Đối tượng áp dụng không hợp lệ.") from exc
    if not isinstance(data, list):
        raise HTTPException(status_code=422, detail="Đối tượng áp dụng không hợp lệ.")
    items: list[dict] = []
    for item in data:
        if not isinstance(item, dict):
            raise HTTPException(status_code=422, detail="Đối tượng áp dụng không hợp lệ.")
        cohort = item.get("cohort")
        major = item.get("major")
        if (cohort is not None and not isinstance(cohort, str)) or (major is not None and not isinstance(major, str)):
            raise HTTPException(status_code=422, detail="Đối tượng áp dụng không hợp lệ.")
        cohort_s = cohort.strip().upper() if cohort else None
        major_s = major.strip().upper() if major else None
        if cohort_s and len(cohort_s) > 10:
            raise HTTPException(status_code=422, detail="Mã khóa quá dài.")
        if major_s and len(major_s) > 100:
            raise HTTPException(status_code=422, detail="Mã ngành quá dài.")
        if cohort_s or major_s:
            items.append({"cohort": cohort_s, "major": major_s})
    return items


@router.post("/documents/store", response_model=DocumentItem, status_code=201, dependencies=[Depends(require_admin)])
def store_document(
    file: UploadFile = File(...),
    dataset_id: str = Form(min_length=1),
    title: str = Form(min_length=1, max_length=500),
    issued_date: date = Form(),
    source: str | None = Form(default=None, max_length=255),
    is_official: bool = Form(default=True),
    is_scanned: bool | None = Form(default=None),
    expiry_date: date | None = Form(default=None),
    audiences: str = Form(default="[]"),
    supersedes_id: str | None = Form(default=None),
    session: Session = Depends(get_session),
) -> DocumentItem:
    """Lưu tệp và thông tin văn bản mà chưa trích xuất.

    Có `supersedes_id` thì bản mới trỏ bản cũ (version + 1) và ở trạng thái đang xử lý;
    bản cũ chỉ bị thay khi bản mới được chia đoạn xong.
    """
    from app.db.models import Dataset as _Dataset

    if expiry_date is not None and expiry_date < issued_date:
        raise HTTPException(status_code=422, detail="Ngày hết hạn phải sau hoặc bằng ngày ban hành.")
    if session.get(_Dataset, dataset_id) is None:
        raise HTTPException(status_code=404, detail="Không tìm thấy nhóm tri thức.")
    audience_items = _store_audiences(audiences)
    filename = file.filename or ""
    new_version = _check_version_upload(session, supersedes_id, dataset_id, audience_items) if supersedes_id else None
    if new_version is not None and filename.strip():
        filename = _unique_upload_name(session, dataset_id, filename, new_version)
    user_id = admin_user_id(session)
    session.commit()
    try:
        result = ingestion_pipeline.store_upload(
            filename,
            file.file.read(),
            dataset_id=dataset_id,
            title=title,
            issued_date=issued_date,
            source=source,
            is_official=is_official,
            expiry_date=expiry_date,
            audiences=audience_items,
            uploaded_by=user_id,
            is_scanned=is_scanned,
        )
    except DocumentUploadError as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc
    except DatasetNotFound as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except DocumentStateError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    if supersedes_id and new_version is not None:
        _link_new_version(session, result["id"], supersedes_id, new_version)
        result["version"] = new_version
        result["supersedes_id"] = supersedes_id
    return DocumentItem(**result)


PENDING_VERSION_DETAIL = "Văn bản này đã có một bản thay đang xử lý. Mỗi lần chỉ một bản thay."
VERSION_AUDIENCE_DETAIL = (
    "Đối tượng áp dụng khác bản cũ. Chỉ thay được văn bản cùng đối tượng áp dụng; "
    "hãy nạp văn bản này như tài liệu mới."
)


def _check_version_upload(session: Session, supersedes_id: str, dataset_id: str, audiences: list[dict]) -> int:
    """Kiểm bản cũ có thể được thay; trả số phiên bản của bản mới."""
    from app.db.models import Audience, Document

    old = session.get(Document, supersedes_id)
    if old is None:
        raise HTTPException(status_code=404, detail="Không tìm thấy văn bản cần thay.")
    if old.status != "active":
        raise HTTPException(status_code=409, detail="Chỉ thay được văn bản đang hiệu lực.")
    if old.dataset_id != dataset_id:
        raise HTTPException(status_code=422, detail="Bản mới phải cùng nhóm tri thức với bản cũ.")
    if session.scalar(select(Document.id).where(Document.supersedes_id == old.id).limit(1)) is not None:
        raise HTTPException(status_code=409, detail=PENDING_VERSION_DETAIL)
    old_audiences = {
        ((row.cohort or "").upper(), (row.major or "").upper())
        for row in session.scalars(
            select(Audience).where(Audience.document_id == old.id, Audience.chunk_id.is_(None))
        )
    }
    new_audiences = {((item.get("cohort") or "").upper(), (item.get("major") or "").upper()) for item in audiences}
    if old_audiences != new_audiences:
        raise HTTPException(status_code=422, detail=VERSION_AUDIENCE_DETAIL)
    return old.version + 1


def _unique_upload_name(session: Session, dataset_id: str, filename: str, version: int) -> str:
    """Tên tệp trùng tài liệu khác trong nhóm thì thêm hậu tố `-v<phiên bản>`."""
    from app.db.repositories import list_dataset_filenames
    from app.ingestion.uploads import sanitize_filename

    name = sanitize_filename(filename)
    if name.casefold() not in list_dataset_filenames(session, dataset_id):
        return name
    path = Path(name)
    return f"{path.stem}-v{version}{path.suffix}"


def _link_new_version(session: Session, document_id: str, supersedes_id: str, version: int) -> None:
    from app.db.models import Document
    from app.db.repositories import delete_document
    from app.ingestion.uploads import delete_source_file

    document = session.get(Document, document_id)
    document.supersedes_id = supersedes_id
    document.version = version
    try:
        session.commit()
    except IntegrityError as exc:
        session.rollback()
        removed = delete_document(session, document_id)
        session.commit()
        if removed is not None:
            delete_source_file(removed.source_path)
        raise HTTPException(status_code=409, detail=PENDING_VERSION_DETAIL) from exc


@router.post("/documents", response_model=ParseJobItem, status_code=202, dependencies=[Depends(require_admin)])
def upload_document(
    file: UploadFile = File(...),
    parser_name: str | None = Form(default=None, min_length=1),
    dataset_id: str = Form(min_length=1),
    session: Session = Depends(get_session),
) -> ParseJobItem:
    """Validate and stage the upload, then parse it in a background job.

    Only the cheap validation and the staging write happen before the response;
    conversion/parse of large PDFs no longer blocks the client. The source file
    is published into DOCUMENTS_PATH by the job after parsing and committing.
    """
    from app.db.models import Dataset as _Dataset

    if session.get(_Dataset, dataset_id) is None:
        raise HTTPException(status_code=404, detail="Không tìm thấy nhóm tri thức.")
    try:
        options = {"parser_name": parser_name} if parser_name is not None else {}
        job = parse_jobs.enqueue_upload(
            file.filename or "", file.file.read(), dataset_id=dataset_id, **options
        )
    except DocumentUploadError as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc
    except ParseJobConflict as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc

    return _parse_job_payload(job)


@router.get("/parse-jobs", response_model=ParseJobListResponse, dependencies=[Depends(require_admin)])
def list_parse_jobs(
    document_id: str | None = Query(default=None),
    dataset_id: str | None = Query(default=None),
    active_only: bool = Query(default=False),
    limit: int = Query(default=50, ge=1, le=200),
) -> ParseJobListResponse:
    jobs = parse_jobs.list(
        document_id=document_id, dataset_id=dataset_id, active_only=active_only, limit=limit
    )
    return ParseJobListResponse(jobs=[_parse_job_payload(job) for job in jobs])


@router.get("/parse-jobs/{job_id}", response_model=ParseJobItem, dependencies=[Depends(require_admin)])
def get_parse_job(job_id: str) -> ParseJobItem:
    job = parse_jobs.get(job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="Không tìm thấy job parse.")
    return _parse_job_payload(job)


@router.get("/documents/{document_id}/parsers", dependencies=[Depends(require_admin)])
def document_parsers(document_id: str, session: Session = Depends(get_session)) -> dict:
    row = get_document_with_chunk_count(session, document_id)
    if row is None:
        raise HTTPException(status_code=404, detail="Document not found.")
    return {"parsers": registry.list_parsers(Path(row[0].source_path))}


@router.post("/documents/{document_id}/parse", response_model=ParseJobItem, status_code=202, dependencies=[Depends(require_admin)])
def parse_single_document(document_id: str, session: Session = Depends(get_session), parser_name: str | None = Query(default=None, min_length=1)) -> ParseJobItem:
    row = get_document_with_chunk_count(session, document_id)
    if row is None:
        raise HTTPException(status_code=404, detail="Không tìm thấy tài liệu.")
    document, _chunk_count = row
    path = resolve_source_path(document.source_path)
    if path is None or not path.is_file():
        raise HTTPException(status_code=404, detail="File nguồn không tồn tại trên đĩa.")

    try:
        options = {"parser_name": parser_name} if parser_name is not None else {}
        job = parse_jobs.enqueue_extract(
            document.id,
            path,
            file_name=Path(document.source_path).name,
            **options,
        )
    except ParseJobConflict as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    return _parse_job_payload(job)


@router.post("/documents/{document_id}/chunk", response_model=DocumentItem, dependencies=[Depends(require_admin)])
def chunk_single_document(document_id: str) -> DocumentItem:
    try:
        result = ingestion_pipeline.chunk_document(document_id)
    except DocumentStateError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except EmbeddingUnavailableError as exc:
        raise _embedding_unavailable(exc) from exc
    if result is None:
        raise HTTPException(status_code=404, detail="Không tìm thấy tài liệu.")
    return DocumentItem(**result)


@router.post(
    "/documents/{document_id}/graph",
    response_model=ParseJobItem,
    status_code=202,
    dependencies=[Depends(require_admin)],
)
def sync_document_graph(document_id: str, session: Session = Depends(get_session)) -> ParseJobItem:
    """Chạy lại việc cập nhật đồ thị tri thức cho một tài liệu (sau khi job trước lỗi)."""
    from app.graph import sync as graph_sync

    document = session.get(Document, document_id)
    if document is None:
        raise HTTPException(status_code=404, detail="Không tìm thấy tài liệu.")
    if not graph_sync.graph_enabled():
        raise HTTPException(status_code=409, detail="Các cờ đồ thị tri thức đang tắt.")
    if not graph_sync.documents_in_graph([document_id]):
        raise HTTPException(status_code=409, detail="Tài liệu này không dùng cho đồ thị tri thức đang bật.")
    if not graph_sync.is_reachable():
        raise HTTPException(status_code=503, detail="Neo4j không chạy hoặc chưa cấu hình.")
    job = parse_jobs.enqueue_graph(document_id, label=document.file_name)
    if job is None:
        raise HTTPException(status_code=409, detail="Tài liệu đã có tác vụ cập nhật đồ thị đang chờ.")
    return _parse_job_payload(job)


@router.get("/documents/{document_id}/markdown", response_model=DocumentMarkdown, dependencies=[Depends(require_admin)])
def get_document_markdown(document_id: str, session: Session = Depends(get_session)) -> DocumentMarkdown:
    row = get_document_with_chunk_count(session, document_id)
    if row is None:
        raise HTTPException(status_code=404, detail="Không tìm thấy tài liệu.")
    document = row[0]
    if document.parsed_text is None:
        raise HTTPException(
            status_code=409, detail="Tài liệu chưa có bản parse đã lưu; hãy parse lại trước khi sửa Markdown."
        )
    return DocumentMarkdown(**serialize_markdown(document))


@router.get("/documents/{document_id}/markdown/download", dependencies=[Depends(require_admin)])
def download_document_markdown(document_id: str, session: Session = Depends(get_session)) -> Response:
    """Tải bản Markdown đã lưu của một tài liệu dưới dạng file `.md`.

    Dùng cho nút tải Markdown trong dataset: nội dung đúng `parsed_text` mà
    bước chia đoạn đọc (kể cả bản sửa tay). Chưa có Markdown thì 409 giống
    `GET /markdown` để client báo parse lại trước.
    """
    row = get_document_with_chunk_count(session, document_id)
    if row is None:
        raise HTTPException(status_code=404, detail="Không tìm thấy tài liệu.")
    document = row[0]
    if document.parsed_text is None:
        raise HTTPException(
            status_code=409, detail="Tài liệu chưa có bản parse đã lưu; hãy parse lại trước khi tải Markdown."
        )
    stem = Path(document.source_path or "").stem or document.id
    safe_stem = "".join(ch for ch in stem if ch not in {'"', "\r", "\n"}).strip() or document.id
    filename_utf8 = f"{safe_stem}.md"
    # Header latin-1 của Starlette không chứa được tiếng Việt trong `filename`,
    # nên `filename` dùng bản ASCII còn tên đầy đủ nằm ở `filename*` (RFC 5987).
    ascii_stem = re.sub(
        r"[^A-Za-z0-9._-]+",
        "_",
        unicodedata.normalize("NFKD", safe_stem.replace("đ", "d").replace("Đ", "D"))
        .encode("ascii", "ignore")
        .decode("ascii"),
    ).strip("._-") or document.id
    filename_ascii = f"{ascii_stem}.md"
    return Response(
        content=document.parsed_text.encode("utf-8"),
        media_type="text/markdown; charset=utf-8",
        headers={
            "Content-Disposition": f'attachment; filename="{filename_ascii}"; filename*=UTF-8\'\'{quote(filename_utf8)}',
            "X-Content-Type-Options": "nosniff",
        },
    )


@router.put("/documents/{document_id}/markdown", response_model=DocumentMarkdown, dependencies=[Depends(require_admin)])
def update_document_markdown(document_id: str, request: UpdateMarkdownRequest) -> DocumentMarkdown:
    """Save a manual Markdown fix; the document then waits in "needs_review" to be chunked."""
    try:
        result = ingestion_pipeline.save_markdown(document_id, request.text, base_hash=request.base_hash)
    except DocumentStateError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    if result is None:
        raise HTTPException(status_code=404, detail="Không tìm thấy tài liệu.")
    return DocumentMarkdown(**result)


@router.delete("/documents/{document_id}", response_model=DocumentDeleteResponse, dependencies=[Depends(require_admin)])
def remove_document(document_id: str) -> DocumentDeleteResponse:
    try:
        result = ingestion_pipeline.delete_ingested_document(document_id)
    except DocumentStateError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    if result is None:
        raise HTTPException(status_code=404, detail="Không tìm thấy tài liệu.")
    return DocumentDeleteResponse(**result)


@router.post("/documents/move", response_model=MoveDocumentsResponse, dependencies=[Depends(require_admin)])
def move_documents(request: MoveDocumentsRequest, session: Session = Depends(get_session)) -> MoveDocumentsResponse:
    from sqlalchemy.orm import aliased

    from app.db.models import Document

    Replaced = aliased(Document)
    pending = session.scalar(
        select(Document.id)
        .join(Replaced, Replaced.id == Document.supersedes_id)
        .where(
            Document.id.in_(request.document_ids),
            Document.dataset_id != request.dataset_id,
            Replaced.status == "active",
        )
        .limit(1)
    )
    if pending is not None:
        raise HTTPException(status_code=409, detail="Bản thay đang xử lý không chuyển nhóm được.")
    try:
        result = ingestion_pipeline.move_documents(request.document_ids, request.dataset_id)
    except (PipelineDatasetNotFound, DatasetNotFound) as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except (PipelineDatasetConflict, DatasetConflict) as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    return MoveDocumentsResponse(**result)


# ==========================================
# Thao tác hàng loạt trên bảng tài liệu của một nhóm
# ==========================================
@router.post("/documents/bulk-delete", response_model=BulkDeleteResponse, dependencies=[Depends(require_admin)])
def bulk_delete_documents(request: BulkDocumentsRequest) -> BulkDeleteResponse:
    """Xóa hẳn các tài liệu được chọn; bỏ qua bản đã bị thay thế hoặc đang trích xuất."""
    result = ingestion_pipeline.bulk_delete_documents(request.document_ids)
    return BulkDeleteResponse(**result)


@router.post(
    "/documents/bulk-parse", response_model=BulkParseResponse, status_code=202, dependencies=[Depends(require_admin)]
)
def bulk_parse_documents(request: BulkParseRequest) -> BulkParseResponse:
    """Xếp job trích xuất chạy nền cho từng tài liệu được chọn."""
    result = ingestion_pipeline.bulk_parse_documents(request.document_ids, request.parser_name)
    return BulkParseResponse(
        jobs=[_parse_job_payload(job) for job in result["jobs"]],
        skipped=result["skipped"],
    )


@router.post(
    "/documents/bulk-embed", response_model=BulkEmbedResponse, status_code=202, dependencies=[Depends(require_admin)]
)
def bulk_embed_documents(request: BulkEmbedRequest, session: Session = Depends(get_session)) -> BulkEmbedResponse:
    """Nhúng lại vector của các tài liệu được chọn trong một job nền."""
    stale = count_stale_chunks_by_document(session, embedding_runtime.signature(), document_ids=request.document_ids)
    with_chunks: list[str] = []
    skipped: list[dict] = []
    for doc_id in dict.fromkeys(request.document_ids):
        row = get_document_with_chunk_count(session, doc_id)
        if row is None:
            skipped.append({"id": doc_id, "title": None, "reason": "Không tìm thấy tài liệu."})
            continue
        document, chunk_count = row
        title = document.title or Path(document.source_path).name
        if chunk_count == 0:
            skipped.append({"id": doc_id, "title": title, "reason": "Chưa có đoạn nào để nhúng."})
            continue
        # Mặc định chỉ nhúng đoạn chưa khớp mô hình đang chạy; `all=true` nhúng lại mọi đoạn.
        if doc_id in stale or request.include_current:
            with_chunks.append(doc_id)
    if not with_chunks:
        raise HTTPException(
            status_code=409, detail="Các tài liệu đã chọn chưa có đoạn nào cần nhúng lại."
        )
    _require_embedding()
    try:
        job = parse_jobs.enqueue_embed(
            label=f"{len(with_chunks)} tài liệu đã chọn",
            document_ids=with_chunks,
            include_current=request.include_current,
        )
    except ParseJobConflict as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    return BulkEmbedResponse(job=_parse_job_payload(job), skipped=skipped)


@router.post("/documents/download-zip", dependencies=[Depends(require_admin)])
def download_documents_zip(request: BulkDownloadRequest, session: Session = Depends(get_session)) -> Response:
    """Gom tệp của các tài liệu được chọn vào một ZIP; tài liệu thiếu tệp bị bỏ qua và đếm ở header."""
    entries: list[tuple[str, bytes]] = []
    used_names: set[str] = set()
    skipped = 0
    for doc_id in dict.fromkeys(request.document_ids):
        row = get_document_with_chunk_count(session, doc_id)
        if row is None:
            skipped += 1
            continue
        document = row[0]
        if request.kind == "markdown":
            if document.parsed_text is None:
                skipped += 1
                continue
            name = f"{Path(document.source_path or '').stem or document.id}.md"
            content = document.parsed_text.encode("utf-8")
        else:
            path = resolve_source_path(document.source_path)
            if path is None or not path.is_file():
                skipped += 1
                continue
            name = path.name
            try:
                content = path.read_bytes()
            except OSError:
                skipped += 1
                continue
        entries.append((_unique_zip_name(name, used_names), content))

    if not entries:
        raise HTTPException(status_code=409, detail="Không có tệp nào để tải trong các tài liệu đã chọn.")
    return Response(
        content=_zip_bytes(entries),
        media_type="application/zip",
        headers={
            "Content-Disposition": f'attachment; filename="{request.kind}-documents.zip"',
            "X-Skipped-Documents": str(skipped),
            "X-Content-Type-Options": "nosniff",
        },
    )


def _unique_zip_name(name: str, used: set[str]) -> str:
    """Hai tài liệu cùng tên tệp phải thành hai mục ZIP khác nhau."""
    stem, suffix = Path(name).stem or "tai-lieu", Path(name).suffix
    candidate, index = f"{stem}{suffix}", 1
    while candidate.casefold() in used:
        index += 1
        candidate = f"{stem} ({index}){suffix}"
    used.add(candidate.casefold())
    return candidate


def _zip_bytes(entries: list[tuple[str, bytes]]) -> bytes:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        for name, content in entries:
            archive.writestr(name, content)
    return buffer.getvalue()


# ==========================================
# Nhóm tri thức (API giữ tên cũ /datasets)
# ==========================================
def _dataset_error_to_http(exc: Exception) -> HTTPException:
    if isinstance(exc, DatasetNotFound):
        return HTTPException(status_code=404, detail=str(exc))
    return HTTPException(status_code=409, detail=str(exc))


@router.get("/datasets", response_model=DatasetListResponse, dependencies=[Depends(require_admin)])
def list_datasets_api(session: Session = Depends(get_session)) -> DatasetListResponse:
    return DatasetListResponse(
        datasets=[DatasetItem(**item) for item in list_datasets_with_stats(session, embedding_runtime.signature())]
    )


@router.post("/datasets", response_model=DatasetItem, status_code=201, dependencies=[Depends(require_admin)])
def create_dataset_api(
    request: DatasetCreateRequest, session: Session = Depends(get_session)
) -> DatasetItem:
    try:
        dataset = create_dataset(
            session,
            request.name,
            request.description,
            department=request.department,
            contact=request.contact,
            enabled=request.enabled,
            is_default=request.is_default,
        )
        session.commit()
    except (DatasetConflict, DatasetNotFound) as exc:
        raise _dataset_error_to_http(exc) from exc
    except IntegrityError as exc:
        session.rollback()
        raise HTTPException(status_code=409, detail="Nhóm tri thức đã tồn tại.") from exc
    payload = get_dataset_with_stats(session, dataset.id, embedding_runtime.signature())
    return DatasetItem(**payload)


@router.get("/datasets/{dataset_id}", response_model=DatasetItem, dependencies=[Depends(require_admin)])
def get_dataset_api(dataset_id: str, session: Session = Depends(get_session)) -> DatasetItem:
    payload = get_dataset_with_stats(session, dataset_id, embedding_runtime.signature())
    if payload is None:
        raise HTTPException(status_code=404, detail="Không tìm thấy nhóm tri thức.")
    return DatasetItem(**payload)


@router.patch("/datasets/{dataset_id}", response_model=DatasetItem, dependencies=[Depends(require_admin)])
def update_dataset_api(
    dataset_id: str, request: DatasetUpdateRequest, session: Session = Depends(get_session)
) -> DatasetItem:
    from app.db.models import Dataset as _Dataset

    current = session.get(_Dataset, dataset_id)
    was_enabled = current.enabled if current is not None else None
    try:
        # clear_description=True cho phép xóa mô tả về null (PATCH {description: null} bị exclude).
        dataset = update_dataset(
            session,
            dataset_id,
            name=request.name,
            description=request.description,
            enabled=request.enabled,
            department=request.department,
            contact=request.contact,
            is_default=request.is_default,
            _clear_description=request.clear_description,
            _clear_contact=request.clear_contact,
        )
        session.commit()
    except (DatasetConflict, DatasetNotFound) as exc:
        raise _dataset_error_to_http(exc) from exc
    except IntegrityError as exc:
        session.rollback()
        raise HTTPException(status_code=409, detail="Nhóm tri thức đã tồn tại.") from exc
    if was_enabled is not None and was_enabled != dataset.enabled:
        # BM25 giữ snapshot chunk của các dataset đang bật.
        invalidate_bm25_cache()
    payload = get_dataset_with_stats(session, dataset.id, embedding_runtime.signature())
    return DatasetItem(**payload)


@router.delete("/datasets/{dataset_id}", response_model=DatasetDeleteResponse, dependencies=[Depends(require_admin)])
def delete_dataset_api(dataset_id: str) -> DatasetDeleteResponse:
    try:
        result = ingestion_pipeline.delete_dataset(dataset_id)
    except (PipelineDatasetNotFound, DatasetNotFound) as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except (PipelineDatasetConflict, DatasetConflict) as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    return DatasetDeleteResponse(**result)


@router.post("/datasets/{dataset_id}/chunk", response_model=ChunkAllResponse, dependencies=[Depends(require_admin)])
def chunk_dataset_api(dataset_id: str) -> ChunkAllResponse:
    try:
        result = ingestion_pipeline.chunk_documents(dataset_id=dataset_id)
    except (PipelineDatasetNotFound, DatasetNotFound) as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except DocumentStateError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except EmbeddingUnavailableError as exc:
        raise _embedding_unavailable(exc) from exc
    return ChunkAllResponse(**result)


@router.post("/datasets/{dataset_id}/parse", response_model=DatasetParseResponse, dependencies=[Depends(require_admin)])
def parse_dataset_api(dataset_id: str) -> DatasetParseResponse:
    try:
        result = ingestion_pipeline.enqueue_dataset_parse(dataset_id)
    except (PipelineDatasetNotFound, DatasetNotFound) as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return DatasetParseResponse(
        jobs=[_parse_job_payload(job) for job in result["jobs"]],
        skipped_edited=result["skipped_edited"],
        skipped_busy=result["skipped_busy"],
    )


# ==========================================
# Nhúng lại vector (task reembed-documents)
# ==========================================
def _require_embedding() -> None:
    """Embedder phải chạy được trước khi xếp job nhúng: báo lỗi ngay thay vì job thất bại sau."""
    try:
        embedding_runtime.get()
    except EmbeddingUnavailableError as exc:
        raise _embedding_unavailable(exc) from exc


def _enqueue_embed(**options) -> ParseJobItem:
    _require_embedding()
    try:
        job = parse_jobs.enqueue_embed(**options)
    except ParseJobConflict as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    return _parse_job_payload(job)


@router.get("/embeddings/status", response_model=EmbeddingStatusResponse, dependencies=[Depends(require_admin)])
def embedding_status(session: Session = Depends(get_session)) -> EmbeddingStatusResponse:
    status = embedding_runtime.status()
    coverage = embedding_coverage(session, embedding_runtime.signature())
    return EmbeddingStatusResponse(
        state=status["state"],
        provider=status["provider"],
        model=status["model"],
        reason=status["reason"],
        **coverage,
    )


@router.post(
    "/embeddings/reembed", response_model=ParseJobItem, status_code=202, dependencies=[Depends(require_admin)]
)
def reembed_all(include_current: bool = Query(default=False, alias="all")) -> ParseJobItem:
    """Nhúng lại toàn kho bằng mô hình đang chạy; mặc định chỉ đoạn cần nhúng (``all=true``: mọi đoạn)."""
    return _enqueue_embed(label="Toàn bộ tài liệu", include_current=include_current)


@router.post(
    "/datasets/{dataset_id}/embed", response_model=ParseJobItem, status_code=202, dependencies=[Depends(require_admin)]
)
def embed_dataset_api(
    dataset_id: str,
    include_current: bool = Query(default=False, alias="all"),
    session: Session = Depends(get_session),
) -> ParseJobItem:
    from app.db.models import Dataset as _Dataset

    dataset = session.get(_Dataset, dataset_id)
    if dataset is None:
        raise HTTPException(status_code=404, detail="Không tìm thấy nhóm tri thức.")
    return _enqueue_embed(label=dataset.name, dataset_id=dataset_id, include_current=include_current)


@router.post(
    "/documents/{document_id}/embed",
    response_model=ParseJobItem,
    status_code=202,
    dependencies=[Depends(require_admin)],
)
def embed_document_api(
    document_id: str,
    include_current: bool = Query(default=False, alias="all"),
    session: Session = Depends(get_session),
) -> ParseJobItem:
    row = get_document_with_chunk_count(session, document_id)
    if row is None:
        raise HTTPException(status_code=404, detail="Không tìm thấy tài liệu.")
    document, chunk_count = row
    if chunk_count == 0:
        raise HTTPException(status_code=409, detail="Tài liệu chưa có đoạn nào; hãy chia đoạn trước.")
    return _enqueue_embed(
        label=Path(document.source_path).name,
        document_id=document.id,
        dataset_id=document.dataset_id,
        include_current=include_current,
    )


def _parse_job_payload(job: ParseJob) -> ParseJobItem:
    typed_result = {"embed": EmbedJobResult, "graph": GraphJobResult}.get(job.kind)
    result = typed_result(**job.result) if typed_result is not None and job.result else job.result
    return ParseJobItem(
        id=job.id,
        kind=job.kind,
        status=job.status,
        document_id=job.document_id,
        dataset_id=job.dataset_id,
        file_name=job.file_name,
        parser_name=job.parser_name,
        created_at=job.created_at,
        started_at=job.started_at,
        finished_at=job.finished_at,
        error=job.error,
        result=result,
        progress=job.progress,
        progress_message=job.progress_message,
    )


def _document_payload(document, chunk_count: int, stale_chunk_count: int = 0) -> dict:
    path = resolve_source_path(document.source_path)
    size_bytes = path.stat().st_size if path is not None and path.is_file() else None
    return serialize_document(document, chunk_count, size_bytes, stale_chunk_count)


# ==========================================
# Chat: 3 pha session ngắn (BE-11)
# ==========================================
# (a) `_open_chat_turn`: session ngắn xác định phiên, kiểm tra/tạo hội thoại, đọc
#     history, ghi ngay câu hỏi, commit, đóng.
# (b) retrieval + LLM chạy không giữ session/connection nào của route.
# (c) `_save_chat_answer`: session ngắn mới ghi câu trả lời (hoặc phần đã sinh khi
#     client ngắt), nguồn và `retrieval_debug` của câu hỏi.
#
# Chống lạm dụng (BE-10), theo thứ tự chi phí tăng dần; request bị chặn không ghi DB
# và không gọi retrieval/LLM:
# 1. `ChatRequest` từ chối câu hỏi dài hơn `CHAT_MESSAGE_MAX_CHARS` (422).
#    (BE-13) Câu rỗng → 400; embedding không dùng được → 503 (`_require_embedding_ready`),
#    trước mọi hạn mức nên request 503 không bị trừ lượt.
# 2. Hạn mức theo IP trước pha (a), chưa cần DB (`_enforce_chat_ip_limit`).
# 3. Trong pha (a), ngay sau khi xác định owner (cần DB để đọc tài khoản) và trước khi
#    chạm hội thoại: lấy khóa "một lượt đang chạy" rồi kiểm tra hạn mức theo owner.
# Khóa được nhả sau pha (c): `chat` trong `finally`; `chat_stream` qua `on_close` của
# `_ClosingStreamingResponse` (mọi đường kết thúc, kể cả generator chưa từng chạy); pha (a)
# lỗi thì nhả ngay. Dự phòng: tự hết hạn sau `CHAT_ACTIVE_SLOT_TTL_SECONDS` nếu response
# không bao giờ được gửi.
# Admin đã đăng nhập không bị hạn mức phút/ngày nhưng vẫn chỉ một lượt mỗi lần.
CHAT_RATE_LIMIT_DETAIL = "Bạn đã gửi quá nhiều câu hỏi. Vui lòng thử lại sau {seconds} giây."
CHAT_LOGIN_REQUIRED_DETAIL = "Vui lòng đăng nhập bằng mã sinh viên để đặt câu hỏi."


def _require_student_session(http_request: Request | None, session: Session) -> auth.ClientSession:
    client = auth.get_client_session(http_request, session)
    if client is None:
        raise HTTPException(status_code=401, detail=CHAT_LOGIN_REQUIRED_DETAIL)
    return client
CHAT_BUSY_DETAIL = "Câu trả lời trước vẫn đang được tạo. Vui lòng đợi hoặc bấm Dừng rồi gửi lại."
CHAT_BUSY_RETRY_AFTER_SECONDS = 1

# Lỗi của lượt chat (BE-12): client chỉ nhận thông điệp chung kèm mã tham chiếu; chi tiết
# exception chỉ nằm trong log, cùng mã. Mã gửi trong event `error` (`request_id`) và header
# `X-Request-ID` của cả hai route chat.
CHAT_REQUEST_ID_HEADER = "X-Request-ID"
CHAT_INTERNAL_ERROR_DETAIL = "Hệ thống đang bận, vui lòng thử lại sau. (Mã: {request_id})"
CHAT_LLM_STREAM_ERROR_DETAIL = "Mô hình bị gián đoạn khi đang trả lời. Vui lòng thử lại. (Mã: {request_id})"

# Luồng sinh event của /chat/stream chạy trong worker thread và bị chặn suốt lúc
# chờ LLM. Dùng limiter riêng để các stream dài không chiếm hết limiter mặc định
# của anyio (40) mà route đồng bộ khác (health, admin) cần dùng.
CHAT_STREAM_THREAD_LIMIT = 100
# Mỗi event loop một limiter (giống limiter mặc định của anyio).
_chat_stream_limiter: RunVar[anyio.CapacityLimiter] = RunVar("chat_stream_limiter")


def _get_chat_stream_limiter() -> anyio.CapacityLimiter:
    try:
        return _chat_stream_limiter.get()
    except LookupError:
        limiter = anyio.CapacityLimiter(CHAT_STREAM_THREAD_LIMIT)
        _chat_stream_limiter.set(limiter)
        return limiter


class _ClosingStreamingResponse(StreamingResponse):
    """StreamingResponse luôn `aclose()` body iterator khi kết thúc hoặc bị hủy.

    Starlette không đóng body iterator: nếu client ngắt đúng lúc đang `await send`,
    async generator dừng ở `yield` và `finally` (đóng LLM, lưu phần đã sinh) chỉ chạy
    khi GC thu hồi generator.

    ``on_close`` chạy khi response kết thúc theo mọi đường (xong, lỗi, client ngắt), kể
    cả khi body iterator chưa từng chạy: `aclose()` một async generator chưa bắt đầu
    không chạy `finally` của nó.
    """

    def __init__(self, *args: Any, on_close: Callable[[], None] | None = None, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        self._on_close = on_close

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        try:
            await super().__call__(scope, receive, send)
        finally:
            if self._on_close is not None:
                self._on_close()

    async def stream_response(self, send: Send) -> None:
        async with aclosing(self.body_iterator):
            await super().stream_response(send)


@dataclass(frozen=True)
class _ChatTurn:
    """Kết quả pha (a): chỉ giá trị thuần, không mang ORM object ra ngoài session."""

    conversation_id: str
    user_message_id: str
    history: list[dict[str, str]]
    client: auth.ClientSession
    # Khóa "một lượt đang chạy" của owner; None khi tắt hạn mức hoặc ngoài ngữ cảnh HTTP.
    slot: rate_limit.ChatSlot | None = None
    # Mã tham chiếu của lượt: có trong thông điệp lỗi, header X-Request-ID và log.
    request_id: str = field(default_factory=lambda: secrets.token_hex(6))
    # Mốc bắt đầu lượt để đo latency_ms, ttft_ms (Bảng 7: p50/p95, TTFT).
    started: float = field(default_factory=time.perf_counter)
    # Khóa, ngành của sinh viên đã đăng nhập (QT4, khóa bộ nhớ đệm CN13).
    user_context: UserContext | None = None
    # Id câu trả lời đã lưu (list vì dataclass frozen); event `done` gửi kèm để đánh giá (CN06).
    saved_message_ids: list[str] = field(default_factory=list)

    @property
    def assistant_message_id(self) -> str | None:
        return self.saved_message_ids[-1] if self.saved_message_ids else None

    @property
    def cacheable(self) -> bool:
        return (
            settings.cache_enabled
            # Đệm chỉ chứa câu sinh từ bộ legal; chế độ thực nghiệm fixed không đọc/ghi đệm.
            and settings.chunk_strategy == "legal"
            and not self.history
            and self.user_context is not None
            and self.user_context.complete
        )

    def elapsed_ms(self) -> int:
        return round((time.perf_counter() - self.started) * 1000)

    def release_slot(self) -> None:
        if self.slot is not None:
            self.slot.release()


def _too_many_requests(detail: str, retry_after: int) -> HTTPException:
    return HTTPException(status_code=429, detail=detail, headers={"Retry-After": str(retry_after)})


def _chat_limits_apply(http_request: Request | None) -> bool:
    # Gọi hàm route trực tiếp (unit test, không có Request) thì không có phiên để giới hạn.
    return settings.chat_rate_limit_enabled and http_request is not None


def _is_admin_request(http_request: Request) -> bool:
    """Cookie admin hợp lệ (chỉ kiểm chữ ký, không truy vấn DB)."""
    return auth.is_admin_configured() and (
        auth.verify_admin_token(http_request.cookies.get(auth.ADMIN_COOKIE_NAME)) is not None
    )


def _require_embedding_ready() -> None:
    try:
        embedding_runtime.get()
    except EmbeddingUnavailableError as exc:
        raise HTTPException(status_code=503, detail=CHAT_EMBEDDING_UNAVAILABLE_DETAIL) from exc


def _enforce_chat_ip_limit(http_request: Request | None) -> None:
    if not _chat_limits_apply(http_request) or _is_admin_request(http_request):
        return
    decision = rate_limit.chat_ip_limiter.check_and_consume(auth.client_ip(http_request))
    if not decision.allowed:
        raise _too_many_requests(
            CHAT_RATE_LIMIT_DETAIL.format(seconds=decision.retry_after), decision.retry_after
        )


def _acquire_chat_slot(
    http_request: Request | None, client: auth.ClientSession
) -> rate_limit.ChatSlot | None:
    """Khóa một lượt đang chạy rồi trừ hạn mức theo owner; 429 khi không được phép."""
    if not _chat_limits_apply(http_request):
        return None
    slot = rate_limit.chat_active_slots.acquire(client.owner_key)
    if slot is None:
        # Lượt bị từ chối vì đang bận không trừ hạn mức owner.
        raise _too_many_requests(CHAT_BUSY_DETAIL, CHAT_BUSY_RETRY_AFTER_SECONDS)
    if not _is_admin_request(http_request):
        decision = rate_limit.chat_owner_limiter.check_and_consume(client.owner_key)
        if not decision.allowed:
            slot.release()
            raise _too_many_requests(
                CHAT_RATE_LIMIT_DETAIL.format(seconds=decision.retry_after), decision.retry_after
            )
    return slot


def _open_chat_turn(
    session_factory: Callable[[], Session],
    request: ChatRequest,
    http_request: Request | None,
) -> _ChatTurn:
    slot: rate_limit.ChatSlot | None = None
    try:
        with session_factory() as session:
            # Phiên sinh viên quyết định owner; user_id client gửi bị bỏ qua.
            # CN01: chỉ sinh viên đã đăng nhập được hỏi; cookie admin không thay phiên SV.
            client = auth.get_client_session(http_request, session)
            if client is None:
                raise HTTPException(status_code=401, detail=CHAT_LOGIN_REQUIRED_DETAIL)
            user_context = _user_context(session, client.user_id)
            slot = _acquire_chat_slot(http_request, client)
            conversation = ensure_conversation(
                session,
                request.conversation_id,
                user_id=client.owner_key,
                title=request.message.strip()[:80],
            )
            if conversation is None:
                raise HTTPException(status_code=404, detail="Không tìm thấy hội thoại.")
            # Đọc history trước khi ghi câu hỏi để câu hỏi hiện tại không lọt vào history.
            history = (
                get_recent_conversation_history(
                    session,
                    conversation.id,
                    max_messages=settings.conversation_memory_max_messages,
                    max_chars=settings.conversation_memory_max_chars,
                )
                if settings.conversation_memory_enabled
                else []
            )
            user_message = add_message(session, conversation.id, "user", request.message, metadata={})
            # Lấy id trước commit: sau commit object hết hạn, đọc lại sẽ query DB.
            conversation_id, user_message_id = conversation.id, user_message.id
            session.commit()
        return _ChatTurn(
            conversation_id=conversation_id,
            user_message_id=user_message_id,
            history=filter_safe_history(history),
            client=client,
            slot=slot,
            user_context=user_context,
        )
    except BaseException:
        # Pha (a) thất bại (404, lỗi DB...): lượt chat không chạy, nhả khóa ngay.
        if slot is not None:
            slot.release()
        raise


def _user_context(session: Session, user_id: str | None) -> UserContext | None:
    if not user_id:
        return None
    user = session.get(User, user_id)
    if user is None or not (user.cohort or user.major):
        return None
    return UserContext(cohort=user.cohort, major=user.major)


def _save_chat_answer(
    session_factory: Callable[[], Session],
    turn: _ChatTurn,
    *,
    answer: str,
    assistant_metadata: dict[str, Any],
    contexts: list[dict],
    retrieval_debug: dict[str, Any] | None = None,
    answer_status: str | None = None,
    rewritten_question: str | None = None,
    related_questions: list[str] | None = None,
    ttft_ms: int | None = None,
    from_cache: bool = False,
) -> None:
    with session_factory() as session:
        if retrieval_debug is not None:
            update_message_metadata(session, turn.user_message_id, {"retrieval_debug": retrieval_debug})
        if rewritten_question:
            user_message = session.get(Message, turn.user_message_id)
            if user_message is not None:
                user_message.rewritten_question = rewritten_question
        assistant_message = add_message(
            session,
            turn.conversation_id,
            "assistant",
            answer,
            metadata=assistant_metadata,
            answer_status=answer_status,
            related_questions=json.dumps(related_questions, ensure_ascii=False) if related_questions else None,
            latency_ms=turn.elapsed_ms(),
            ttft_ms=ttft_ms,
            from_cache=from_cache,
        )
        add_message_sources(session, assistant_message.id, contexts)
        session.commit()
        turn.saved_message_ids.append(assistant_message.id)


def _save_chat_answer_logged(session_factory: Callable[[], Session], turn: _ChatTurn, **kwargs: Any) -> bool:
    """Như `_save_chat_answer` nhưng log lỗi DB thay vì ném (response đã gửi một phần)."""
    try:
        _save_chat_answer(session_factory, turn, **kwargs)
    except Exception:
        logger.exception("Không lưu được câu trả lời của hội thoại %s", turn.conversation_id)
        return False
    return True


def _chat_error_metadata(kind: str, turn: _ChatTurn, exc: BaseException) -> dict[str, str]:
    """`metadata.error` lưu DB: loại lỗi, mã tham chiếu, tên lớp exception (không có text lỗi)."""
    return {"type": kind, "request_id": turn.request_id, "error_class": type(exc).__name__}


def _chat_error_event(message_template: str, turn: _ChatTurn) -> dict[str, str]:
    return {
        "type": "error",
        "message": message_template.format(request_id=turn.request_id),
        "request_id": turn.request_id,
    }


def _serialize_sources(sources: list) -> list[dict]:
    return [s.model_dump() if hasattr(s, "model_dump") else dict(s) for s in sources]


@router.post("/chat", response_model=ChatResponse)
def chat(
    request: ChatRequest,
    response: Response = None,
    http_request: Request = None,
    session_factory: Callable[[], Session] = Depends(get_session_factory),
) -> ChatResponse:
    if not request.message.strip():
        raise HTTPException(status_code=400, detail="Message must not be empty.")

    _require_embedding_ready()
    _enforce_chat_ip_limit(http_request)
    turn = _open_chat_turn(session_factory, request, http_request)
    try:
        if response is not None:
            response.headers[CHAT_REQUEST_ID_HEADER] = turn.request_id
        try:
            budget = LLMBudget(settings.llm_turn_deadline_seconds)
            # QT4: khóa, ngành của sinh viên đi xuống bộ truy xuất (như /chat/stream). Phán trạng
            # thái (QT1/QT2/QT5) dùng chung với bộ chạy thử câu hỏi gợi ý.
            outcome = answer_once(
                request.message,
                chain=rag_chain,
                session_factory=session_factory,
                history=turn.history,
                user_context=turn.user_context,
                top_k=request.effective_top_k,
                budget=budget,
                reasoning_effort=request.reasoning_effort,
                no_context_for=_no_context_answer_for,
                sources_info=_sources_with_document_info,
            )
        except Exception as exc:
            # Câu hỏi đã được lưu ở pha (a): ghi câu trả lời lỗi để giữ cặp hỏi - đáp, rồi
            # trả 503 với thông điệp chung; chi tiết chỉ ở log (cùng mã tham chiếu).
            logger.exception(
                "chat %s: answer failed (conversation %s)", turn.request_id, turn.conversation_id
            )
            _save_chat_answer_logged(
                session_factory,
                turn,
                answer="",
                assistant_metadata={"error": _chat_error_metadata("answer", turn, exc)},
                contexts=[],
                answer_status=ERROR,
            )
            raise HTTPException(
                status_code=503,
                detail=CHAT_INTERNAL_ERROR_DETAIL.format(request_id=turn.request_id),
                headers={CHAT_REQUEST_ID_HEADER: turn.request_id},
            ) from exc
        _save_chat_answer(
            session_factory,
            turn,
            answer=outcome.answer,
            assistant_metadata={"sources": _serialize_sources(outcome.sources)},
            contexts=outcome.contexts,
            retrieval_debug=outcome.retrieval_debug,
            answer_status=outcome.answer_status,
            rewritten_question=outcome.rewritten_question,
        )
    finally:
        turn.release_slot()

    return ChatResponse(
        conversation_id=turn.conversation_id,
        answer=outcome.answer,
        sources=outcome.sources,
    )


@dataclass
class _ChatStreamState:
    """Tiến độ của một lượt stream, dùng để lưu phần đã sinh khi client ngắt."""

    steps_log: list[dict[str, Any]] = field(default_factory=list)
    reasoning_parts: list[str] = field(default_factory=list)
    deltas: list[str] = field(default_factory=list)
    contexts: list[dict] = field(default_factory=list)
    sources: list = field(default_factory=list)
    retrieval_debug: dict[str, Any] | None = None
    saved: bool = False


def _iter_chat_stream_events(
    request: ChatRequest,
    turn: _ChatTurn,
    state: _ChatStreamState,
    session_factory: Callable[[], Session],
) -> Iterator[str]:
    """Pha (b), và pha (c) khi stream kết thúc bình thường; chạy trong worker thread."""
    reasoning_enabled = settings.llm_reasoning_stream_enabled
    retrieval: dict[str, Any] | None = None
    # Deadline chung cho rewrite + multi-query + sinh câu trả lời (tới chunk đầu tiên).
    budget = LLMBudget(settings.llm_turn_deadline_seconds)

    yield _ndjson({"type": "start", "conversation_id": turn.conversation_id})

    # Sinh viên bấm (hoặc gõ trùng) một câu hỏi gợi ý đã chạy thử đạt: phát đúng câu trả lời đó.
    served = _lookup_suggestion_answer(session_factory, request, turn)
    if served is not None:
        yield from _stream_suggestion_answer(request, turn, state, session_factory, served, budget)
        return

    # Retrieval chạy trong generator để mỗi bước phát event ngay khi xong.
    cache_epochs: dict[str, int] | None = None
    try:
        if turn.cacheable:
            # CN13: chuẩn hóa/viết lại → tra đệm → (trượt) đọc epoch → truy xuất.
            prepared = None
            for event in rag_chain.iter_prepare_query(
                request.message, history=turn.history, budget=budget, user_context=turn.user_context
            ):
                if "prepared" in event:
                    prepared = event["prepared"]
                    continue
                entry = {"status": "done", **event}
                state.steps_log.append(entry)
                yield _ndjson({"type": "step", **entry})
            assert prepared is not None
            if prepared.allowed:
                cached = _lookup_cached_answer(session_factory, prepared)
                if cached is not None:
                    yield from _stream_cached_answer(request, turn, state, session_factory, prepared, cached)
                    return
                cache_epochs = _read_cache_epochs(session_factory)
            events = rag_chain.iter_answer_context(prepared, top_k=request.effective_top_k, budget=budget)
        else:
            options = {"user_context": turn.user_context} if turn.user_context is not None else {}
            events = rag_chain.iter_retrieve_context(
                request.message, top_k=request.effective_top_k, history=turn.history, budget=budget, **options
            )
        for event in events:
            if "result" in event:
                retrieval = event["result"]
                continue
            entry = {"status": "done", **event}
            state.steps_log.append(entry)
            yield _ndjson({"type": "step", **entry})
    except Exception as exc:
        # Đã gửi event start nên không thể trả HTTP 5xx nữa: báo lỗi qua event.
        logger.exception(
            "chat %s: retrieval failed (conversation %s)", turn.request_id, turn.conversation_id
        )
        state.saved = True
        _save_chat_answer_logged(
            session_factory,
            turn,
            answer="",
            assistant_metadata={
                "steps": state.steps_log,
                "error": _chat_error_metadata("retrieval", turn, exc),
            },
            contexts=[],
            answer_status=ERROR,
        )
        yield _ndjson(_chat_error_event(CHAT_INTERNAL_ERROR_DETAIL, turn))
        return

    assert retrieval is not None  # iter_retrieve_context luôn kết thúc bằng result
    contexts = retrieval["contexts"] if retrieval["strong_context"] else []
    sources = _sources_with_document_info(session_factory, public_citations(contexts))
    state.contexts, state.sources = contexts, sources
    state.retrieval_debug = retrieval["retrieval_debug"]
    answer_status: str | None = retrieval.get("answer_status")
    if answer_status is None and not retrieval["strong_context"]:
        answer_status = OUT_OF_SCOPE if not retrieval["guardrail_allowed"] else NO_CONTEXT
    stream_error: LLMStreamError | None = None
    ttft_ms: int | None = None

    # Câu hỏi liên quan bốc từ tập để bốc của lượt; lời gọi sinh chạy nền song song với stream câu
    # trả lời để `done` không phải chờ. Chỉ dùng kết quả khi câu trả lời được phán ANSWERED.
    related_debug: dict[str, Any] = {}
    related_future: Future[tuple[list[str], list[dict]]] | None = None
    if retrieval["guardrail_allowed"] and retrieval["strong_context"]:
        picked = _pick_related(retrieval.get("related_pool") or [], related_debug)
        if picked:
            related_question = retrieval.get("rewritten_query") or request.message
            related_future = _submit_related_generation(related_question, picked, budget)

    generate_started = time.perf_counter()
    generate_step: dict[str, Any] = {"step": "generate", "status": "start", "detail": {}, "elapsed_ms": 0}
    yield _ndjson({"type": "step", **generate_step})

    if not retrieval["guardrail_allowed"]:
        # QT7: câu đòi dữ liệu cá nhân/giao dịch có câu từ chối riêng (lý do ở retrieval_debug).
        blocked_reason = (retrieval["retrieval_debug"].get("guardrail") or {}).get("reason")
        stream: Iterator[StreamDelta] = iter(
            [StreamDelta(kind=CONTENT_DELTA, text=refusal_answer(blocked_reason))]
        )
    elif not retrieval["strong_context"]:
        no_context = _no_context_answer_for(session_factory, retrieval["retrieval_debug"])
        stream = iter([StreamDelta(kind=CONTENT_DELTA, text=no_context)])
    elif retrieval.get("prebuilt_answer"):
        # Câu trả lời hệ thống đã dựng xong: không gọi LLM viết, các bước kiểm sau đó giữ nguyên.
        stream = iter([StreamDelta(kind=CONTENT_DELTA, text=retrieval["prebuilt_answer"])])
    else:
        stream = stream_answer_deltas_with_llm(
            request.message,
            contexts,
            history=turn.history,
            budget=budget,
            reasoning_effort=request.reasoning_effort,
            user_context=turn.user_context,
        )

    try:
        for delta in stream:
            if delta.kind == REASONING_DELTA:
                if reasoning_enabled:
                    state.reasoning_parts.append(delta.text)
                    yield _ndjson({"type": "reasoning", "content": delta.text})
            else:
                if ttft_ms is None:
                    ttft_ms = turn.elapsed_ms()
                state.deltas.append(delta.text)
                yield _ndjson({"type": "delta", "content": delta.text})
    except LLMStreamError as exc:
        # LLM lỗi sau khi đã stream một phần: báo lỗi cho client thay vì nối
        # thêm câu trả lời dự phòng vào phần text đã phát ra. Event `error` phát
        # sau khi lưu (bên dưới). Chi tiết lỗi chỉ ghi log.
        logger.warning(
            "chat %s: LLM stream interrupted after %d delta(s): %s",
            turn.request_id,
            len(state.deltas),
            describe_error(exc.__cause__ or exc),
        )
        stream_error = exc
    finally:
        # Client ngắt (GeneratorExit tại yield): đóng stream LLM ngay, không sinh tiếp.
        close_stream = getattr(stream, "close", None)
        if close_stream is not None:
            close_stream()

    generate_step = {
        "step": "generate",
        "status": "done",
        "detail": {},
        "elapsed_ms": round((time.perf_counter() - generate_started) * 1000),
    }
    state.steps_log.append(generate_step)

    raw_answer = "".join(state.deltas)
    if stream_error is not None:
        # Phần text nửa vời chưa qua kiểm tra trích dẫn nên không được lưu.
        answer = ""
        answer_status = ERROR
        sources = []
        state.sources = sources
    else:
        answer = _normalize_answer_citations(raw_answer, contexts) if contexts else raw_answer
        if contexts:
            answer_status, replace = classify_answer(answer, contexts)
            if replace:
                # QT1: không còn trích dẫn hợp lệ → thay câu đã hiển thị bằng câu không đủ căn cứ.
                answer = _no_context_answer_for(session_factory, state.retrieval_debug)
                yield _ndjson({"type": "replace", "content": answer, "answer_status": answer_status})
        if is_refusal(answer):
            # Câu từ chối không kèm nguồn (RAG-22); contexts vẫn lưu để debug.
            sources = []
            state.sources = sources
        if answer_status == ANSWERED:
            # Câu hỏi liên quan đang sinh nền; chạy thử sau `done`, chỉ câu đạt được phát.
            if state.retrieval_debug is not None and related_debug:
                state.retrieval_debug = {**state.retrieval_debug, "related": related_debug}
            # QT5: khuyến cáo nối bằng code, thành delta nội dung cuối cùng trước `done`; cũng là
            # phần được lưu vào tin nhắn và bộ nhớ đệm nên trúng đệm phát lại nguyên văn.
            advisory = build_advisory(request.message, contexts, answer_status)
            if advisory:
                answer += advisory
                yield _ndjson({"type": "delta", "content": advisory})

    if answer_status != ANSWERED:
        # Câu trả lời bị thay, bị từ chối hoặc lỗi stream: bỏ kết quả sinh nền, không chạy thử.
        related_future = None

    reasoning_text = "".join(state.reasoning_parts)
    assistant_metadata: dict[str, Any] = {
        "sources": _serialize_sources(sources),
        "steps": state.steps_log,
    }
    if reasoning_text:
        assistant_metadata["reasoning"] = reasoning_text
    if stream_error is not None:
        assistant_metadata["error"] = _chat_error_metadata("llm_stream", turn, stream_error)
    # Lưu trước event kết thúc: client nhận `done`/`error` là hội thoại đã có câu trả lời.
    state.saved = True
    _save_chat_answer_logged(
        session_factory,
        turn,
        answer=answer,
        assistant_metadata=assistant_metadata,
        contexts=contexts,
        retrieval_debug=state.retrieval_debug,
        answer_status=answer_status,
        rewritten_question=retrieval.get("rewritten_query"),
        ttft_ms=ttft_ms,
    )

    def store_cache(related_questions: list[str]) -> None:
        if cache_epochs is not None and answer_status == ANSWERED and sources:
            _store_cached_answer(
                session_factory, turn, request.message, retrieval.get("rewritten_query") or "", answer, sources,
                related_questions, cache_epochs,
            )

    if related_future is None:
        store_cache([])
    if stream_error is not None:
        # Event `error` là event kết thúc; client giữ phần text đã stream và
        # hiển thị nút thử lại, không ghi đè bằng `done`.
        yield _ndjson(_chat_error_event(CHAT_LLM_STREAM_ERROR_DETAIL, turn))
        return
    yield _ndjson({
        "type": "done",
        "answer": answer,
        "sources": sources,
        "conversation_id": turn.conversation_id,
        "reasoning": reasoning_text or None,
        "steps": state.steps_log,
        "answer_status": answer_status,
        "related_questions": [],
        "related_pending": related_future is not None,
        "from_cache": False,
        "message_id": turn.assistant_message_id,
    })
    if related_future is not None:
        yield from _verify_generated_related(
            turn, session_factory, request.message, answer, related_future, on_verified=store_cache
        )


@dataclass(frozen=True)
class _RelatedPick:
    """Một đoạn đã bốc, kèm hạng gốc trong tập để bốc."""

    chunk: dict
    rank: int


def _related_candidates(
    question: str,
    related_pool: list[dict],
    budget: LLMBudget | None,
    trace: dict[str, Any] | None = None,
) -> list[str]:
    """Bốc đoạn từ tập để bốc rồi sinh câu hỏi liên quan; tắt chạy thử thì không có câu nào.

    ``trace`` (nếu truyền vào) nhận khối ``retrieval_debug.related``: số đoạn trước lọc, số đoạn
    còn lại sau lọc/loại trùng, và các đoạn đã bốc kèm hạng gốc + câu hỏi ghép theo vị trí.
    """
    picked = _pick_related(related_pool, trace)
    if not picked:
        return []
    candidates, picked_trace = _generate_related(question, picked, budget)
    if trace is not None:
        trace["picked"] = picked_trace
    return candidates


def _pick_related(
    related_pool: list[dict], trace: dict[str, Any] | None = None
) -> list[_RelatedPick]:
    """Bốc đoạn để sinh câu hỏi liên quan, mỗi đoạn mang hạng gốc trong tập để bốc.

    Tắt chạy thử thì không bốc và không ghi vết. ``trace`` nhận số đoạn trước lọc, sau lọc/loại
    trùng và ``picked`` rỗng (điền sau khi sinh xong).
    """
    if not settings.related_check_enabled:
        return []
    pool = list(related_pool or [])
    eligible = eligible_related_chunks(pool)
    if trace is not None:
        trace.update({"pool_size": len(pool), "eligible": len(eligible), "picked": []})
    picked = pick_related_chunks_with_ranks(pool, settings.related_questions_count)
    return [_RelatedPick(chunk=chunk, rank=rank) for rank, chunk in picked]


def _generate_related(
    question: str, picked: list[_RelatedPick], budget: LLMBudget | None
) -> tuple[list[str], list[dict]]:
    """Sinh câu hỏi từ các đoạn đã bốc; trả câu hỏi và vết ``picked`` (ghép câu theo vị trí)."""
    candidates = generate_related_questions(question, [pick.chunk for pick in picked], budget=budget)
    picked_trace = [
        {"chunk_id": pick.chunk.get("chunk_id"), "rank": pick.rank, "question": candidate}
        for pick, candidate in zip(picked, candidates)
    ]
    return candidates, picked_trace


def _submit_related_generation(
    question: str, picked: list[_RelatedPick], budget: LLMBudget | None
) -> Future[tuple[list[str], list[dict]]]:
    """Chạy ``_generate_related`` trong luồng nền; luồng tự kết thúc dù kết quả bị bỏ."""
    executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="related-generate")
    try:
        return executor.submit(_generate_related, question, picked, budget)
    finally:
        executor.shutdown(wait=False)


def _verify_generated_related(
    turn: _ChatTurn,
    session_factory: Callable[[], Session],
    question: str,
    answer: str,
    future: Future[tuple[list[str], list[dict]]],
    on_verified: Callable[[list[str]], None] | None = None,
) -> Iterator[str]:
    """Sau `done`: chờ lời gọi sinh nền rồi chạy thử; cả hai dùng chung hạn chạy thử câu hỏi liên quan."""
    deadline = time.monotonic() + settings.related_check_deadline_seconds
    turn.release_slot()
    try:
        candidates, picked_trace = future.result(timeout=max(0.0, deadline - time.monotonic()))
    except FutureTimeoutError:
        logger.warning("chat %s: sinh câu hỏi liên quan quá hạn", turn.request_id)
        candidates, picked_trace = [], []
    except Exception:
        logger.exception("chat %s: không sinh được câu hỏi liên quan", turn.request_id)
        candidates, picked_trace = [], []
    yield from _verify_related(
        turn,
        session_factory,
        question,
        answer,
        candidates,
        on_verified=on_verified,
        deadline=deadline,
        related_trace={"picked": picked_trace},
    )


def _related_answer_fn(session_factory: Callable[[], Session]):
    """Một lượt chạy thử dùng đúng rag chain của route (test thay được qua ``routes.rag_chain``)."""

    def run(question, history, user_context, budget):
        return answer_once(
            question,
            chain=rag_chain,
            session_factory=session_factory,
            history=history,
            user_context=user_context,
            budget=budget,
            no_context_for=_no_context_answer_for,
            sources_info=_sources_with_document_info,
        )

    return run


def _verify_related(
    turn: _ChatTurn,
    session_factory: Callable[[], Session],
    question: str,
    answer: str,
    candidates: list[str],
    on_verified: Callable[[list[str]], None] | None = None,
    deadline: float | None = None,
    related_trace: dict[str, Any] | None = None,
) -> Iterator[str]:
    """Sau `done`: chạy thử từng câu hỏi liên quan như câu kế tiếp rồi phát event `related`.

    Nhả chỗ chat trước khi chạy thử (câu trả lời đã lưu). Client ngắt ở lần `yield` thì generator
    bị đóng và không ghi gì: tin nhắn không có câu hỏi liên quan. ``deadline`` (mốc
    ``time.monotonic``) là hạn đã tính từ trước; chạy thử chỉ dùng thời gian còn lại.
    """
    turn.release_slot()
    if deadline is None:
        deadline = time.monotonic() + settings.related_check_deadline_seconds
    remaining = deadline - time.monotonic()
    verified: list[str] = []
    if candidates and remaining > 0:
        try:
            verified = check_related(
                candidates,
                history=related_history(turn.history, question, answer),
                user_context=turn.user_context,
                answer_fn=_related_answer_fn(session_factory),
                session_factory=session_factory,
                deadline_seconds=remaining,
            )
        except Exception:
            logger.exception("chat %s: không chạy thử được câu hỏi liên quan", turn.request_id)
            verified = []
    yield _ndjson({"type": "related", "questions": verified})
    _update_related_questions(session_factory, turn, verified, related_trace)
    if on_verified is not None:
        on_verified(verified)


def _update_related_questions(
    session_factory: Callable[[], Session],
    turn: _ChatTurn,
    related: list[str],
    related_trace: dict[str, Any] | None = None,
) -> None:
    """Ghi câu hỏi liên quan đạt vào câu trả lời và bổ sung ``related.verified`` vào vết truy xuất.

    ``related_trace`` (nếu có) được gộp vào khối ``related``, ví dụ ``picked`` biết được sau khi sinh nền.
    """
    try:
        with session_factory() as session:
            if related and turn.assistant_message_id is not None:
                message = session.get(Message, turn.assistant_message_id)
                if message is not None:
                    message.related_questions = json.dumps(related, ensure_ascii=False)
            user_message = session.get(Message, turn.user_message_id)
            if user_message is not None:
                metadata = dict(user_message.message_metadata or {})
                retrieval_debug = metadata.get("retrieval_debug")
                related_debug = retrieval_debug.get("related") if isinstance(retrieval_debug, dict) else None
                if isinstance(related_debug, dict):
                    metadata["retrieval_debug"] = {
                        **retrieval_debug,
                        "related": {**related_debug, **(related_trace or {}), "verified": list(related)},
                    }
                    user_message.message_metadata = metadata
            session.commit()
    except Exception:
        logger.exception("Không lưu được câu hỏi liên quan của hội thoại %s", turn.conversation_id)


@dataclass(frozen=True)
class _ServedSuggestion:
    answer: str
    sources: list[dict]
    rewritten_question: str | None
    # Id đoạn của tập để bốc lưu cùng lượt chạy thử, theo thứ tự hạng; rỗng ở dòng cũ.
    related_pool: tuple[str, ...] = ()


def _lookup_suggestion_answer(
    session_factory: Callable[[], Session], request: ChatRequest, turn: _ChatTurn
) -> _ServedSuggestion | None:
    try:
        with session_factory() as session:
            row = find_served_answer(session, request.message, turn.history, turn.user_context)
            if row is None:
                return None
            return _ServedSuggestion(
                answer=row.answer,
                sources=row_sources(row),
                rewritten_question=row.rewritten_question,
                related_pool=tuple(row_related_pool(row)),
            )
    except Exception:
        # Tra lỗi thì trả lời như bình thường; không chặn lượt hỏi.
        logger.exception("Không tra được câu trả lời đã chạy thử")
        return None


def _stream_suggestion_answer(
    request: ChatRequest,
    turn: _ChatTurn,
    state: _ChatStreamState,
    session_factory: Callable[[], Session],
    served: _ServedSuggestion,
    budget: LLMBudget,
) -> Iterator[str]:
    """Phát câu trả lời đã chạy thử của câu hỏi gợi ý; tính như trúng đệm (lượt hỏi thật)."""
    step = {"step": "suggestion", "status": "done", "detail": {"hit": True}, "elapsed_ms": 0}
    state.steps_log.append(step)
    yield _ndjson({"type": "step", **step})
    sources = _sources_with_document_info(session_factory, served.sources)
    state.sources = sources
    ttft_ms = turn.elapsed_ms()
    state.deltas.append(served.answer)
    yield _ndjson({"type": "delta", "content": served.answer})
    # Câu trả lời đã có sẵn nên sinh câu hỏi liên quan sau khi phát nội dung, trước `done`.
    related_debug: dict[str, Any] = {}
    candidates = _served_related_candidates(session_factory, served, request.message, budget, related_debug)
    contexts = [
        {"chunk_id": source.get("chunk_id"), "text": source.get("excerpt"), "citation_id": source.get("citation_id")}
        for source in sources
    ]
    state.saved = True
    _save_chat_answer_logged(
        session_factory,
        turn,
        answer=served.answer,
        assistant_metadata={"sources": _serialize_sources(sources), "steps": state.steps_log},
        contexts=contexts,
        retrieval_debug={"related": related_debug} if related_debug else None,
        answer_status=ANSWERED,
        rewritten_question=served.rewritten_question,
        ttft_ms=ttft_ms,
        from_cache=True,
    )
    yield _ndjson({
        "type": "done",
        "answer": served.answer,
        "sources": sources,
        "conversation_id": turn.conversation_id,
        "reasoning": None,
        "steps": state.steps_log,
        "answer_status": ANSWERED,
        "related_questions": [],
        "related_pending": bool(candidates),
        "from_cache": True,
        "message_id": turn.assistant_message_id,
    })
    if candidates:
        yield from _verify_related(turn, session_factory, request.message, served.answer, candidates)


def _served_related_candidates(
    session_factory: Callable[[], Session],
    served: _ServedSuggestion,
    message: str,
    budget: LLMBudget | None,
    trace: dict[str, Any],
) -> list[str]:
    """Câu hỏi liên quan của lượt bấm: bốc từ tập để bốc đã lưu cùng câu trả lời đã chạy thử.

    Tắt chạy thử hoặc dòng cũ không lưu tập để bốc thì không có câu hỏi liên quan và không ghi
    vết. ``rank`` trong vết là vị trí trong tập đã lưu, không phải trong phần còn tải được.
    """
    if not settings.related_check_enabled or not served.related_pool:
        return []
    try:
        with session_factory() as session:
            pool = load_pool_chunks(session, list(served.related_pool))
    except Exception:
        logger.exception("Không tải được tập để bốc của câu trả lời đã chạy thử")
        return []
    candidates = _related_candidates(served.rewritten_question or message, pool, budget, trace=trace)
    positions = {chunk_id: rank for rank, chunk_id in enumerate(served.related_pool, start=1)}
    trace["pool_size"] = len(served.related_pool)
    for item in trace.get("picked") or []:
        item["rank"] = positions.get(item["chunk_id"], item["rank"])
    return candidates


def _read_cache_epochs(session_factory: Callable[[], Session]) -> dict[str, int]:
    with session_factory() as session:
        return get_cache_epochs(session)


def _lookup_cached_answer(session_factory: Callable[[], Session], prepared) -> answer_cache.CachedAnswer | None:
    context = prepared.user_context
    try:
        with session_factory() as session:
            cached = answer_cache.lookup(session, prepared.rewritten_query, context.cohort, context.major)
            session.commit()
    except Exception:
        # Đệm lỗi thì trả lời như bình thường; không chặn lượt hỏi.
        logger.exception("Không tra được bộ nhớ đệm")
        return None
    if cached is not None and not cached.sources:
        return None
    return cached


def _store_cached_answer(
    session_factory: Callable[[], Session],
    turn: _ChatTurn,
    question: str,
    rewritten_question: str,
    answer: str,
    sources: list[dict],
    related_questions: list[str],
    epochs_before: dict[str, int],
) -> None:
    context = turn.user_context
    try:
        with session_factory() as session:
            answer_cache.store(
                session,
                question_text=question,
                rewritten_question=rewritten_question,
                cohort=context.cohort,
                major=context.major,
                answer=answer,
                sources=sources,
                related_questions=related_questions,
                epochs_before=epochs_before,
            )
            session.commit()
    except Exception:
        logger.exception("Không ghi được bộ nhớ đệm cho hội thoại %s", turn.conversation_id)


def _stream_cached_answer(
    request: ChatRequest,
    turn: _ChatTurn,
    state: _ChatStreamState,
    session_factory: Callable[[], Session],
    prepared,
    cached: answer_cache.CachedAnswer,
) -> Iterator[str]:
    """Trúng đệm: bỏ qua truy xuất và LLM, phát nguyên câu trả lời đã lưu kèm nguồn dựng lại."""
    cache_step = {"step": "cache", "status": "done", "detail": {"hit": True}, "elapsed_ms": 0}
    state.steps_log.append(cache_step)
    yield _ndjson({"type": "step", **cache_step})
    sources = _sources_with_document_info(session_factory, cached.sources)
    state.sources = sources
    ttft_ms = turn.elapsed_ms()
    state.deltas.append(cached.answer)
    yield _ndjson({"type": "delta", "content": cached.answer})
    candidates = list(cached.related_questions) if settings.related_check_enabled else []
    contexts = [
        {
            "chunk_id": source.get("chunk_id"),
            "text": source.get("excerpt"),
            "citation_id": source.get("citation_id"),
        }
        for source in sources
    ]
    state.saved = True
    _save_chat_answer_logged(
        session_factory,
        turn,
        answer=cached.answer,
        assistant_metadata={"sources": _serialize_sources(sources), "steps": state.steps_log},
        contexts=contexts,
        answer_status=ANSWERED,
        rewritten_question=prepared.rewritten_query,
        ttft_ms=ttft_ms,
        from_cache=True,
    )
    yield _ndjson({
        "type": "done",
        "answer": cached.answer,
        "sources": sources,
        "conversation_id": turn.conversation_id,
        "reasoning": None,
        "steps": state.steps_log,
        "answer_status": ANSWERED,
        "related_questions": [],
        "related_pending": bool(candidates),
        "from_cache": True,
        "message_id": turn.assistant_message_id,
    })
    if candidates:
        yield from _verify_related(turn, session_factory, request.message, cached.answer, candidates)


# Hai hàm sống ở app.suggestions.answering (dùng chung với bộ chạy thử); giữ tên trong module
# route để đường stream gọi và test thay được qua ``routes._no_context_answer_for``.
_sources_with_document_info = sources_with_document_info
_no_context_answer_for = no_context_answer_for


def _finish_chat_stream(
    producer: Iterator[str],
    session_factory: Callable[[], Session],
    turn: _ChatTurn,
    state: _ChatStreamState,
    failure: Exception | None,
) -> None:
    """Pha (c) khi stream không kết thúc bình thường: client ngắt hoặc lỗi bất ngờ."""
    try:
        producer.close()
    except Exception:
        logger.exception("Không đóng được stream chat của hội thoại %s", turn.conversation_id)
    if state.saved:
        return
    state.saved = True
    state.sources = []
    assistant_metadata: dict[str, Any] = {
        "sources": [],
        "steps": state.steps_log,
    }
    reasoning_text = "".join(state.reasoning_parts)
    if reasoning_text:
        assistant_metadata["reasoning"] = reasoning_text
    if failure is None:
        assistant_metadata["interrupted"] = True
    else:
        assistant_metadata["error"] = _chat_error_metadata("internal", turn, failure)
    _save_chat_answer_logged(
        session_factory,
        turn,
        # Phần đã sinh dở dang chưa qua kiểm tra trích dẫn nên không được lưu.
        answer="",
        assistant_metadata=assistant_metadata,
        contexts=state.contexts,
        retrieval_debug=state.retrieval_debug,
        # Client tự ngắt: câu dở dang chưa qua bước kiểm nên không gán trạng thái.
        answer_status=ERROR if failure is not None else None,
    )


@router.post("/chat/stream")
def chat_stream(
    request: ChatRequest,
    http_request: Request = None,
    session_factory: Callable[[], Session] = Depends(get_session_factory),
) -> StreamingResponse:
    """Stream newline-delimited JSON events while preserving the normal chat contract.

    Event types: ``start``, ``step`` (tiến độ từng bước retrieval/generation),
    ``reasoning`` (thinking của model, khi bật cờ và model hỗ trợ), ``delta``
    (text câu trả lời), ``error`` (event kết thúc), ``done``.

    Câu hỏi được lưu trước khi stream; khi client ngắt giữa chừng, câu trả lời chưa
    qua kiểm tra trích dẫn không được lưu: tin nhắn trợ lý rỗng, ``metadata.interrupted = true``.
    """
    if not request.message.strip():
        raise HTTPException(status_code=400, detail="Message must not be empty.")

    _require_embedding_ready()
    _enforce_chat_ip_limit(http_request)
    turn = _open_chat_turn(session_factory, request, http_request)

    async def event_stream() -> AsyncIterator[str]:
        # Async generator thay vì sync generator: Starlette không đóng sync generator
        # khi client ngắt (chỉ tới lúc GC). Async generator nhận CancelledError khi
        # đang chờ thread, hoặc GeneratorExit từ `_ClosingStreamingResponse` khi đang
        # dừng ở `yield`, nên `finally` chắc chắn chạy để lưu phần đã sinh.
        state = _ChatStreamState()
        producer = _iter_chat_stream_events(request, turn, state, session_factory)
        limiter = _get_chat_stream_limiter()
        failure: Exception | None = None
        try:
            while True:
                chunk = await anyio.to_thread.run_sync(next, producer, None, limiter=limiter)
                if chunk is None:
                    break
                yield chunk
        except Exception as exc:
            # Lỗi bất ngờ trong pha (b)/(c): kết thúc bằng event `error` chung (không lộ
            # text exception); chi tiết ở log cùng mã tham chiếu, lưu ở `finally`.
            failure = exc
            logger.error(
                "chat %s: stream failed (conversation %s)",
                turn.request_id,
                turn.conversation_id,
                exc_info=exc,
            )
            yield _ndjson(_chat_error_event(CHAT_INTERNAL_ERROR_DETAIL, turn))
        finally:
            # Không yield ở đây (generator đang bị đóng). Shield để việc đóng LLM và
            # ghi DB không bị hủy theo request đã ngắt.
            with anyio.CancelScope(shield=True):
                await anyio.to_thread.run_sync(
                    _finish_chat_stream, producer, session_factory, turn, state, failure, limiter=limiter
                )

    stream_headers = {
        "X-Accel-Buffering": "no",
        "Cache-Control": "no-cache",
        CHAT_REQUEST_ID_HEADER: turn.request_id,
    }

    # Nhả khóa lượt chat khi response kết thúc: sau `finally` của event_stream (đã lưu
    # câu trả lời) nên lượt kế tiếp đọc được câu trả lời này trong history.
    return _ClosingStreamingResponse(
        event_stream(),
        media_type="application/x-ndjson",
        headers=stream_headers,
        on_close=turn.release_slot,
    )


def _ndjson(payload: dict) -> str:
    return json.dumps(payload, ensure_ascii=False) + "\n"


# ==========================================
# Lịch sử hội thoại
# ==========================================
def _serialize_conversation(conversation, message_count: int, owner: str | None = None) -> ConversationItem:
    return ConversationItem(
        id=conversation.id,
        title=conversation.title,
        message_count=message_count,
        created_at=conversation.created_at,
        updated_at=conversation.updated_at,
        owner=owner,
    )


@router.get("/conversations", response_model=ConversationListResponse)
def list_conversation_history(
    http_request: Request = None,
    limit: int = 50,
    offset: int = 0,
    session: Session = Depends(get_session),
) -> ConversationListResponse:
    """Danh sách hội thoại của sinh viên đang đăng nhập (cookie ptit_user).

    Luôn lọc theo owner của phiên — kể cả khi trình duyệt đang có cookie admin.
    """
    limit = max(1, min(limit, 200))
    offset = max(0, offset)
    client = _require_student_session(http_request, session)
    rows, total = list_conversations(session, limit=limit, offset=offset, user_id=client.owner_key)
    return ConversationListResponse(
        total=total,
        conversations=[_serialize_conversation(c, count) for c, count in rows],
    )


def _enrich_message_sources(session: Session, messages: list[Message]) -> dict[str, dict]:
    doc_ids = [
        source.get("document_id")
        for message in messages
        for source in ((message.message_metadata or {}).get("sources", []) or [])
        if isinstance(source, dict) and source.get("document_id")
    ]
    return get_document_citation_info(session, doc_ids)


def _conversation_message(
    message: Message,
    rating: str | None = None,
    doc_info: dict[str, dict] | None = None,
) -> ConversationMessage:
    """Một tin đã lưu -> ``ConversationMessage``; metadata thiếu/sai kiểu dùng mặc định."""
    # Citation/reasoning/steps được lưu trong metadata lúc sinh câu trả lời; hội
    # thoại cũ (trước khi có các trường này) trả về rỗng.
    metadata = message.message_metadata or {}
    raw_sources = metadata.get("sources", []) or []
    if doc_info:
        sources = [
            {**source, **doc_info.get(source.get("document_id") or "", {})} if isinstance(source, dict) else source
            for source in raw_sources
        ]
    else:
        sources = raw_sources
    raw_error = metadata.get("error")
    error = None
    if isinstance(raw_error, dict) and isinstance(raw_error.get("type"), str):
        request_id = raw_error.get("request_id")
        # Chỉ trả loại lỗi và mã tham chiếu; `error_class` là chi tiết nội bộ.
        error = ConversationMessageError(
            type=raw_error["type"],
            request_id=request_id if isinstance(request_id, str) else None,
        )
    return ConversationMessage(
        id=message.id,
        role=message.role,
        content=message.content,
        sources=sources,
        reasoning=metadata.get("reasoning"),
        steps=metadata.get("steps", []) or [],
        interrupted=metadata.get("interrupted") is True,
        error=error,
        answer_status=message.answer_status,
        from_cache=bool(message.from_cache),
        related_questions=_related_list(message.related_questions),
        rating=rating,
        created_at=message.created_at,
    )


def _related_list(raw: str | None) -> list[str]:
    try:
        value = json.loads(raw) if raw else []
    except ValueError:
        return []
    return [item for item in value if isinstance(item, str)] if isinstance(value, list) else []


@router.get("/conversations/{conversation_id}", response_model=ConversationDetail)
def get_conversation_detail(
    conversation_id: str,
    http_request: Request = None,
    session: Session = Depends(get_session),
) -> ConversationDetail:
    client = _require_student_session(http_request, session)
    conversation = get_owned_conversation(session, conversation_id, client.owner_key)
    if conversation is None:
        raise HTTPException(status_code=404, detail="Không tìm thấy hội thoại.")

    messages = get_conversation_messages(session, conversation_id)
    doc_info = _enrich_message_sources(session, messages)
    # Đánh giá đã gửi (CN06) để mở lại hội thoại vẫn thấy trạng thái "đã đánh giá".
    ratings = dict(
        session.execute(
            select(Feedback.message_id, Feedback.rating).where(Feedback.message_id.in_([m.id for m in messages]))
        ).all()
    ) if messages else {}
    return ConversationDetail(
        id=conversation.id,
        title=conversation.title,
        message_count=len(messages),
        created_at=conversation.created_at,
        updated_at=conversation.updated_at,
        messages=[_conversation_message(message, ratings.get(message.id), doc_info) for message in messages],
    )


@router.patch("/conversations/{conversation_id}", response_model=ConversationItem)
def rename_conversation_title(
    conversation_id: str,
    request: RenameConversationRequest,
    http_request: Request = None,
    session: Session = Depends(get_session),
) -> ConversationItem:
    client = _require_student_session(http_request, session)
    conversation = get_owned_conversation(session, conversation_id, client.owner_key)
    if conversation is None:
        raise HTTPException(status_code=404, detail="Không tìm thấy hội thoại.")
    conversation = rename_conversation(session, conversation_id, request.title.strip())
    if conversation is None:
        raise HTTPException(status_code=404, detail="Không tìm thấy hội thoại.")
    session.commit()
    messages = get_conversation_messages(session, conversation_id)
    return _serialize_conversation(conversation, len(messages))


@router.delete("/conversations")
def remove_all_conversations(
    http_request: Request = None,
    session: Session = Depends(get_session),
) -> dict[str, int]:
    """Xoá toàn bộ hội thoại của sinh viên đang đăng nhập.

    Owner lấy như ``GET /conversations``: cookie admin không đổi owner.
    """
    client = _require_student_session(http_request, session)
    deleted = delete_conversations_for_owner(session, client.owner_key)
    session.commit()
    return {"deleted": deleted}


@router.delete("/conversations/{conversation_id}")
def remove_conversation(
    conversation_id: str,
    http_request: Request = None,
    session: Session = Depends(get_session),
) -> dict[str, Any]:
    client = _require_student_session(http_request, session)
    conversation = get_owned_conversation(session, conversation_id, client.owner_key)
    if conversation is None:
        raise HTTPException(status_code=404, detail="Không tìm thấy hội thoại.")
    if not delete_conversation(session, conversation_id):
        raise HTTPException(status_code=404, detail="Không tìm thấy hội thoại.")
    session.commit()
    return {"id": conversation_id, "deleted": True}


# ==========================================
# Hội thoại toàn hệ thống (admin, phục vụ FE-13)
# ==========================================
@router.get(
    "/admin/conversations",
    response_model=ConversationListResponse,
    dependencies=[Depends(require_admin)],
)
def admin_list_conversations(
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    owner: str | None = Query(default=None),
    session: Session = Depends(get_session),
) -> ConversationListResponse:
    """Mọi hội thoại (kể cả của phiên khác và hội thoại cũ chưa có owner)."""
    rows, total = list_conversations(session, limit=limit, offset=offset, user_id=owner)
    return ConversationListResponse(
        total=total,
        conversations=[_serialize_conversation(c, count, owner=c.user_id) for c, count in rows],
    )


@router.get(
    "/admin/conversations/{conversation_id}",
    response_model=ConversationDetail,
    dependencies=[Depends(require_admin)],
)
def admin_get_conversation(
    conversation_id: str,
    session: Session = Depends(get_session),
) -> ConversationDetail:
    conversation = get_conversation(session, conversation_id)
    if conversation is None:
        raise HTTPException(status_code=404, detail="Không tìm thấy hội thoại.")

    messages = get_conversation_messages(session, conversation_id)
    doc_info = _enrich_message_sources(session, messages)
    return ConversationDetail(
        id=conversation.id,
        title=conversation.title,
        message_count=len(messages),
        created_at=conversation.created_at,
        updated_at=conversation.updated_at,
        owner=conversation.user_id,
        messages=[_conversation_message(message, doc_info=doc_info) for message in messages],
    )
