"""API theo thiết kế Chương 2 chưa có trong baseline: CN01 (mã SV, ứng dụng vỏ), CN03 đoạn gốc,
CN04 câu hỏi phổ biến, CN06 đánh giá, CN07/CN08 metadata + phiên bản, CN09 phản hồi, CN13 đệm."""

from __future__ import annotations

from datetime import date, datetime, timezone
from typing import Literal
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field
from sqlalchemy import delete, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.cache import answer_cache
from app.core import auth, scan_flag, user_auth
from app.core.auth import require_admin
from app.core.student_identity import (
    normalize_student_code,
    parse_student_code,
    verify_shell_identity,
)
from app.db import get_session
from app.db.models import (
    Audience,
    Chunk,
    Conversation,
    Dataset,
    Document,
    Feedback,
    Message,
    SuggestedQuestion,
    User,
)
from app.db.repositories import DatasetConflict, set_default_group
from app.retrieval.bm25 import invalidate_bm25_cache
from app.suggestions import store as suggestion_store
from app.suggestions.verifier import STATUS_PASSED, STATUS_PENDING, popular_profile_results, suggestion_verifier

router = APIRouter()

LOGIN_FAILED_DETAIL = "Mã sinh viên hoặc mật khẩu không đúng."
THROTTLED_DETAIL = "Quá nhiều lần thử. Vui lòng thử lại sau ít phút."
LOGIN_REQUIRED_DETAIL = "Vui lòng đăng nhập để tiếp tục."

# Route công khai (không cần cookie admin) của module này; test_admin_auth quét danh sách.
PUBLIC_ROUTES: frozenset[tuple[str, str]] = frozenset(
    {
        ("POST", "/api/auth/student-login"),
        ("POST", "/api/auth/shell"),
        ("GET", "/api/suggested-questions"),
        ("POST", "/api/suggested-questions/{question_id}/ask"),
        ("GET", "/api/sources/{chunk_id}"),
        ("GET", "/api/sources/{chunk_id}/file"),
        ("POST", "/api/messages/{message_id}/feedback"),
    }
)


# ==========================================
# CN01 — Đăng nhập bằng mã sinh viên / ứng dụng vỏ
# ==========================================
class StudentLoginRequest(BaseModel):
    student_code: str = Field(min_length=3, max_length=20)
    password: str = Field(min_length=1, max_length=user_auth.PASSWORD_MAX_LENGTH)


class ShellIdentityRequest(BaseModel):
    student_code: str = Field(min_length=3, max_length=20)
    full_name: str = Field(min_length=1, max_length=user_auth.FULL_NAME_MAX_LENGTH)
    timestamp: int
    nonce: str = Field(min_length=16, max_length=64, pattern=r"^[A-Za-z0-9_-]+$")
    signature: str = Field(min_length=64, max_length=64)


class StudentProfile(BaseModel):
    id: str
    student_code: str | None
    full_name: str
    email: str | None = None
    role: str
    auth_source: str
    cohort: str | None = None
    major: str | None = None


class StudentSessionResponse(BaseModel):
    authenticated: bool
    user: StudentProfile | None = None


def _profile(user: User) -> StudentProfile:
    return StudentProfile(
        id=user.id,
        student_code=user.student_code,
        full_name=user.full_name,
        email=user.email,
        role=user.role,
        auth_source=user.auth_source,
        cohort=user.cohort,
        major=user.major,
    )


def _sign_in_student(response: Response, user: User) -> None:
    user.last_login_at = datetime.now(timezone.utc)
    user_auth.issue_user_cookie(response, user)


@router.post("/auth/student-login", response_model=StudentSessionResponse)
def student_login(
    payload: StudentLoginRequest,
    request: Request,
    response: Response,
    session: Session = Depends(get_session),
) -> StudentSessionResponse:
    code = normalize_student_code(payload.student_code)
    throttle_key = auth.user_login_key(request, code)
    if auth.user_login_limiter.is_blocked(throttle_key):
        raise HTTPException(status_code=429, detail=THROTTLED_DETAIL)
    user = session.scalar(select(User).where(User.student_code == code))
    if user is None or not user.password_hash:
        # Băm giả để thời gian phản hồi không lộ mã SV nào đã có tài khoản.
        user_auth.burn_password_check(payload.password)
        verified = False
    else:
        verified = user.is_active and user_auth.verify_password(payload.password, user.password_hash)
    if not verified:
        auth.user_login_limiter.record_failure(throttle_key)
        raise HTTPException(status_code=401, detail=LOGIN_FAILED_DETAIL)
    auth.user_login_limiter.clear(throttle_key)
    _sign_in_student(response, user)
    session.commit()
    return StudentSessionResponse(authenticated=True, user=_profile(user))


@router.post("/auth/shell", response_model=StudentSessionResponse)
def shell_login(
    payload: ShellIdentityRequest,
    request: Request,
    response: Response,
    session: Session = Depends(get_session),
) -> StudentSessionResponse:
    """Ứng dụng vỏ truyền danh tính đã ký; lần đầu thì tạo tài khoản auth_source=shell."""
    from app.core.config import settings

    if not settings.shell_shared_secret:
        raise HTTPException(status_code=503, detail="Chưa cấu hình SHELL_SHARED_SECRET.")
    if not verify_shell_identity(
        payload.student_code, payload.full_name, payload.timestamp, payload.nonce, payload.signature
    ):
        raise HTTPException(status_code=401, detail="Danh tính từ ứng dụng không hợp lệ hoặc đã hết hạn.")
    code = normalize_student_code(payload.student_code)
    cohort, major = parse_student_code(code)
    user = session.scalar(select(User).where(User.student_code == code))
    if user is None:
        user = User(id=str(uuid4()), student_code=code, full_name=payload.full_name.strip(), auth_source="shell")
        session.add(user)
    elif not user.is_active:
        raise HTTPException(status_code=403, detail="Tài khoản đã bị khóa.")
    user.full_name = payload.full_name.strip()
    user.cohort = user.cohort or cohort
    user.major = user.major or major
    try:
        session.flush()
    except IntegrityError as exc:
        session.rollback()
        raise HTTPException(status_code=409, detail="Mã sinh viên vừa được tạo, vui lòng thử lại.") from exc
    _sign_in_student(response, user)
    session.commit()
    return StudentSessionResponse(authenticated=True, user=_profile(user))


def current_user(request: Request, session: Session) -> User | None:
    return user_auth.resolve_user(request, session)


def require_user(request: Request, session: Session) -> User:
    user = current_user(request, session)
    if user is None:
        raise HTTPException(status_code=401, detail=LOGIN_REQUIRED_DETAIL)
    return user


def admin_user_id(session: Session) -> str:
    """Bản ghi users của quản trị viên (role=admin) cho documents.uploaded_by; tạo nếu chưa có."""
    from app.core.config import settings

    email = (settings.admin_email or "").strip().lower() or None
    user = session.scalar(select(User).where(User.role == "admin").order_by(User.created_at))
    if user is None:
        user = User(
            id=str(uuid4()), student_code="ADMIN", email=email, full_name="Quản trị viên", role="admin", auth_source="password"
        )
        session.add(user)
        session.flush()
    return user.id


# ==========================================
# CN03 — Xem đoạn gốc của nguồn trích dẫn
# ==========================================
class SourceDetail(BaseModel):
    chunk_id: str
    document_id: str
    document_title: str | None
    issued_date: date | None
    expiry_date: date | None
    source: str | None
    is_official: bool
    status: str
    section_path: str | None
    content: str


@router.get("/sources/{chunk_id}", response_model=SourceDetail)
def get_source(chunk_id: str, request: Request, session: Session = Depends(get_session)) -> SourceDetail:
    _require_chat_identity(request, session)
    row = session.execute(select(Chunk, Document).join(Document, Chunk.document_id == Document.id).where(Chunk.id == chunk_id)).first()
    if row is None:
        raise HTTPException(status_code=404, detail="Không tìm thấy đoạn trích dẫn.")
    chunk, document = row
    metadata = chunk.chunk_metadata or {}
    return SourceDetail(
        chunk_id=chunk.id,
        document_id=document.id,
        document_title=document.title or document.file_name,
        issued_date=document.issued_date,
        expiry_date=document.expiry_date,
        source=document.source,
        is_official=document.is_official,
        status=document.status,
        section_path=chunk.section_path or metadata.get("section_path"),
        # Đoạn cha (Điều đầy đủ) khi có, để sinh viên đọc đủ ngữ cảnh văn bản gốc.
        content=metadata.get("parent_text") or chunk.text,
    )


@router.get("/sources/{chunk_id}/file")
def get_source_file(chunk_id: str, request: Request, session: Session = Depends(get_session)) -> FileResponse:
    """UC03 b4: đường dẫn tới văn bản nguồn của một trích dẫn, mở xem trực tiếp."""
    from app.ingestion.uploads import resolve_source_path

    _require_chat_identity(request, session)
    row = session.execute(select(Document).join(Chunk, Chunk.document_id == Document.id).where(Chunk.id == chunk_id)).first()
    if row is None:
        raise HTTPException(status_code=404, detail="Không tìm thấy đoạn trích dẫn.")
    path = resolve_source_path(row[0].source_path)
    if path is None or not path.is_file():
        raise HTTPException(status_code=404, detail="Văn bản nguồn không còn trên máy chủ.")
    media_type = "text/plain; charset=utf-8" if path.suffix.lower() in {".md", ".txt"} else None
    return FileResponse(
        path,
        filename=path.name,
        media_type=media_type,
        content_disposition_type="inline",
        headers={"X-Content-Type-Options": "nosniff"},
    )


def _require_chat_identity(request: Request, session: Session) -> None:
    if auth.verify_admin_token(request.cookies.get(auth.ADMIN_COOKIE_NAME)) is not None:
        return
    require_user(request, session)


# ==========================================
# CN04 — Câu hỏi phổ biến
# ==========================================
class SuggestedQuestionItem(BaseModel):
    id: str
    question: str
    group_id: str | None
    # Tên nhóm tri thức cho nhãn của thẻ câu hỏi (màn S2).
    group_name: str | None = None
    source: str
    ask_count: int
    is_active: bool


class SuggestedQuestionCheck(BaseModel):
    """Kết quả chạy thử của câu hỏi phổ biến với một hồ sơ (khóa, ngành rỗng = hồ sơ trống)."""

    cohort: str | None
    major: str | None
    # answered / no_context / rejected / error / stale (đã cũ, chờ chạy lại) / None (chưa chạy)
    status: str | None
    checked_at: datetime | None


class AdminSuggestedQuestionItem(SuggestedQuestionItem):
    # pending = đang kiểm tra, passed = đạt, auto_hidden = tự ẩn (mọi câu hỏi gợi ý phải trả lời được).
    check_status: str
    check_reason: str | None = None
    checked_at: datetime | None = None
    checks: list[SuggestedQuestionCheck] = Field(default_factory=list)


class SuggestedQuestionCreate(BaseModel):
    question: str = Field(min_length=3, max_length=500)
    group_id: str | None = None
    source: Literal["faq", "frequent"] = "faq"


class SuggestedQuestionUpdate(BaseModel):
    question: str | None = Field(default=None, min_length=3, max_length=500)
    is_active: bool | None = None


def _group_names(session: Session) -> dict[str, str]:
    return dict(session.execute(select(Dataset.id, Dataset.name)).all())


def _opening_prefix(question: str) -> str:
    tokens = question.strip().casefold().split()
    return " ".join(tokens[:2]) if tokens else ""


def _diversify_by_prefix(items: list[SuggestedQuestion]) -> list[SuggestedQuestion]:
    """Giữ thứ tự ask_count giảm dần; trong mỗi mức đồng điểm, rải đều các cụm mở đầu và ưu tiên câu gọn."""
    ranked = sorted(items, key=lambda item: (-item.ask_count, len(item.question), item.question))
    result: list[SuggestedQuestion] = []
    idx = 0
    while idx < len(ranked):
        tier_score = ranked[idx].ask_count
        tier: list[SuggestedQuestion] = []
        while idx < len(ranked) and ranked[idx].ask_count == tier_score:
            tier.append(ranked[idx])
            idx += 1

        buckets: dict[str, list[SuggestedQuestion]] = {}
        for item in tier:
            buckets.setdefault(_opening_prefix(item.question), []).append(item)
        ordered_buckets = list(buckets.values())
        depth = 0
        while True:
            added = False
            for bucket in ordered_buckets:
                if depth < len(bucket):
                    result.append(bucket[depth])
                    added = True
            if not added:
                break
            depth += 1
    return result


def _select_suggested_questions(
    items: list[SuggestedQuestion],
    enabled_names: dict[str, str],
    disabled_ids: set[str],
    limit: int,
    group_id: str | None = None,
) -> list[SuggestedQuestion]:
    eligible = [item for item in items if item.group_id not in disabled_ids]
    if group_id:
        return _diversify_by_prefix([item for item in eligible if item.group_id == group_id])[:limit]

    grouped_raw: dict[str, list[SuggestedQuestion]] = {}
    ungrouped_raw: list[SuggestedQuestion] = []
    for item in eligible:
        if item.group_id and item.group_id in enabled_names:
            grouped_raw.setdefault(item.group_id, []).append(item)
        else:
            ungrouped_raw.append(item)

    grouped = {gid: _diversify_by_prefix(bucket) for gid, bucket in grouped_raw.items()}
    ordered_group_ids = sorted(
        grouped,
        key=lambda gid: (-grouped[gid][0].ask_count, enabled_names[gid].casefold()),
    )

    selected: list[SuggestedQuestion] = []
    depth = 0
    while len(selected) < limit and ordered_group_ids:
        added = False
        for gid in ordered_group_ids:
            bucket = grouped[gid]
            if depth < len(bucket):
                selected.append(bucket[depth])
                added = True
                if len(selected) >= limit:
                    break
        if not added:
            break
        depth += 1

    if len(selected) < limit and ungrouped_raw:
        selected.extend(_diversify_by_prefix(ungrouped_raw)[: limit - len(selected)])
    return selected


def _question_item(item: SuggestedQuestion, names: dict[str, str] | None = None) -> SuggestedQuestionItem:
    return SuggestedQuestionItem(
        id=item.id,
        question=item.question,
        group_id=item.group_id,
        group_name=(names or {}).get(item.group_id or ""),
        source=item.source,
        ask_count=item.ask_count,
        is_active=item.is_active,
    )


def _admin_question_item(session: Session, item: SuggestedQuestion, names: dict[str, str]) -> AdminSuggestedQuestionItem:
    return AdminSuggestedQuestionItem(
        **_question_item(item, names).model_dump(),
        check_status=item.check_status,
        check_reason=item.check_reason,
        checked_at=item.checked_at,
        checks=[SuggestedQuestionCheck(**check) for check in popular_profile_results(session, item)],
    )


def _reset_check(session: Session, item: SuggestedQuestion) -> None:
    """Đưa câu về trạng thái đang kiểm tra và bỏ mọi kết quả chạy thử cũ của nó."""
    suggestion_store.delete_for_questions(session, [item.id])
    item.check_status = STATUS_PENDING
    item.check_reason = None
    item.checked_at = None


@router.get("/suggested-questions", response_model=list[SuggestedQuestionItem])
def list_suggested_questions(limit: int = 4, group_id: str | None = None, session: Session = Depends(get_session)):
    cap = max(1, min(limit, 20))
    # Chỉ câu đã chạy thử đạt với mọi hồ sơ mới được hiện cho sinh viên.
    rows = list(
        session.scalars(
            select(SuggestedQuestion).where(
                SuggestedQuestion.is_active.is_(True), SuggestedQuestion.check_status == STATUS_PASSED
            )
        )
    )
    datasets = list(session.execute(select(Dataset.id, Dataset.name, Dataset.enabled)).all())
    enabled_names = {row.id: row.name for row in datasets if row.enabled}
    disabled_ids = {row.id for row in datasets if not row.enabled}
    all_names = {row.id: row.name for row in datasets}
    chosen = _select_suggested_questions(rows, enabled_names, disabled_ids, cap, group_id=group_id)
    return [_question_item(item, all_names) for item in chosen]


@router.post("/suggested-questions/{question_id}/ask", status_code=204)
def count_suggested_question(question_id: str, session: Session = Depends(get_session)) -> Response:
    item = session.get(SuggestedQuestion, question_id)
    if item is None or not item.is_active:
        raise HTTPException(status_code=404, detail="Không tìm thấy câu hỏi gợi ý.")
    item.ask_count += 1
    session.commit()
    return Response(status_code=204)


@router.get("/admin/suggested-questions", response_model=list[AdminSuggestedQuestionItem], dependencies=[Depends(require_admin)])
def admin_list_suggested_questions(session: Session = Depends(get_session)):
    query = select(SuggestedQuestion).order_by(SuggestedQuestion.is_active.desc(), SuggestedQuestion.ask_count.desc())
    names = _group_names(session)
    return [_admin_question_item(session, item, names) for item in session.scalars(query)]


@router.post("/admin/suggested-questions", response_model=AdminSuggestedQuestionItem, status_code=201, dependencies=[Depends(require_admin)])
def create_suggested_question(payload: SuggestedQuestionCreate, session: Session = Depends(get_session)):
    if payload.group_id and session.get(Dataset, payload.group_id) is None:
        raise HTTPException(status_code=404, detail="Không tìm thấy nhóm tri thức.")
    item = SuggestedQuestion(
        id=str(uuid4()),
        question=suggestion_store.normalize_question(payload.question),
        group_id=payload.group_id,
        source=payload.source,
        check_status=STATUS_PENDING,
    )
    session.add(item)
    session.commit()
    # Câu mới ở trạng thái đang kiểm tra, chưa hiện cho sinh viên; bộ chạy thử quét ngay.
    suggestion_verifier.wake()
    return _admin_question_item(session, item, _group_names(session))


@router.patch("/admin/suggested-questions/{question_id}", response_model=AdminSuggestedQuestionItem, dependencies=[Depends(require_admin)])
def update_suggested_question(question_id: str, payload: SuggestedQuestionUpdate, session: Session = Depends(get_session)):
    item = session.get(SuggestedQuestion, question_id)
    if item is None:
        raise HTTPException(status_code=404, detail="Không tìm thấy câu hỏi gợi ý.")
    if payload.question is not None:
        question = suggestion_store.normalize_question(payload.question)
        if question != item.question:
            item.question = question
            _reset_check(session, item)
    if payload.is_active is not None:
        item.is_active = payload.is_active
    session.commit()
    suggestion_verifier.wake()
    return _admin_question_item(session, item, _group_names(session))


@router.post(
    "/admin/suggested-questions/recheck",
    response_model=list[AdminSuggestedQuestionItem],
    dependencies=[Depends(require_admin)],
)
def recheck_all_suggested_questions(session: Session = Depends(get_session)):
    """Chạy thử lại mọi câu đang bật: bỏ kết quả cũ, về đang kiểm tra, quét ngay."""
    items = list(session.scalars(select(SuggestedQuestion).where(SuggestedQuestion.is_active.is_(True))))
    for item in items:
        _reset_check(session, item)
    session.commit()
    suggestion_verifier.wake()
    names = _group_names(session)
    return [_admin_question_item(session, item, names) for item in items]


@router.post(
    "/admin/suggested-questions/{question_id}/recheck",
    response_model=AdminSuggestedQuestionItem,
    dependencies=[Depends(require_admin)],
)
def recheck_suggested_question(question_id: str, session: Session = Depends(get_session)):
    item = session.get(SuggestedQuestion, question_id)
    if item is None:
        raise HTTPException(status_code=404, detail="Không tìm thấy câu hỏi gợi ý.")
    _reset_check(session, item)
    session.commit()
    suggestion_verifier.wake()
    return _admin_question_item(session, item, _group_names(session))


# ==========================================
# CN06 — Đánh giá câu trả lời
# ==========================================
class FeedbackRequest(BaseModel):
    rating: Literal["helpful", "not_helpful"]
    comment: str | None = Field(default=None, max_length=1000)


class FeedbackResponse(BaseModel):
    id: str
    message_id: str
    rating: str
    comment: str | None


@router.post("/messages/{message_id}/feedback", response_model=FeedbackResponse)
def submit_feedback(
    message_id: str, payload: FeedbackRequest, request: Request, session: Session = Depends(get_session)
) -> FeedbackResponse:
    """Mỗi sinh viên một đánh giá cho mỗi câu trả lời; gửi lại thì cập nhật (uq_feedback_message_user)."""
    user = require_user(request, session)
    row = session.execute(
        select(Message, Conversation).join(Conversation, Message.conversation_id == Conversation.id).where(Message.id == message_id)
    ).first()
    if row is None or row[1].user_id != user_auth.user_owner_key(user.id):
        raise HTTPException(status_code=404, detail="Không tìm thấy câu trả lời.")
    message = row[0]
    if message.role != "assistant":
        raise HTTPException(status_code=422, detail="Chỉ đánh giá được câu trả lời của chatbot.")
    comment = (payload.comment or "").strip() or None
    item = session.scalar(select(Feedback).where(Feedback.message_id == message_id, Feedback.user_id == user.id))
    if item is None:
        item = Feedback(id=str(uuid4()), message_id=message_id, user_id=user.id, rating=payload.rating, comment=comment)
        session.add(item)
    else:
        item.rating, item.comment = payload.rating, comment
    session.commit()
    return FeedbackResponse(id=item.id, message_id=message_id, rating=item.rating, comment=item.comment)


# ==========================================
# CN09 — Xem phản hồi
# ==========================================
class FeedbackListItem(BaseModel):
    message_id: str
    conversation_id: str
    question: str | None
    answer: str
    answer_status: str | None
    from_cache: bool
    rating: str | None
    comment: str | None
    student_code: str | None
    # Khóa, ngành của sinh viên và nguồn của câu trả lời cho màn xem phản hồi (A7).
    cohort: str | None = None
    major: str | None = None
    sources: list[dict] = Field(default_factory=list)
    created_at: datetime


class FeedbackListResponse(BaseModel):
    total: int
    items: list[FeedbackListItem]


@router.get("/admin/feedback", response_model=FeedbackListResponse, dependencies=[Depends(require_admin)])
def list_feedback(
    rating: Literal["helpful", "not_helpful"] | None = None,
    answer_status: Literal["answered", "out_of_scope", "injection", "no_context", "error"] | None = None,
    rated_only: bool = False,
    date_from: date | None = None,
    date_to: date | None = None,
    limit: int = 50,
    offset: int = 0,
    session: Session = Depends(get_session),
) -> FeedbackListResponse:
    """Câu trả lời kèm đánh giá (nếu có); lọc theo đánh giá, trạng thái câu trả lời, ngày."""
    query = (
        select(Message, Feedback, User)
        .outerjoin(Feedback, Feedback.message_id == Message.id)
        .outerjoin(User, Feedback.user_id == User.id)
        .where(Message.role == "assistant")
    )
    if rating is not None:
        query = query.where(Feedback.rating == rating)
    elif rated_only:
        query = query.where(Feedback.id.is_not(None))
    if answer_status is not None:
        query = query.where(Message.answer_status == answer_status)
    created_vn_date = _vn_created_date(session, Message.created_at)
    if date_from is not None:
        query = query.where(created_vn_date >= date_from)
    if date_to is not None:
        query = query.where(created_vn_date <= date_to)
    total = session.scalar(select(func.count()).select_from(query.subquery())) or 0
    rows = session.execute(query.order_by(Message.created_at.desc()).limit(max(1, min(limit, 200))).offset(max(0, offset))).all()
    items = [
        FeedbackListItem(
            message_id=message.id,
            conversation_id=message.conversation_id,
            question=_previous_question(session, message),
            answer=message.content,
            answer_status=message.answer_status,
            from_cache=message.from_cache,
            rating=feedback.rating if feedback else None,
            comment=feedback.comment if feedback else None,
            student_code=user.student_code if user else None,
            cohort=user.cohort if user else None,
            major=user.major if user else None,
            sources=_feedback_sources(message),
            created_at=message.created_at,
        )
        for message, feedback, user in rows
    ]
    return FeedbackListResponse(total=total, items=items)


def _vn_created_date(session: Session, column):
    # Postgres chuyển UTC -> giờ VN bằng timezone('Asia/Ho_Chi_Minh', ...); SQLite dùng +7 giờ.
    dialect = session.bind.dialect.name if session.bind is not None else ""
    if dialect == "sqlite":
        return func.date(column, "+7 hours")
    return func.date(func.timezone("Asia/Ho_Chi_Minh", column))


def _feedback_sources(message: Message) -> list[dict]:
    raw = (message.message_metadata or {}).get("sources") or []
    keys = ("citation_id", "chunk_id", "document_id", "document_title", "source_name", "section_path", "locator")
    return [{key: item.get(key) for key in keys} for item in raw if isinstance(item, dict)]


def _previous_question(session: Session, message: Message) -> str | None:
    return session.scalar(
        select(Message.content)
        .where(Message.conversation_id == message.conversation_id, Message.role == "user", Message.created_at <= message.created_at)
        .order_by(Message.created_at.desc())
        .limit(1)
    )


# ==========================================
# CN07 / CN08 — Metadata nghiệp vụ, xóa mềm, phiên bản
# ==========================================
class AudienceItem(BaseModel):
    cohort: str | None = Field(default=None, max_length=10)
    major: str | None = Field(default=None, max_length=100)
    chunk_id: str | None = None


class DocumentMetadataUpdate(BaseModel):
    title: str | None = Field(default=None, max_length=500)
    source: str | None = Field(default=None, max_length=255)
    is_official: bool | None = None
    is_scanned: bool | None = None
    # "manual": cờ bản scan do người đặt, thắng bộ dò ở lần parse sau.
    # "auto": bỏ cờ đặt tay, trả tài liệu về cho bộ dò tự quyết định.
    is_scanned_source: Literal["manual", "auto"] | None = None
    issued_date: date | None = None
    expiry_date: date | None = None
    clear_expiry: bool = False
    audiences: list[AudienceItem] | None = None


class DocumentMetadataResponse(BaseModel):
    id: str
    group_id: str
    title: str | None
    file_name: str | None
    source: str | None
    is_official: bool
    is_scanned: bool
    # Nguồn của cờ bản scan: "manual" (người đặt) hoặc "auto" (bộ dò, hoặc chưa xác định).
    is_scanned_source: Literal["manual", "auto"]
    issued_date: date | None
    expiry_date: date | None
    version: int
    supersedes_id: str | None
    superseded_by_id: str | None
    status: str
    uploaded_by: str | None
    audiences: list[AudienceItem]


def _metadata_payload(session: Session, document: Document) -> DocumentMetadataResponse:
    audiences = session.scalars(select(Audience).where(Audience.document_id == document.id)).all()
    superseded_by = session.scalar(
        select(Document.id).where(Document.supersedes_id == document.id)
    )
    return DocumentMetadataResponse(
        id=document.id,
        group_id=document.dataset_id,
        title=document.title,
        file_name=document.file_name,
        source=document.source,
        is_official=document.is_official,
        is_scanned=document.is_scanned,
        is_scanned_source="manual" if scan_flag.is_manual(document.document_metadata) else "auto",
        issued_date=document.issued_date,
        expiry_date=document.expiry_date,
        version=document.version,
        supersedes_id=document.supersedes_id,
        superseded_by_id=superseded_by,
        status=document.status,
        uploaded_by=document.uploaded_by,
        audiences=[AudienceItem(cohort=a.cohort, major=a.major, chunk_id=a.chunk_id) for a in audiences],
    )


def _get_document(session: Session, document_id: str) -> Document:
    document = session.get(Document, document_id)
    if document is None:
        raise HTTPException(status_code=404, detail="Không tìm thấy tài liệu.")
    return document


@router.get("/documents/{document_id}/metadata", response_model=DocumentMetadataResponse, dependencies=[Depends(require_admin)])
def get_document_metadata(document_id: str, session: Session = Depends(get_session)) -> DocumentMetadataResponse:
    return _metadata_payload(session, _get_document(session, document_id))


@router.patch("/documents/{document_id}/metadata", response_model=DocumentMetadataResponse, dependencies=[Depends(require_admin)])
def update_document_metadata(
    document_id: str, payload: DocumentMetadataUpdate, session: Session = Depends(get_session)
) -> DocumentMetadataResponse:
    document = _get_document(session, document_id)
    issued = payload.issued_date or document.issued_date
    expiry = None if payload.clear_expiry else (payload.expiry_date or document.expiry_date)
    if issued and expiry and expiry < issued:
        raise HTTPException(status_code=422, detail="Ngày hết hạn phải sau hoặc bằng ngày ban hành.")
    previous_scanned = bool(document.is_scanned)
    for field in ("title", "source", "is_official", "is_scanned", "issued_date"):
        value = getattr(payload, field)
        if value is not None:
            setattr(document, field, value.strip() if isinstance(value, str) else value)
    # Cờ bản scan: chỉ thành "đặt tay" khi người dùng **đổi** giá trị. Form sửa thông tin luôn gửi
    # ``is_scanned`` kèm mọi trường khác, nên đánh dấu đặt tay ở mọi lần lưu sẽ khóa cờ vĩnh viễn:
    # sửa mỗi tên văn bản cũng làm bộ dò thôi chạy lại cho tài liệu đó. ``is_scanned_source="auto"`
    # trả tài liệu về cho bộ dò (UC07 3a).
    if payload.is_scanned_source == scan_flag.AUTO:
        keep_manual = False
    elif payload.is_scanned_source == scan_flag.MANUAL:
        keep_manual = True
    else:
        # Không khai nguồn: đổi giá trị cờ = người đặt tay; giữ nguyên = không đụng tới nguồn.
        keep_manual = scan_flag.is_manual(document.document_metadata)
        if payload.is_scanned is not None and bool(payload.is_scanned) != previous_scanned:
            keep_manual = True
    document.document_metadata = scan_flag.with_source(document.document_metadata, manual=keep_manual)
    document.expiry_date = expiry
    if document.uploaded_by is None:
        document.uploaded_by = admin_user_id(session)
    if payload.audiences is not None:
        chunk_ids = {chunk_id for chunk_id in session.scalars(select(Chunk.id).where(Chunk.document_id == document.id))}
        session.execute(delete(Audience).where(Audience.document_id == document.id))
        for item in payload.audiences:
            if item.chunk_id and item.chunk_id not in chunk_ids:
                raise HTTPException(status_code=422, detail="Đoạn áp dụng không thuộc tài liệu này.")
            if item.cohort or item.major or item.chunk_id:
                session.add(
                    Audience(
                        id=str(uuid4()),
                        document_id=document.id,
                        chunk_id=item.chunk_id,
                        cohort=(item.cohort or "").strip().upper() or None,
                        major=(item.major or "").strip().upper() or None,
                    )
                )
    document.updated_at = datetime.now(timezone.utc)
    # Hạn, đối tượng, nguồn đổi thì câu trả lời đệm từ tài liệu này không còn đúng (QT6).
    answer_cache.invalidate_documents(session, [document.id])
    session.commit()
    invalidate_bm25_cache()
    return _metadata_payload(session, document)


@router.post("/documents/{document_id}/soft-delete", response_model=DocumentMetadataResponse, dependencies=[Depends(require_admin)])
def soft_delete_document(document_id: str, session: Session = Depends(get_session)) -> DocumentMetadataResponse:
    """Tương thích client cũ: xóa hẳn tài liệu thay vì giữ trạng thái `deleted`."""
    from app.ingestion import ingestion_pipeline
    from app.ingestion.pipeline import DocumentStateError

    document = _get_document(session, document_id)
    snapshot = _metadata_payload(session, document)
    # Đóng phiên đọc trước khi pipeline mở phiên xóa mới (tránh khóa SQLite).
    session.close()
    try:
        result = ingestion_pipeline.delete_ingested_document(document_id)
    except DocumentStateError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    if result is None:
        raise HTTPException(status_code=404, detail="Không tìm thấy tài liệu.")
    return snapshot


# ==========================================
# Nhóm tri thức — phòng ban phụ trách (QT2)
# ==========================================
class KnowledgeGroupContactUpdate(BaseModel):
    department: str | None = Field(default=None, max_length=150)
    contact: str | None = Field(default=None, max_length=255)
    is_default: bool | None = None


class KnowledgeGroupContact(BaseModel):
    id: str
    name: str
    department: str
    contact: str | None
    is_default: bool
    is_enabled: bool
    cache_epoch: int


def _group_payload(group: Dataset) -> KnowledgeGroupContact:
    return KnowledgeGroupContact(
        id=group.id,
        name=group.name,
        department=group.department,
        contact=group.contact,
        is_default=group.is_default,
        is_enabled=group.enabled,
        cache_epoch=group.cache_epoch,
    )


@router.get("/knowledge-groups", response_model=list[KnowledgeGroupContact], dependencies=[Depends(require_admin)])
def list_knowledge_groups(session: Session = Depends(get_session)):
    return [_group_payload(group) for group in session.scalars(select(Dataset).order_by(Dataset.name))]


@router.patch("/knowledge-groups/{group_id}", response_model=KnowledgeGroupContact, dependencies=[Depends(require_admin)])
def update_knowledge_group(group_id: str, payload: KnowledgeGroupContactUpdate, session: Session = Depends(get_session)):
    group = session.get(Dataset, group_id)
    if group is None:
        raise HTTPException(status_code=404, detail="Không tìm thấy nhóm tri thức.")
    if payload.department is not None:
        group.department = payload.department.strip()
    if payload.contact is not None:
        group.contact = payload.contact.strip() or None
    if payload.is_default is not None:
        try:
            # Nhóm mặc định luôn bật: nhóm đang tắt không đặt làm mặc định qua đường này được.
            set_default_group(session, group, payload.is_default)
        except DatasetConflict as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
    session.commit()
    return _group_payload(group)


# ==========================================
# CN13 — Quản lý bộ nhớ đệm
# ==========================================
class CacheClearResponse(BaseModel):
    removed: int


@router.post("/admin/cache/clear", response_model=CacheClearResponse, dependencies=[Depends(require_admin)])
def clear_answer_cache(session: Session = Depends(get_session)) -> CacheClearResponse:
    """Xóa toàn bộ đệm; dùng mỗi khi đổi cấu hình thực nghiệm (Bảng 7)."""
    removed = answer_cache.clear_all(session)
    session.commit()
    return CacheClearResponse(removed=removed)


class CacheStats(BaseModel):
    entries: int
    hits: int


@router.get("/admin/cache", response_model=CacheStats, dependencies=[Depends(require_admin)])
def answer_cache_stats(session: Session = Depends(get_session)) -> CacheStats:
    from app.db.models import AnswerCache

    entries, hits = session.execute(select(func.count(AnswerCache.id), func.coalesce(func.sum(AnswerCache.hit_count), 0))).one()
    return CacheStats(entries=entries or 0, hits=int(hits or 0))

