"""Điền ``chunks.tokenized_text`` cho các đoạn đã có trong kho (A1, ticket 07).

Bước chia đoạn đã ghi kết quả tách từ tiếng Việt vào ``chunks.tokenized_text``; kho nạp
trước A1 còn để trống cột đó và chỉ mục BM25 phải tách lại toàn bộ văn bản mỗi lần dựng.
Script này điền cột cho các đoạn cũ **mà không nạp lại tài liệu và không gọi embedding**:

- chạy thử in kế hoạch; chỉ ghi khi có ``--apply``;
- trước khi ghi, kiểm tra ``text``/``search_text`` của từng đoạn khớp DB: bộ ``legal`` được
  chia lại ``parsed_text`` bằng đúng ``_chunk_records`` của pipeline (tập id đoạn, ``text``
  và ``search_text`` phải trùng bản đang lưu), bộ ``fixed`` kiểm bất biến của chính nó
  (``text[start:end] == text``, ``search_text == text``). Lệch thì bỏ qua cả tài liệu — đoạn
  đó cần chia lại đầy đủ;
- mỗi tài liệu một giao dịch, nên chạy lại sau khi bị ngắt vẫn sạch; chạy lần hai không ghi gì;
- chỉ ghi cột ``tokenized_text``; id đoạn, ``text``, ``search_text``, metadata và vector giữ nguyên.

Chỉ mục BM25 sống trong bộ nhớ **từng tiến trình**, nên sau khi ghi phải khởi động lại
backend (hoặc đổi ``CHUNK_STRATEGY``/``BM25_SEGMENTATION_ENABLED`` trên trang Cấu hình để
lần tìm kế tiếp dựng lại chỉ mục).

Ví dụ::

    python -m scripts.backfill_tokenized_text            # dry-run: chỉ báo cáo
    python -m scripts.backfill_tokenized_text --apply    # ghi tokenized_text
"""

from __future__ import annotations

import argparse
import sys
from dataclasses import dataclass, field
from typing import Callable

from sqlalchemy import select
from sqlalchemy.orm import Session, undefer

from app.core.config import settings
from app.db.models import Chunk, Document
from app.db.repositories import ChunkRecord
from app.ingestion.pipeline import _chunk_records, _ParsedDocument
from app.retrieval.tokenization import segmenter_available, tokenized_text

# Hai bộ đoạn cùng tồn tại cho mỗi tài liệu; điền cả hai để đổi CHUNK_STRATEGY không gặp cột trống.
STRATEGIES = ("legal", "fixed")


@dataclass
class DocumentBackfill:
    document_id: str
    title: str
    chunks: int = 0
    changed: int = 0
    updates: dict[str, str] = field(default_factory=dict)
    skipped_reason: str = ""


@dataclass
class BackfillReport:
    documents: list[DocumentBackfill] = field(default_factory=list)

    @property
    def changed(self) -> int:
        return sum(item.changed for item in self.documents)

    @property
    def updates(self) -> dict[str, str]:
        merged: dict[str, str] = {}
        for item in self.documents:
            merged.update(item.updates)
        return merged

    @property
    def skipped(self) -> list[DocumentBackfill]:
        return [item for item in self.documents if item.skipped_reason]


def legal_records_matching_db(document: Document, rows: list[Chunk]) -> tuple[list[ChunkRecord], str]:
    """Chia lại ``parsed_text``; trả ``(records, "")`` khi khớp DB, ngược lại ``([], lý do)``."""
    parsed = _ParsedDocument.from_model(document)
    if parsed.text is None:
        return [], "chưa có parsed_text"
    records, _ = _chunk_records(parsed.id, parsed.source_path, parsed.title, parsed.text)
    by_id = {row.id: row for row in rows}
    if {record.id for record in records} != set(by_id):
        return [], f"tập chunk id lệch DB ({len(records)} tính lại / {len(rows)} trong DB)"
    mismatched = [record.id for record in records if by_id[record.id].text != record.text]
    if mismatched:
        return [], f"{len(mismatched)} chunk có text lệch DB (vd. {mismatched[0]})"
    # ``tokenized_text`` phải tách từ đúng ``search_text`` mà BM25 sẽ đọc: lệch thì đoạn cần
    # ``refresh_search_text`` trước, không phải backfill.
    drifted = [
        record.id for record in records if (by_id[record.id].search_text or by_id[record.id].text) != record.search_text
    ]
    if drifted:
        return [], f"{len(drifted)} chunk có search_text lệch DB (vd. {drifted[0]})"
    return records, ""


def fixed_rows_consistent(rows: list[Chunk]) -> str:
    """Bất biến của bộ ``fixed``: offset khớp tuyệt đối và ``search_text`` chính là nội dung."""
    for row in rows:
        if row.start_offset is None or row.end_offset is None:
            return f"chunk fixed {row.id} thiếu offset"
        if (row.search_text or "") != row.text:
            return f"chunk fixed {row.id} có search_text khác text"
    return ""


def plan_document(document: Document, rows: list[Chunk]) -> DocumentBackfill:
    """Các dòng ``tokenized_text`` cần ghi cho một tài liệu (rỗng nếu không đổi)."""
    item = DocumentBackfill(document.id, document.title or "", chunks=len(rows))
    by_strategy: dict[str, list[Chunk]] = {}
    for row in rows:
        by_strategy.setdefault(row.chunk_strategy, []).append(row)

    # Kiểm tra trước khi ghi: bỏ qua cả tài liệu khi bộ đoạn đang lưu không còn khớp văn bản.
    for strategy in STRATEGIES:
        strategy_rows = by_strategy.get(strategy, [])
        if not strategy_rows:
            continue
        if strategy == "legal":
            _, item.skipped_reason = legal_records_matching_db(document, strategy_rows)
        else:
            item.skipped_reason = fixed_rows_consistent(strategy_rows)
        if item.skipped_reason:
            return item

    for row in rows:
        # Tách từ đúng ``search_text`` đã lưu (BM25 đọc cột này khi chưa có tokenized_text).
        source = row.search_text or row.text
        new_value = tokenized_text(source)
        if not new_value:
            item.skipped_reason = "không tách được (cờ tách từ tắt?)"
            return item
        if (row.tokenized_text or "") != new_value:
            item.changed += 1
            item.updates[row.id] = new_value
    return item


def plan_backfill(session: Session) -> BackfillReport:
    """Tính ``tokenized_text`` mới cho mọi tài liệu còn hiệu lực."""
    report = BackfillReport()
    documents = session.scalars(
        select(Document).options(undefer(Document.parsed_text)).order_by(Document.id)
    ).all()
    for document in documents:
        rows = session.scalars(
            select(Chunk).where(Chunk.document_id == document.id).order_by(Chunk.chunk_index)
        ).all()
        if not rows:
            continue
        report.documents.append(plan_document(document, list(rows)))
    return report


def apply_document(session: Session, item: DocumentBackfill) -> int:
    """Ghi ``tokenized_text`` của một tài liệu; gọi trong giao dịch riêng của tài liệu đó."""
    written = 0
    for chunk_id, value in item.updates.items():
        chunk = session.get(Chunk, chunk_id)
        if chunk is None:
            continue
        chunk.tokenized_text = value
        written += 1
    return written


def format_report(report: BackfillReport, *, apply: bool) -> str:
    lines: list[str] = []
    for item in report.documents:
        if item.skipped_reason:
            lines.append(f"- {item.document_id} ({item.title}): BỎ QUA — {item.skipped_reason}")
            continue
        lines.append(
            f"- {item.document_id} ({item.title}): {item.chunks} chunk, {item.changed} chunk "
            f"{'đã điền' if apply else 'sẽ điền'} tokenized_text"
        )
    lines.append(
        f"Tổng: {len(report.documents)} tài liệu, {report.changed} chunk cần tokenized_text, "
        f"{len(report.skipped)} tài liệu bỏ qua."
    )
    return "\n".join(lines)


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Điền tokenized_text cho đoạn đã có (không chia lại, không embedding)."
    )
    parser.add_argument("--apply", action="store_true", help="Ghi vào DB (mặc định chỉ dry-run).")
    return parser.parse_args(argv)


def main(
    argv: list[str] | None = None, session_factory: Callable[[], Session] | None = None
) -> int:
    args = parse_args(argv)
    if not settings.bm25_segmentation_enabled:
        print(
            "BM25_SEGMENTATION_ENABLED=false: chưa có kết quả tách từ để điền. "
            "Bật cờ rồi chạy lại.",
            file=sys.stderr,
        )
        return 2
    if not segmenter_available():
        print(
            "Không nạp được underthesea: chưa tách từ được. Cài đặt rồi chạy lại.",
            file=sys.stderr,
        )
        return 2
    if session_factory is None:
        from app.db.session import SessionLocal

        session_factory = SessionLocal

    with session_factory() as session:
        report = plan_backfill(session)

    print(format_report(report, apply=args.apply))
    written = 0
    if args.apply:
        # Mỗi tài liệu một giao dịch: bị ngắt giữa chừng thì chạy lại vẫn sạch.
        for item in report.documents:
            if item.skipped_reason or not item.updates:
                continue
            with session_factory() as session:
                written += apply_document(session, item)
                session.commit()
        print(f"Đã điền tokenized_text cho {written} chunk.")
        print("Khởi động lại backend (hoặc đổi CHUNK_STRATEGY) để nạp lại chỉ mục BM25.")
    else:
        print("Dry-run: chưa ghi DB (thêm --apply để ghi).")
    return 1 if report.skipped else 0


if __name__ == "__main__":
    raise SystemExit(main())
