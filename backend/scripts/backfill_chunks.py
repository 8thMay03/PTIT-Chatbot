"""Bổ sung offset, ``section_path`` cho bộ đoạn ``legal`` và đồng bộ bộ ``fixed`` theo ``FIXED_CHUNKS_ENABLED``.

"Chia lại đoạn toàn kho" nhúng lại cả bộ ``legal``; script này không nhúng lại bộ
``legal`` mà:

- định vị **chính các đoạn legal đang lưu** trong ``documents.extracted_text`` (không chia
  lại), chỉ ``UPDATE`` đoạn có offset/``section_path`` khác giá trị hiện tại và nội dung
  không đổi; ``embedding``/``embedding_signature`` giữ nguyên;
- cờ ``FIXED_CHUNKS_ENABLED`` bật (chạy thực nghiệm): tài liệu chưa có đoạn ``fixed`` thì
  chia cửa sổ cố định và nhúng bằng mô hình đang chạy (có ``embedding_signature``);
- cờ tắt (mặc định, ADR 0002): xóa mọi đoạn ``fixed`` của mọi tài liệu, kể cả tài liệu
  không ``active``; không cần mô hình nhúng.

Offset và bộ ``fixed`` mới chỉ xử lý tài liệu ``active`` có ``extracted_text`` và đã có bộ
``legal``. Bỏ qua ``processing``/``needs_review`` (văn bản chưa duyệt hoặc mới hơn bộ legal,
offset sẽ lệch) và ``superseded`` (không dùng cho truy xuất). Mỗi tài liệu một giao dịch,
nên chạy lại sau khi bị ngắt vẫn sạch; chạy lần hai không ghi gì.

Backend đang chạy giữ chỉ mục BM25 trong bộ nhớ: sau khi ghi, khởi động lại backend để nạp lại.

Ví dụ (chạy trong container backend để dùng đúng cấu hình và mô hình nhúng)::

    python -m scripts.backfill_chunks                       # dry-run: chỉ báo cáo
    python -m scripts.backfill_chunks --apply               # ghi offset, tạo hoặc xóa bộ fixed theo cờ
    python -m scripts.backfill_chunks --apply --document-id <id>
"""

from __future__ import annotations

import argparse
from collections import Counter
from dataclasses import dataclass, field
from typing import Callable

from sqlalchemy import delete, select, update
from sqlalchemy.orm import Session, undefer

from app.core.config import settings
from app.db.models import Chunk, Document
from app.db.repositories import _chunk_model, chunk_section_path
from app.embeddings import EmbeddingModel
from app.ingestion.offsets import locate_chunks
from app.ingestion.pipeline import IngestionPipeline, _fixed_chunk_records
from app.retrieval.validity import INACTIVE_DOCUMENT_STATUSES


@dataclass
class DocumentBackfill:
    document_id: str
    title: str
    legal_chunks: int = 0
    located: int = 0
    offset_updates: dict[str, tuple[int | None, int | None, str | None, str]] = field(default_factory=dict)
    fixed_created: int = 0
    fixed_planned: int = 0


@dataclass
class BackfillReport:
    documents: list[DocumentBackfill] = field(default_factory=list)
    skipped: Counter = field(default_factory=Counter)
    # Cờ tắt: số đoạn fixed của từng tài liệu (sẽ xóa khi dry-run, đã xóa khi --apply).
    fixed_deletions: dict[str, int] = field(default_factory=dict)

    @property
    def offset_updates(self) -> int:
        return sum(len(item.offset_updates) for item in self.documents)

    @property
    def fixed_created(self) -> int:
        return sum(item.fixed_created for item in self.documents)

    @property
    def fixed_deleted(self) -> int:
        return sum(self.fixed_deletions.values())


def select_documents(
    session: Session, *, document_id: str | None, dataset_id: str | None, report: BackfillReport
) -> list[Document]:
    query = select(Document).options(undefer(Document.parsed_text)).order_by(Document.id)
    if document_id is not None:
        query = query.where(Document.id == document_id)
    if dataset_id is not None:
        query = query.where(Document.dataset_id == dataset_id)
    selected: list[Document] = []
    for document in session.scalars(query):
        if document.status in INACTIVE_DOCUMENT_STATUSES:
            report.skipped["superseded"] += 1
        elif document.status != "active":
            report.skipped[document.status] += 1
        elif document.parsed_text is None:
            report.skipped["chưa có extracted_text"] += 1
        else:
            selected.append(document)
    return selected


def plan_offsets(document: Document, legal_rows: list[Chunk]) -> DocumentBackfill:
    """Offset của các đoạn legal đang lưu (theo thứ tự tài liệu) và các dòng cần cập nhật."""
    item = DocumentBackfill(document.id, document.title or "", legal_chunks=len(legal_rows))
    spans = locate_chunks(
        document.parsed_text,
        [row.text for row in legal_rows],
        lookback=max(settings.chunk_overlap, settings.child_chunk_overlap),
    )
    for row, span in zip(legal_rows, spans):
        start, end = span if span else (None, None)
        item.located += span is not None
        section_path = chunk_section_path((row.chunk_metadata or {}).get("section_path"))
        if (row.start_offset, row.end_offset, row.section_path) != (start, end, section_path):
            item.offset_updates[row.id] = (start, end, section_path, row.text)
    return item


def apply_offsets(session: Session, item: DocumentBackfill) -> int:
    written = 0
    for chunk_id, (start, end, section_path, text) in item.offset_updates.items():
        result = session.execute(
            update(Chunk)
            .where(Chunk.id == chunk_id, Chunk.text == text)
            .values(start_offset=start, end_offset=end, section_path=section_path)
        )
        written += result.rowcount or 0
    return written


def backfill(
    session_factory: Callable[[], Session],
    pipeline: IngestionPipeline,
    *,
    apply: bool,
    document_id: str | None = None,
    dataset_id: str | None = None,
) -> BackfillReport:
    report = BackfillReport()
    with session_factory() as session:
        document_ids = [
            document.id
            for document in select_documents(session, document_id=document_id, dataset_id=dataset_id, report=report)
        ]

    for current_id in document_ids:
        # Mỗi tài liệu một giao dịch: bị ngắt giữa chừng thì chạy lại vẫn sạch.
        with session_factory() as session:
            document = session.scalar(
                select(Document).options(undefer(Document.parsed_text)).where(Document.id == current_id)
            )
            if document is None or document.status != "active" or document.parsed_text is None:
                report.skipped["đổi trạng thái trong lúc chạy"] += 1
                continue
            rows = session.scalars(
                select(Chunk).where(Chunk.document_id == current_id).order_by(Chunk.chunk_index)
            ).all()
            legal_rows = [row for row in rows if row.chunk_strategy == "legal"]
            if not legal_rows:
                report.skipped["chưa có bộ legal"] += 1
                continue
            item = plan_offsets(document, legal_rows)
            report.documents.append(item)
            has_fixed = any(row.chunk_strategy == "fixed" for row in rows)
            fixed_records, fixed_payload = (
                _fixed_chunk_records(document.id, document.source_path, document.parsed_text)
                if settings.fixed_chunks_enabled and not has_fixed
                else ([], [])
            )
            item.fixed_planned = len(fixed_records)
            if not apply:
                continue
            apply_offsets(session, item)
            if fixed_records:
                fixed_records, embeddings = pipeline._embed(fixed_records, fixed_payload)
                session.add_all(_chunk_model(record) for record in fixed_records)
                item.fixed_created = len(fixed_records)
            session.commit()
        if fixed_records and apply:
            pipeline._replace_vectors([], fixed_payload, embeddings)
    if not settings.fixed_chunks_enabled:
        delete_fixed_sets(
            session_factory, pipeline, report, apply=apply, document_id=document_id, dataset_id=dataset_id
        )
    return report


def delete_fixed_sets(
    session_factory: Callable[[], Session],
    pipeline: IngestionPipeline,
    report: BackfillReport,
    *,
    apply: bool,
    document_id: str | None,
    dataset_id: str | None,
) -> None:
    """Cờ tắt: xóa bộ ``fixed`` của mọi tài liệu (mọi trạng thái), không đụng bộ ``legal``."""
    query = select(Chunk.document_id).where(Chunk.chunk_strategy == "fixed").distinct()
    if document_id is not None:
        query = query.where(Chunk.document_id == document_id)
    if dataset_id is not None:
        query = query.join(Document, Document.id == Chunk.document_id).where(Document.dataset_id == dataset_id)
    with session_factory() as session:
        document_ids = sorted(session.scalars(query))

    for current_id in document_ids:
        in_fixed_set = (Chunk.document_id == current_id, Chunk.chunk_strategy == "fixed")
        with session_factory() as session:
            vector_ids = list(session.scalars(select(Chunk.vector_id).where(*in_fixed_set)))
            if apply:
                session.execute(delete(Chunk).where(*in_fixed_set))
                session.commit()
        report.fixed_deletions[current_id] = len(vector_ids)
        if apply:
            pipeline._replace_vectors(vector_ids, [], [])


def format_report(report: BackfillReport, *, apply: bool) -> str:
    lines: list[str] = []
    for item in report.documents:
        line = (
            f"- {item.document_id} ({item.title}): định vị {item.located}/{item.legal_chunks} đoạn legal, "
            f"{len(item.offset_updates)} đoạn cần ghi offset"
        )
        if settings.fixed_chunks_enabled:
            fixed = item.fixed_created if apply else item.fixed_planned
            line += f", {fixed} đoạn fixed {'đã tạo' if apply else 'sẽ tạo'}"
        lines.append(line)
    for current_id, count in report.fixed_deletions.items():
        lines.append(f"- {current_id}: {count} đoạn fixed {'đã xóa' if apply else 'sẽ xóa'}")
    for reason, count in sorted(report.skipped.items()):
        lines.append(f"- Bỏ qua {count} tài liệu: {reason}")
    total_legal = sum(item.legal_chunks for item in report.documents)
    located = sum(item.located for item in report.documents)
    if settings.fixed_chunks_enabled:
        fixed_total = report.fixed_created if apply else sum(i.fixed_planned for i in report.documents)
        fixed_summary = f"{fixed_total} đoạn fixed"
    else:
        fixed_summary = f"{report.fixed_deleted} đoạn fixed {'đã xóa' if apply else 'sẽ xóa'}"
    lines.append(
        f"Tổng: {len(report.documents)} tài liệu, định vị {located}/{total_legal} đoạn legal, "
        f"{report.offset_updates} đoạn cần ghi offset, {fixed_summary}."
    )
    return "\n".join(lines)


def _load_runtime_like_backend() -> None:
    """Áp cấu hình admin đã lưu (gồm ``FIXED_CHUNKS_ENABLED``) như lifespan của backend.

    Cờ bật thì nạp thêm mô hình nhúng đã chọn, để ``CHUNK_SIZE``/``CHUNK_OVERLAP`` của bộ
    fixed và chữ ký vector khớp với server; lệch chữ ký thì vector mới bị coi là của mô hình
    khác và bị loại khỏi tìm kiếm. Cờ tắt chỉ xóa đoạn nên không cần mô hình nhúng.
    """
    from app.core.config_store import load_persisted_config
    from app.core.model_profiles import load_selected_embedding_at_startup
    from app.embeddings import embedding_runtime

    load_persisted_config()
    if settings.fixed_chunks_enabled:
        load_selected_embedding_at_startup()
        embedding_runtime.warm_up()


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description=(
            "Ghi offset/section_path cho bộ legal và đồng bộ bộ fixed theo FIXED_CHUNKS_ENABLED "
            "(bật: tạo bộ fixed còn thiếu, tắt: xóa bộ fixed); không nhúng lại bộ legal."
        )
    )
    parser.add_argument("--apply", action="store_true", help="Ghi vào DB (mặc định chỉ dry-run).")
    parser.add_argument("--document-id", help="Chỉ xử lý một tài liệu.")
    parser.add_argument("--dataset-id", help="Chỉ xử lý một nhóm tri thức.")
    return parser.parse_args(argv)


def main(
    argv: list[str] | None = None,
    session_factory: Callable[[], Session] | None = None,
    embedding_model: EmbeddingModel | None = None,
) -> int:
    args = parse_args(argv)
    if session_factory is None:
        from app.db.session import SessionLocal

        session_factory = SessionLocal
    if embedding_model is None:
        _load_runtime_like_backend()
    from app.vectordb.pgvector_store import PgVectorStore

    pipeline = IngestionPipeline(embedding_model=embedding_model, vector_store=PgVectorStore(session_factory))
    report = backfill(
        session_factory, pipeline, apply=args.apply, document_id=args.document_id, dataset_id=args.dataset_id
    )
    print(format_report(report, apply=args.apply))
    if not args.apply:
        print("Dry-run: chưa ghi DB (thêm --apply để ghi).")
    elif report.offset_updates or report.fixed_created or report.fixed_deleted:
        print("Đã ghi. Khởi động lại backend để nạp lại chỉ mục BM25.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
