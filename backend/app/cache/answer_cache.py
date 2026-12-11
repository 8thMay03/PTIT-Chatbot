"""Bộ nhớ đệm câu trả lời có căn cứ (CN13) và hủy đệm theo tài liệu hoặc nhóm tri thức (QT6).

Khóa đệm gồm câu đã chuẩn hóa/viết lại và khóa, ngành của sinh viên: không có khóa chung
để không trả nhầm đối tượng áp dụng (QT4). Chỉ ghi đệm khi cache_epoch của các nhóm tri
thức chưa đổi từ lúc truy xuất, tức là không có lần hủy đệm nào chen vào giữa lượt hỏi.
"""

from __future__ import annotations

import hashlib
import json
import unicodedata
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta, timezone
from uuid import uuid4

from sqlalchemy import delete, select, update
from sqlalchemy.orm import Session

from app.core.config import settings
from app.db.models import AnswerCache, AnswerCacheSource, Chunk, Dataset, Document
from app.core.vn_time import VN_TZ


@dataclass(frozen=True)
class CachedAnswer:
    answer: str
    sources: list[dict]
    related_questions: list[str]


def question_key(rewritten_question: str, cohort: str, major: str) -> str:
    normalized = " ".join(unicodedata.normalize("NFC", rewritten_question).casefold().split())
    raw = f"{normalized}\x1f{cohort.strip().upper()}\x1f{major.strip().upper()}"
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def lookup(session: Session, rewritten_question: str, cohort: str, major: str) -> CachedAnswer | None:
    """Đệm còn hạn của câu này cho đúng khóa, ngành; trúng thì tăng hit_count."""
    entry = session.scalar(
        select(AnswerCache).where(AnswerCache.question_key == question_key(rewritten_question, cohort, major))
    )
    if entry is None:
        return None
    if _as_aware(entry.expires_at) <= datetime.now(timezone.utc):
        session.delete(entry)
        session.flush()
        return None
    entry.hit_count += 1
    session.flush()
    sources = _rebuild_sources(session, entry)
    try:
        related = json.loads(entry.related_questions) if entry.related_questions else []
    except ValueError:
        related = []
    return CachedAnswer(answer=entry.answer, sources=sources, related_questions=related)


def store(
    session: Session,
    *,
    question_text: str,
    rewritten_question: str,
    cohort: str,
    major: str,
    answer: str,
    sources: list[dict],
    related_questions: list[str],
    epochs_before: dict[str, int],
) -> bool:
    """Ghi đệm; trả False khi bỏ qua (không có nguồn, nhóm đã bị hủy đệm giữa lượt)."""
    chunk_ids = [source["chunk_id"] for source in sources if source.get("chunk_id")]
    if not chunk_ids:
        return False
    rows = session.execute(
        select(Chunk.id, Chunk.expiry_date, Document.expiry_date, Document.dataset_id, Dataset.cache_epoch)
        .join(Document, Chunk.document_id == Document.id)
        .join(Dataset, Document.dataset_id == Dataset.id)
        .where(Chunk.id.in_(chunk_ids))
    ).all()
    if len({row[0] for row in rows}) != len(set(chunk_ids)):
        return False
    for _, _, _, group_id, epoch in rows:
        if epochs_before.get(group_id) != epoch:
            return False

    now = datetime.now(timezone.utc)
    expiries = [
        expiry
        for _, chunk_expiry, doc_expiry, _, _ in rows
        for expiry in (chunk_expiry, doc_expiry)
        if expiry is not None
    ]
    expires_at = compute_expires_at(now, expiries)
    key = question_key(rewritten_question, cohort, major)
    session.execute(delete(AnswerCache).where(AnswerCache.question_key == key))
    entry = AnswerCache(
        id=str(uuid4()),
        question_key=key,
        question_text=question_text,
        cohort=cohort,
        major=major,
        answer=answer,
        related_questions=json.dumps(related_questions, ensure_ascii=False) if related_questions else None,
        created_at=now,
        expires_at=expires_at,
    )
    seen: set[int] = set()
    for source in sources:
        number = int(source.get("citation_id") or 0)
        if source.get("chunk_id") and number and number not in seen:
            seen.add(number)
            entry.sources.append(
                AnswerCacheSource(citation_no=number, chunk_id=source["chunk_id"], excerpt=source.get("excerpt") or "")
            )
    session.add(entry)
    session.flush()
    return True


def compute_expires_at(now: datetime, expiry_dates: list[date]) -> datetime:
    """min(now + CACHE_TTL_DAYS, 00:00 ngày sau hạn sớm nhất của các nguồn, giờ Việt Nam)."""
    expires = now + timedelta(days=settings.cache_ttl_days)
    if expiry_dates:
        earliest = min(expiry_dates) + timedelta(days=1)
        expires = min(expires, datetime.combine(earliest, time.min, tzinfo=VN_TZ).astimezone(timezone.utc))
    # CHECK expires_at > created_at: nguồn đã hết hạn thì đệm hết hạn ngay sau đó.
    return max(expires, now + timedelta(seconds=1))


def invalidate_documents(session: Session, document_ids: list[str]) -> int:
    """QT6: tăng cache_epoch của nhóm chứa các tài liệu rồi xóa đệm có nguồn thuộc chúng."""
    ids = [doc_id for doc_id in document_ids if doc_id]
    if not ids:
        return 0
    group_ids = list(session.scalars(select(Document.dataset_id).where(Document.id.in_(ids)).distinct()))
    bump_epochs(session, group_ids)
    cache_ids = select(AnswerCacheSource.cache_id).join(Chunk, AnswerCacheSource.chunk_id == Chunk.id).where(
        Chunk.document_id.in_(ids)
    )
    return session.execute(delete(AnswerCache).where(AnswerCache.id.in_(cache_ids))).rowcount or 0


def invalidate_groups(session: Session, group_ids: list[str]) -> int:
    """QT6: tăng cache_epoch của các nhóm trước, rồi xóa mọi đệm có nguồn thuộc tài liệu của nhóm."""
    ids = [group_id for group_id in group_ids if group_id]
    if not ids:
        return 0
    bump_epochs(session, ids)
    cache_ids = (
        select(AnswerCacheSource.cache_id)
        .join(Chunk, AnswerCacheSource.chunk_id == Chunk.id)
        .join(Document, Chunk.document_id == Document.id)
        .where(Document.dataset_id.in_(ids))
    )
    return session.execute(delete(AnswerCache).where(AnswerCache.id.in_(cache_ids))).rowcount or 0


def bump_epochs(session: Session, group_ids: list[str]) -> None:
    if group_ids:
        session.execute(
            update(Dataset).where(Dataset.id.in_(group_ids)).values(cache_epoch=Dataset.cache_epoch + 1)
        )
        session.flush()


def clear_all(session: Session) -> int:
    """Xóa toàn bộ đệm (đổi cấu hình thực nghiệm, Bảng 7) và tăng epoch mọi nhóm."""
    removed = session.execute(delete(AnswerCache)).rowcount or 0
    session.execute(update(Dataset).values(cache_epoch=Dataset.cache_epoch + 1))
    session.flush()
    return removed


def purge_expired(session: Session) -> int:
    return session.execute(delete(AnswerCache).where(AnswerCache.expires_at <= datetime.now(timezone.utc))).rowcount or 0


def _rebuild_sources(session: Session, entry: AnswerCache) -> list[dict]:
    """Dựng lại nguồn trích dẫn (tên văn bản, Điều/Khoản) từ đoạn gốc, giữ số [n] đã lưu."""
    from app.generation.citations import public_citations
    from app.vectordb.pgvector_store import _format_chunk_context

    chunks = {chunk.id: chunk for chunk in session.scalars(select(Chunk).where(Chunk.id.in_([s.chunk_id for s in entry.sources])))}
    sources: list[dict] = []
    for source in entry.sources:
        chunk = chunks.get(source.chunk_id)
        if chunk is None:
            continue
        citation = public_citations([_format_chunk_context(chunk, 1.0)])[0]
        citation.update(citation_id=source.citation_no, excerpt=source.excerpt)
        sources.append(citation)
    return sources


def _as_aware(value: datetime) -> datetime:
    # SQLite trả datetime không múi giờ; giá trị luôn được ghi theo UTC.
    return value if value.tzinfo is not None else value.replace(tzinfo=timezone.utc)
