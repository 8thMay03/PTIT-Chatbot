"""Lưu và tra câu trả lời đã chạy thử (bảng ``suggestion_answers``).

Một dòng là kết quả chạy thử một câu hỏi gợi ý cho một hồ sơ (khóa, ngành; cả hai rỗng = hồ sơ
trống). Dòng **cũ** khi kho tri thức đổi kể từ lúc chạy thử, đo bằng ``cache_epoch`` của nhóm
(QT6): xóa/khôi phục/chuyển tài liệu, chia lại đoạn, bật/tắt nhóm và đổi cấu hình đều tăng epoch.

- Dòng ``answered`` chụp epoch của các nhóm có nguồn trong câu trả lời: chỉ nhóm đó đổi mới làm
  câu trả lời cũ.
- Dòng khác chụp epoch của **mọi** nhóm: thêm tài liệu ở nhóm nào cũng có thể làm câu trả lời được.
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Iterable
from datetime import datetime, timedelta, timezone
from uuid import uuid4

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.db.models import Chunk, Dataset, Document, SuggestionAnswer
from app.retrieval.audience import is_mismatched
from app.retrieval.validity import is_document_valid, today_vn
from app.suggestions.answering import CHECK_ANSWERED, CHECK_ERROR, AnswerOutcome

KIND_POPULAR = "popular"
KIND_RELATED = "related"

Profile = tuple[str | None, str | None]
BLANK_PROFILE: Profile = (None, None)


def normalize_question(text: str) -> str:
    """So khớp câu hỏi gợi ý với tin nhắn: bỏ khoảng trắng thừa, giữ nguyên chữ."""
    return " ".join(str(text or "").split())


def profile_label(profile: Profile) -> str:
    cohort, major = profile
    if not cohort and not major:
        return "hồ sơ trống"
    return f"{cohort or '?'}/{major or '?'}"


def content_key(
    kind: str,
    question: str,
    profile: Profile,
    parent: tuple[str, str] | None = None,
) -> str:
    """Khóa nội dung của một lượt chạy thử; câu hỏi liên quan băm cả câu hỏi và câu trả lời cha."""
    cohort, major = profile
    payload = {
        "kind": kind,
        "question": normalize_question(question),
        "cohort": (cohort or "").strip().upper(),
        "major": (major or "").strip().upper(),
    }
    if parent is not None:
        payload["parent_question"] = parent[0]
        payload["parent_answer"] = parent[1]
    raw = json.dumps(payload, ensure_ascii=False, sort_keys=True)
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def related_parent(history: list[dict[str, str]]) -> tuple[str, str] | None:
    """Câu hỏi và câu trả lời của lượt ngay trước (hai tin cuối của history), nếu đủ cặp."""
    if len(history) < 2:
        return None
    user, assistant = history[-2], history[-1]
    if user.get("role") != "user" or assistant.get("role") != "assistant":
        return None
    return str(user.get("content") or ""), str(assistant.get("content") or "")


def current_epochs(session: Session) -> dict[str, int]:
    """cache_epoch của mọi nhóm tri thức (kể cả nhóm đang tắt)."""
    return {group_id: epoch for group_id, epoch in session.execute(select(Dataset.id, Dataset.cache_epoch))}


def _source_groups(session: Session, sources: list[dict]) -> set[str]:
    document_ids = {str(source.get("document_id")) for source in sources if source.get("document_id")}
    if not document_ids:
        return set()
    return set(session.scalars(select(Document.dataset_id).where(Document.id.in_(document_ids)).distinct()))


def epochs_snapshot(session: Session, status: str, sources: list[dict]) -> dict[str, int]:
    epochs = current_epochs(session)
    if status == CHECK_ANSWERED:
        groups = _source_groups(session, sources)
        if groups:
            return {group_id: epoch for group_id, epoch in epochs.items() if group_id in groups}
    return epochs


def is_stale(row: SuggestionAnswer, epochs_now: dict[str, int]) -> bool:
    snapshot = _load_json(row.group_epochs, {})
    if row.status != CHECK_ANSWERED and set(epochs_now) - set(snapshot):
        # Nhóm mới sinh sau lần chạy thử: có thể làm câu không trả lời được thành trả lời được.
        return True
    return any(epochs_now.get(group_id) != epoch for group_id, epoch in snapshot.items())


def save_result(
    session: Session,
    *,
    kind: str,
    key: str,
    question: str,
    profile: Profile,
    outcome: AnswerOutcome | None,
    suggested_question_id: str | None = None,
    error: str | None = None,
    related_pool: list[dict] | None = None,
) -> SuggestionAnswer:
    """Ghi (hoặc ghi đè) kết quả một lượt chạy thử; ``outcome`` None nghĩa là lỗi kỹ thuật.

    ``related_pool``: tập để bốc của lượt chạy thử. Chỉ dòng trả lời được mới lưu (lượt bấm chỉ
    phục vụ dòng đó), dưới dạng id đoạn theo thứ tự hạng, đã bỏ đoạn sai đối tượng của hồ sơ.
    """
    row = session.scalar(select(SuggestionAnswer).where(SuggestionAnswer.content_key == key))
    if row is None:
        row = SuggestionAnswer(id=str(uuid4()), content_key=key, kind=kind, attempts=0)
        session.add(row)
    cohort, major = profile
    status = outcome.check_status if outcome is not None else CHECK_ERROR
    sources = outcome.sources if outcome is not None and status == CHECK_ANSWERED else []
    row.kind = kind
    row.suggested_question_id = suggested_question_id
    row.question = normalize_question(question)
    row.cohort, row.major = cohort, major
    row.status = status
    row.reason = error if outcome is None else (outcome.answer_status if status != CHECK_ANSWERED else None)
    row.answer = outcome.answer if outcome is not None else ""
    row.sources = json.dumps(sources, ensure_ascii=False, default=str)
    row.rewritten_question = outcome.rewritten_question if outcome is not None else None
    row.related_pool = json.dumps(pool_chunk_ids(related_pool)) if status == CHECK_ANSWERED else None
    row.group_epochs = json.dumps(epochs_snapshot(session, status, sources))
    row.attempts = (row.attempts or 0) + 1 if status == CHECK_ERROR else 0
    row.created_at = datetime.now(timezone.utc)
    session.flush()
    return row


def find_fresh(session: Session, key: str) -> SuggestionAnswer | None:
    """Dòng chạy thử chưa cũ của khóa này (mọi trạng thái trừ lỗi kỹ thuật)."""
    row = session.scalar(select(SuggestionAnswer).where(SuggestionAnswer.content_key == key))
    if row is None or row.status == CHECK_ERROR or is_stale(row, current_epochs(session)):
        return None
    return row


def row_sources(row: SuggestionAnswer) -> list[dict]:
    return _load_json(row.sources, [])


def pool_chunk_ids(related_pool: list[dict] | None) -> list[str]:
    """Id đoạn của tập để bốc theo thứ tự hạng, bỏ đoạn sai đối tượng và đoạn thiếu id."""
    ids: list[str] = []
    for chunk in related_pool or []:
        chunk_id = chunk.get("chunk_id")
        if is_mismatched(chunk) or not chunk_id or str(chunk_id) in ids:
            continue
        ids.append(str(chunk_id))
    return ids


def row_related_pool(row: SuggestionAnswer) -> list[str]:
    """Id đoạn đã lưu của tập để bốc; dòng cũ (NULL) trả rỗng."""
    return [str(item) for item in _load_json(row.related_pool, []) if item]


def load_pool_chunks(session: Session, chunk_ids: list[str]) -> list[dict]:
    """Tải các đoạn của tập để bốc đã lưu trong một truy vấn, giữ thứ tự đã lưu.

    Bỏ đoạn không còn dùng được: đoạn mất, nhóm đang tắt, tài liệu đã xóa/bị thay/quá hạn (QT3),
    và đoạn của bộ chia không phải bộ đang dùng.
    """
    from app.vectordb.pgvector_store import _format_chunk_context

    if not chunk_ids:
        return []
    rows = session.execute(
        select(Chunk, Document.status, Document.expiry_date)
        .join(Document, Chunk.document_id == Document.id)
        .join(Dataset, Document.dataset_id == Dataset.id)
        .where(
            Chunk.id.in_(chunk_ids),
            Dataset.enabled.is_(True),
            Chunk.chunk_strategy == settings.chunk_strategy,
        )
    ).all()
    today = today_vn()
    usable = {
        chunk.id: _format_chunk_context(chunk, 0.0)
        for chunk, status, expiry_date in rows
        if is_document_valid(status, expiry_date, today)
    }
    return [usable[chunk_id] for chunk_id in chunk_ids if chunk_id in usable]


def delete_for_questions(session: Session, question_ids: Iterable[str]) -> None:
    ids = list(question_ids)
    if ids:
        session.execute(delete(SuggestionAnswer).where(SuggestionAnswer.suggested_question_id.in_(ids)))


def cleanup_related(session: Session, ttl_days: int) -> int:
    """Xóa dòng câu hỏi liên quan đã cũ hoặc quá ``ttl_days`` ngày."""
    cutoff = datetime.now(timezone.utc) - timedelta(days=ttl_days)
    epochs = current_epochs(session)
    removed = 0
    for row in session.scalars(select(SuggestionAnswer).where(SuggestionAnswer.kind == KIND_RELATED)):
        if _as_aware(row.created_at) < cutoff or is_stale(row, epochs):
            session.delete(row)
            removed += 1
    session.flush()
    return removed


def _as_aware(value: datetime) -> datetime:
    # SQLite trả datetime không múi giờ.
    return value if value.tzinfo is not None else value.replace(tzinfo=timezone.utc)


def _load_json(raw: str | None, default):
    try:
        value = json.loads(raw) if raw else default
    except (TypeError, ValueError):
        return default
    return value if isinstance(value, type(default)) else default
