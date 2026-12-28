"""Đọc lại đoạn gốc từ PostgreSQL cho id lấy từ Neo4j.

Neo4j có thể cũ hơn PostgreSQL vài phút, nên không đoạn nào từ đồ thị được dùng khi chưa qua đây:
tài liệu phải còn hiệu lực, nhóm tri thức đang bật, đoạn không chứa chèn lệnh, và nội dung đoạn
đúng bằng lúc dựng đồ thị (id đoạn được dùng lại sau khi chia đoạn).
"""

from __future__ import annotations

from collections.abc import Iterable

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import Chunk, Dataset, Document
from app.graph.curriculum_store import chunk_hash
from app.guardrails import contains_prompt_injection
from app.retrieval.validity import is_document_valid, today_vn
from app.vectordb.pgvector_store import _format_chunk_context


def load_evidence_chunks(
    session: Session, references: Iterable[tuple[str, str]], dataset_ids: list[str] | None = None
) -> dict[str, dict]:
    """``(id đoạn, dấu vân tay nội dung)`` → ngữ cảnh của các đoạn còn dùng được."""
    expected = dict(references)
    if not expected:
        return {}
    query = (
        select(Chunk, Document.status, Document.expiry_date)
        .join(Document, Chunk.document_id == Document.id)
        .join(Dataset, Document.dataset_id == Dataset.id)
        .where(Chunk.id.in_(expected))
        .where(Dataset.enabled.is_(True))
    )
    if dataset_ids is not None:
        query = query.where(Document.dataset_id.in_(dataset_ids))
    today = today_vn()
    found: dict[str, dict] = {}
    for chunk, status, expiry in session.execute(query):
        if not is_document_valid(status, expiry, today):
            continue
        if chunk_hash(chunk.text) != expected[chunk.id] or contains_prompt_injection(chunk.text):
            continue
        found[chunk.id] = _format_chunk_context(chunk, 0.0)
    return found
