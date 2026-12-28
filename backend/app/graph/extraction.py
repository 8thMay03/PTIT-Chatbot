"""Chạy LLM trích quan hệ trên các đoạn, lưu từng kết quả vào PostgreSQL để không trả tiền hai lần.

Kết quả thô được lưu theo nội dung đoạn, mô hình và phiên bản prompt/lược đồ (bảng
``graph_extractions``). Kiểm tra lại (:func:`parse_extraction`) chạy trên bản lưu nên sửa luật kiểm
không tốn lượt gọi nào. Mỗi đoạn được ghi ngay khi xong: lượt chạy bị ngắt thì chạy tiếp phần còn lại.
"""

from __future__ import annotations

import hashlib
import logging
import threading
from collections import Counter
from collections.abc import Callable, Iterable
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass, field

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import settings
from app.db.models import Chunk, Document, GraphExtraction
from app.generation.llm import generate_query_step
from app.graph.names import name_key
from app.graph.regulation import (
    PROMPT_VERSION,
    Relation,
    build_messages,
    parse_extraction,
)
from app.guardrails import contains_prompt_injection
from app.llm import BaseLLMProvider, describe_error
from app.retrieval.validity import INACTIVE_DOCUMENT_STATUSES

logger = logging.getLogger(__name__)

MAX_OUTPUT_TOKENS = 6000
MIN_CHUNK_CHARS = 40
# Lỗi liên tiếp (sai khóa, hết hạn mức): dừng thay vì gọi hỏng cả nghìn lần.
MAX_CONSECUTIVE_ERRORS = 5
# Tiếng Việt khoảng 2,5–3 ký tự mỗi token với bộ tách token phổ biến; lấy đầu thấp để không ước thiếu.
CHARS_PER_TOKEN = 2.5


class ExtractionStopped(RuntimeError):
    """Quá nhiều lỗi liên tiếp; phần đã trích vẫn được giữ."""


@dataclass(frozen=True)
class ExtractionModel:
    """LLM kèm định danh ổn định dùng làm khóa lưu kết quả."""

    provider: BaseLLMProvider
    signature: str


@dataclass(frozen=True)
class RegulationChunk:
    id: str
    document_id: str
    parent: str
    index: int
    section_path: str
    text: str


@dataclass
class ChunkRelations:
    chunk: RegulationChunk
    relations: list[Relation]
    rejected: Counter


@dataclass
class ExtractionReport:
    chunks: list[ChunkRelations] = field(default_factory=list)
    called: int = 0
    cached: int = 0
    errors: dict[str, str] = field(default_factory=dict)
    input_tokens: int = 0
    output_tokens: int = 0

    @property
    def rejected(self) -> Counter:
        return sum((item.rejected for item in self.chunks), Counter())

    @property
    def kept(self) -> int:
        return sum(len(item.relations) for item in self.chunks)


def _file_key(name: str) -> str:
    """"Sổ tay sinh viên D26 _1_.pdf" và "Sổ tay sinh viên D26.pdf" là cùng một tài liệu."""
    stem = name.rsplit(".", 1)[0] if "." in name else name
    words = name_key(stem).split()
    return " ".join(words[:-1] if len(words) > 1 and words[-1].isdigit() and len(words[-1]) == 1 else words)


def in_scope(file_name: str | None) -> bool:
    scope = {_file_key(name) for name in settings.graph_regulation_documents.split(";") if name.strip()}
    return bool(file_name) and _file_key(file_name) in scope


def scope_document_ids(session: Session) -> list[str]:
    """Tài liệu quy chế trong phạm vi và còn hiệu lực. Tài liệu khác không bao giờ bị trích."""
    rows = session.execute(
        select(Document.id, Document.file_name)
        .where(Document.status.not_in(INACTIVE_DOCUMENT_STATUSES))
        .order_by(Document.created_at, Document.id)
    )
    return [row.id for row in rows if in_scope(row.file_name)]


def load_chunks(session: Session, document_ids: list[str]) -> list[RegulationChunk]:
    rows = session.execute(
        select(Chunk.id, Chunk.document_id, Chunk.chunk_index, Chunk.section_path, Chunk.text, Chunk.chunk_metadata)
        .where(Chunk.document_id.in_(document_ids))
        .where(Chunk.chunk_strategy == "legal")
        .order_by(Chunk.document_id, Chunk.chunk_index)
    )
    chunks = []
    for row in rows:
        metadata = row.chunk_metadata or {}
        if metadata.get("is_toc") or len(row.text.strip()) < MIN_CHUNK_CHARS or contains_prompt_injection(row.text):
            continue
        section = metadata.get("section_path") or row.section_path or ""
        chunks.append(
            RegulationChunk(row.id, row.document_id, metadata.get("parent_id") or row.id, row.chunk_index, section, row.text)
        )
    return chunks


def cache_key(chunk: RegulationChunk, model_signature: str) -> str:
    # Đoạn giống hệt nhau (parser lặp trang) chỉ gọi LLM một lần; mục nằm trong prompt nên tính vào khóa.
    parts = (PROMPT_VERSION, model_signature, chunk.section_path, chunk.text)
    return hashlib.sha256("\x1f".join(parts).encode("utf-8")).hexdigest()


def estimate_tokens(chunk: RegulationChunk) -> int:
    messages = build_messages(chunk.section_path, chunk.text)
    return round(sum(len(message["content"]) for message in messages) / CHARS_PER_TOKEN)


def cached_outputs(session: Session, keys: Iterable[str]) -> dict[str, str]:
    keys = list(keys)
    found: dict[str, str] = {}
    for start in range(0, len(keys), 500):
        query = select(GraphExtraction.id, GraphExtraction.output).where(GraphExtraction.id.in_(keys[start : start + 500]))
        found.update({row.id: row.output for row in session.execute(query)})
    return found


def extract(
    session_factory: Callable[[], Session],
    model: ExtractionModel | None,
    chunks: list[RegulationChunk],
    *,
    model_signature: str | None = None,
    workers: int = 4,
    on_progress: Callable[[int, int], None] | None = None,
) -> ExtractionReport:
    """Trích các đoạn; ``model=None`` thì chỉ đọc kết quả đã lưu, đoạn chưa có bị bỏ qua."""
    signature = model.signature if model is not None else (model_signature or "")
    keys = {chunk.id: cache_key(chunk, signature) for chunk in chunks}
    with session_factory() as session:
        outputs = cached_outputs(session, set(keys.values()))
    report = ExtractionReport()
    report.cached = sum(key in outputs for key in keys.values())
    pending = {key: chunk for chunk in chunks if (key := keys[chunk.id]) not in outputs}
    if model is not None and pending:
        _call_all(session_factory, model, pending, outputs, report, workers, on_progress)
    for chunk in chunks:
        output = outputs.get(keys[chunk.id])
        if output is not None:
            parsed = parse_extraction(output, chunk.text)
            report.chunks.append(ChunkRelations(chunk, parsed.relations, parsed.rejected))
    return report


def _call_all(session_factory, model, pending, outputs, report, workers, on_progress) -> None:
    stop = threading.Event()
    lock = threading.Lock()
    failures = 0

    def call(chunk: RegulationChunk) -> str | None:
        """None: lượt chạy đã dừng, chưa gọi LLM cho đoạn này."""
        nonlocal failures
        if stop.is_set():
            return None
        try:
            messages = build_messages(chunk.section_path, chunk.text)
            # Chép quan hệ có sẵn trong đoạn không cần suy luận; tắt đi thì nhanh và rẻ hơn nhiều lần.
            output = generate_query_step(model.provider, messages, max_tokens=MAX_OUTPUT_TOKENS, effort="none")
            if not output.strip():
                raise ValueError("LLM trả về rỗng")
        except Exception:
            # Đếm ngay trong luồng gọi để lượt kế tiếp không kịp gửi đi sau khi đã đủ lỗi.
            with lock:
                failures += 1
                if failures >= MAX_CONSECUTIVE_ERRORS:
                    stop.set()
            raise
        with lock:
            failures = 0
        return output

    queue = list(pending.items())
    with ThreadPoolExecutor(max_workers=max(1, workers), thread_name_prefix="graph-extract") as pool:
        try:
            futures = {pool.submit(call, chunk): (key, chunk) for key, chunk in queue}
            for done, future in enumerate(as_completed(futures), start=1):
                key, chunk = futures[future]
                try:
                    output = future.result()
                except Exception as exc:  # noqa: BLE001 - một đoạn lỗi không làm hỏng cả lượt
                    report.errors[chunk.id] = describe_error(exc)
                    continue
                if output is None:
                    continue
                outputs[key] = output
                report.called += 1
                report.input_tokens += estimate_tokens(chunk)
                report.output_tokens += round(len(output) / CHARS_PER_TOKEN)
                _store(session_factory, key, model.signature, chunk, output)
                if on_progress is not None:
                    on_progress(done, len(queue))
        except BaseException:
            # Ctrl+C hoặc lỗi ghi DB: không gửi tiếp các đoạn còn trong hàng đợi.
            stop.set()
            raise
    if stop.is_set():
        raise ExtractionStopped(
            f"Dừng sau {MAX_CONSECUTIVE_ERRORS} lỗi liên tiếp; {report.called} đoạn đã trích được giữ lại. "
            f"Lỗi cuối: {next(reversed(report.errors.values()))}"
        )


def _store(session_factory, key: str, signature: str, chunk: RegulationChunk, output: str) -> None:
    """Ghi ngay từng đoạn: đây là phần đã trả tiền."""
    with session_factory() as session:
        session.add(
            GraphExtraction(id=key, model=signature[:300], prompt_version=PROMPT_VERSION, chunk_id=chunk.id, output=output)
        )
        try:
            session.commit()
        except IntegrityError:
            session.rollback()  # lượt chạy khác vừa ghi cùng đoạn
