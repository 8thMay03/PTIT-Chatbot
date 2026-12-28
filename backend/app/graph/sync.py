"""Cập nhật đồ thị theo từng tài liệu sau khi chia đoạn, và làm nóng kết nối lúc khởi động."""

from __future__ import annotations

import logging
import socket
import threading
from collections.abc import Callable
from urllib.parse import urlparse

from sqlalchemy import select

from app.core.config import settings
from app.db.models import Document
from app.db.session import SessionLocal
from app.graph.catalog import load_programmes
from app.graph.client import GraphUnavailable, get_graph_client, is_configured
from app.graph.curriculum_names import names_cache
from app.graph.extraction import in_scope
from app.graph.regulation_search import entity_names

logger = logging.getLogger(__name__)

ProgressCallback = Callable[[int, str], None]
_REACHABLE_TIMEOUT_SECONDS = 0.5


def graph_enabled() -> bool:
    return settings.graph_curriculum_enabled or settings.graph_regulation_enabled or settings.graph_aggregate_enabled


def regulation_enabled() -> bool:
    """Pha 2 và pha 3 dùng chung một đồ thị quy chế."""
    return settings.graph_regulation_enabled or settings.graph_aggregate_enabled


def is_reachable() -> bool:
    """Thử mở cổng Bolt trong nửa giây; không kiểm tài khoản."""
    if not is_configured():
        return False
    parsed = urlparse(settings.neo4j_uri)
    try:
        with socket.create_connection((parsed.hostname or "", parsed.port or 7687), _REACHABLE_TIMEOUT_SECONDS):
            return True
    except OSError:
        return False


def documents_in_graph(document_ids: list[str]) -> list[tuple[str, str]]:
    """(id, tên tệp) của các tài liệu mà đồ thị đang bật có dùng tới."""
    if not document_ids:
        return []
    names: set[str] = set()
    if settings.graph_curriculum_enabled:
        names |= {programme.file_name for programme in load_programmes()}
    with SessionLocal() as session:
        rows = session.execute(select(Document.id, Document.file_name).where(Document.id.in_(document_ids))).all()
    return [
        (row.id, row.file_name)
        for row in rows
        if row.file_name in names or (regulation_enabled() and in_scope(row.file_name))
    ]


def schedule_document_sync(document_ids: list[str]) -> int:
    """Tạo tác vụ nền cho các tài liệu vừa chia đoạn. Trả số tác vụ; không bao giờ ném lỗi.

    Cờ tắt hoặc Neo4j không chạy thì không tạo tác vụ: ``python -m scripts.graph rebuild`` đưa đồ
    thị về đúng trạng thái khi bật lại.
    """
    try:
        if not graph_enabled():
            return 0
        targets = documents_in_graph(document_ids)
        if not targets:
            return 0
        if not is_reachable():
            logger.warning("Neo4j không chạy; bỏ qua cập nhật đồ thị cho %d tài liệu.", len(targets))
            return 0
        from app.ingestion.jobs import parse_jobs

        return sum(parse_jobs.enqueue_graph(document_id, label=name) is not None for document_id, name in targets)
    except Exception:
        logger.exception("Không tạo được tác vụ cập nhật đồ thị")
        return 0


def sync_document(document_id: str, *, on_progress: ProgressCallback | None = None) -> dict:
    """Thân tác vụ nền: thay phần của một tài liệu trong đồ thị rồi hủy câu trả lời lưu đệm."""
    from app.db.repositories import invalidate_cache_for_document_groups
    from app.graph.curriculum_store import sync_document as sync_curriculum

    client = get_graph_client()
    result: dict = {}
    if on_progress is not None:
        on_progress(10, "Đang cập nhật đồ thị tri thức")
    with SessionLocal() as session:
        if settings.graph_curriculum_enabled:
            report = sync_curriculum(client, session, document_id)
            result["relations"] = report.relations if report is not None else 0
            session.commit()
    if regulation_enabled():
        result["relations"] = result.get("relations", 0) + _sync_regulation(client, document_id, on_progress)
    with SessionLocal() as session:
        # Hủy đệm sau khi ghi xong: hủy trước thì lượt hỏi xen giữa lại lưu câu dựa trên đồ thị cũ.
        invalidate_cache_for_document_groups(session, [document_id])
        session.commit()
    names_cache.clear()
    entity_names.clear()
    return result


def _sync_regulation(client, document_id: str, on_progress: ProgressCallback | None) -> int:
    """Trích lại đoạn đã đổi rồi thay phần của tài liệu. Đoạn không đổi dùng kết quả đã lưu."""
    from app.core.model_profiles import graph_llm
    from app.graph.regulation_store import build

    with SessionLocal() as session:
        document = session.get(Document, document_id)
        if document is None or not in_scope(document.file_name):
            return 0
        model = graph_llm(session)
    if model is None:
        raise GraphUnavailable("no_extraction_model", "Chưa chọn mô hình trích quan hệ quy chế ở tab Mô hình.")

    def progress(done: int, total: int) -> None:
        if on_progress is not None:
            on_progress(10 + round(80 * done / total), f"Đang trích quan hệ {done}/{total} đoạn")

    report = build(client, SessionLocal, model, document_ids=[document_id], on_progress=progress)
    if report.extraction.errors:
        count = len(report.extraction.errors)
        raise RuntimeError(f"Không trích được {count} đoạn; đồ thị quy chế giữ bản cũ. Thử lại để chạy tiếp.")
    return report.relations


def warm_up_in_background() -> threading.Thread | None:
    """Mở kết nối và nạp danh sách tên ở luồng nền khi cờ bật, để câu đầu tiên không bị quá giờ."""
    if not graph_enabled() or not is_configured():
        return None

    def run() -> None:
        from app.graph.curriculum_answer import CurriculumAnswerer

        try:
            if settings.graph_curriculum_enabled:
                CurriculumAnswerer(SessionLocal).warm_up()
            if regulation_enabled():
                entity_names.warm_up(get_graph_client())
        except GraphUnavailable as exc:
            logger.warning("Chưa kết nối được đồ thị tri thức (%s); câu hỏi đi luồng thường.", exc.reason)

    thread = threading.Thread(target=run, name="graph-warm-up", daemon=True)
    thread.start()
    return thread
