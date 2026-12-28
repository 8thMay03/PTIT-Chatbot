"""Ingestion in two steps: parse stores a document's Markdown, chunk indexes it.

The parse step (parser + normalization, or a manual edit) writes documents.parsed_text
and leaves existing chunks serving retrieval. The chunk step splits that stored text,
embeds the chunks and replaces the document's index. Only a full rebuild runs both.
The embed step (``embed_chunks``) only refreshes the vectors of existing chunks, e.g.
after switching the embedding model; every vector is stored with the signature of the
model that produced it.
"""

import logging
from contextlib import nullcontext
from dataclasses import dataclass, replace
from datetime import date
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import uuid4

from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import undefer

from app.core import scan_flag
from app.core.config import PROJECT_ROOT, settings
from app.db.models import Audience, Document
from app.db.models import Chunk as ChunkRow
from app.db.repositories import (
    ChunkRecord,
    DatasetConflict,
    DatasetNotFound,
    DocumentRecord,
    apply_document_move,
    delete_dataset_records,
    delete_document,
    get_document_id_by_source_path,
    get_document_identities,
    get_document_parsers,
    get_document_vector_ids,
    get_document_with_chunk_count,
    get_documents_by_ids,
    get_edited_markdown,
    list_dataset_filenames,
    replace_document_chunks,
    replace_knowledge_base,
    save_parsed_document,
    serialize_document,
    serialize_markdown,
    stale_chunk_condition,
)
from app.db.repositories import (
    adopt_unsigned_vectors as _adopt_unsigned_vectors,
)
from app.db.session import SessionLocal, init_db
from app.embeddings import (
    EmbeddingModel,
    embed_signed,
    embedding_runtime,
    runtime_embedding_model,
)
from app.ingestion.chunker import (
    Chunk,
    ParentChildChunk,
    compose_search_text,
    count_recognized_tables,
    find_table_coverage_issues,
    split_fixed,
    split_parent_child,
    split_text,
    table_row_search_index,
    table_search_body,
)
from app.ingestion.cleaner import clean_text, is_toc_heading
from app.ingestion.legal_units import legal_metadata
from app.ingestion.loaders import SourceDocument, load_documents
from app.ingestion.offsets import locate_chunks
from app.ingestion.uploads import (
    DocumentUploadError,
    delete_source_file,
    prepare_upload,
    publish_upload,
    resolve_source_path,
)
from app.parsers import (
    DocumentParseError,
    ProgressCallback,
    get_parser_name,
    read_document_text,
    resolve_parser_name,
)
from app.parsers.scanned import detect_scanned_pdf
from app.retrieval.bm25 import invalidate_bm25_cache
from app.retrieval.tokenization import tokenized_text as build_tokenized_text
from app.retrieval.validity import INACTIVE_DOCUMENT_STATUSES
from app.vectordb import VectorStore, create_vector_store

logger = logging.getLogger("app.ingestion")

# Số đoạn mỗi lần gọi mô hình khi nhúng lại: đủ nhỏ để báo tiến độ đều và commit từng phần
# (client API tự chia lô nhỏ hơn theo giới hạn từng dịch vụ).
EMBED_BATCH_SIZE = 64


class DocumentStateError(RuntimeError):
    """The document's stored state does not allow the requested step."""


@dataclass(frozen=True)
class ScanDecision:
    """Kết quả bước quyết định bản scan cho một lượt parse.

    Hai thông tin tách nhau vì chúng trả lời hai câu khác nhau, và gộp chúng bằng một ``bool``
    là nguồn của lỗi "cờ không phải bản scan không tắt OCR":

    - ``scanned``: cờ bản scan ghi lên tài liệu; ``None`` = không kết luận, giữ cờ đang có.
    - ``ocr``: chế độ OCR của **riêng lượt này**; ``None`` = theo công tắc chung. Cờ đặt tay
      "không phải bản scan" phải thành ``ocr=False`` tường minh, nếu để ``None`` thì công tắc
      chung đang bật vẫn OCR chính tệp người ta vừa khai là không cần OCR.
    """

    scanned: bool | None = None
    ocr: bool | None = None


def _manual_scan_preference(path: Path, document_id: str | None) -> bool | None:
    """Cờ bản scan admin đã đặt tay cho tài liệu sắp parse; ``None`` = chưa đặt.

    Ticket 12: "nếu quản trị viên đã đặt cờ trước khi parse thì lần parse đó dùng đúng lựa chọn
    của người". Cờ này phải được đọc **trước** bước parse vì nó quyết định cả chế độ OCR của lượt
    (bản scan do người khai cần OCR dù bộ dò thấy lớp chữ, và tệp người khai không phải scan thì
    không nên tốn thời gian OCR).
    """
    with SessionLocal() as session:
        document = session.get(Document, document_id) if document_id else None
        if document is None:
            resolved = get_document_id_by_source_path(session, _source_path(path))
            document = session.get(Document, resolved) if resolved else None
        if document is None:
            return None
        if not scan_flag.is_manual(document.document_metadata):
            return None
        return bool(document.is_scanned)


def _scan_decision_for(path: Path, document_id: str | None) -> ScanDecision:
    """Cờ bản scan và chế độ OCR của lượt parse: cờ đặt tay thắng, không có thì dùng bộ dò.

    Tắt ``SCAN_DETECTION_ENABLED`` thì không dò lớp chữ **và** không dùng cờ đặt tay để chọn chế
    độ OCR, để hành vi đúng như trước A1 (OCR theo công tắc chung) — đó là điều kiện để đo được
    "có/không tự nhận diện" trên cùng một tệp. Cờ đặt tay vẫn được giữ trên tài liệu
    (``save_parsed_document`` không ghi đè khi nhận ``None``).
    """
    if not settings.scan_detection_enabled:
        return ScanDecision()

    manual = _manual_scan_preference(path, document_id)
    if manual is not None:
        # Lựa chọn của người quyết định cả hai chiều: khai là bản scan thì OCR, khai không phải
        # thì **không** OCR dù công tắc chung đang bật.
        return ScanDecision(scanned=manual, ocr=manual)

    detected = detect_scanned_pdf(path)
    # Bộ dò chưa kết luận được (không phải PDF, hoặc đọc lỗi) thì để công tắc chung quyết định.
    return ScanDecision(scanned=detected, ocr=True if detected else None)


def dataset_dir(dataset_id: str) -> Path:
    """Thư mục chứa file nguồn của một dataset."""
    return settings.documents_path / "datasets" / dataset_id


def dataset_id_from_path(path: Path) -> str | None:
    """Suy dataset từ đường dẫn datasets/<id>/...; None nếu không phải."""
    try:
        rel = path.resolve().relative_to(settings.documents_path.resolve())
    except (OSError, ValueError):
        try:
            rel = Path(_source_path(path)).relative_to("data")
        except ValueError:
            return None
    parts = rel.parts
    if len(parts) >= 3 and parts[0] == "datasets":
        candidate = parts[1]
        if candidate and all(ch.isalnum() or ch in "-_" for ch in candidate):
            return candidate
    # Dạng source_path "data/datasets/<id>/..." khi resolve ngoài documents_path.
    try:
        posix = _source_path(path)
        pparts = Path(posix).parts
        if len(pparts) >= 4 and pparts[0] == "data" and pparts[1] == "datasets":
            return pparts[2]
    except Exception:
        return None
    return None


@dataclass(frozen=True)
class _ParsedDocument:
    """Stored parse result read before the slow embedding work, checked again after."""

    id: str
    source_path: str
    title: str
    text: str | None
    content_hash: str

    @classmethod
    def from_model(cls, document: Document) -> "_ParsedDocument":
        return cls(
            id=document.id,
            source_path=document.source_path,
            title=document.title or Path(document.source_path).stem,
            text=document.parsed_text,
            content_hash=document.content_hash,
        )


def _schedule_graph_sync(document_ids: list[str]) -> None:
    """Đoạn vừa thay: đồ thị tri thức (nếu bật) phải trỏ sang đoạn mới. Chạy nền, không ném lỗi."""
    from app.graph.sync import schedule_document_sync

    schedule_document_sync(document_ids)


class IngestionPipeline:
    def __init__(
        self,
        embedding_model: EmbeddingModel | None = None,
        vector_store: VectorStore | None = None,
    ) -> None:
        self.embedding_model = embedding_model or runtime_embedding_model
        self.vector_store = vector_store or create_vector_store()

    # ---- Full rebuild: parse + chunk every source file ----

    def ingest_documents(self) -> dict:
        init_db()
        document_records, chunk_records, chunks_payload = self.build_chunks()
        chunk_records, embeddings = self._embed(chunk_records, chunks_payload)

        with SessionLocal() as session:
            replace_knowledge_base(session, document_records, chunk_records)
            session.commit()

        if self._uses_external_store():
            self.vector_store.reset()
            if chunks_payload and embeddings:
                self.vector_store.add(chunks_payload, embeddings)

        # The next keyword search lazily rebuilds one shared in-memory BM25 index.
        invalidate_bm25_cache()
        _schedule_graph_sync([record.id for record in document_records])

        return {
            "documents": len(document_records),
            "chunks": len(chunks_payload),
            "collection": self.vector_store.collection_name,
        }

    def build_chunks(self) -> tuple[list[DocumentRecord], list[ChunkRecord], list[dict]]:
        document_records: list[DocumentRecord] = []
        chunk_records: list[ChunkRecord] = []
        chunks_payload: list[dict] = []

        with SessionLocal() as session:
            identities = get_document_identities(session)
            from app.db.models import Dataset as _Dataset

            dataset_ids = set(session.scalars(select(_Dataset.id)))
        for document in _load_sources():
            built = _records_for_document(
                document, identities=identities, known_datasets=dataset_ids
            )
            if built is None:
                continue
            record, chunks, payload = built
            document_records.append(record)
            chunk_records.extend(chunks)
            chunks_payload.extend(payload)

        return document_records, chunk_records, chunks_payload

    # ---- Parse step ----

    def parse_documents(self) -> dict:
        """Parse every source file and store its Markdown; chunks are left untouched."""
        init_db()
        documents = _load_sources()
        with SessionLocal() as session:
            identities = get_document_identities(session)
            from app.db.models import Dataset as _Dataset

            dataset_ids = set(session.scalars(select(_Dataset.id)))
            parsed = 0
            for document in documents:
                resolved = _resolve_identity(document.path, identities, dataset_ids)
                if resolved is None:
                    continue
                document_id, dataset_id = resolved
                parsed += 1
                save_parsed_document(
                    session,
                    _document_record(
                        document, document_id=document_id, dataset_id=dataset_id
                    ),
                )
            session.commit()
        return {"documents": parsed}

    def parse_upload(
        self,
        filename: str,
        content: bytes,
        *,
        dataset_id: str,
        parser_name: str | None = None,
        on_progress: ProgressCallback | None = None,
    ) -> dict:
        # Parse outside the document tree so neither a replacement nor an
        # in-progress upload can affect existing sources or a concurrent scan.
        with TemporaryDirectory(prefix="ptit-upload-") as folder:
            staged_path = prepare_upload(filename, content, Path(folder))
            return self.parse_staged_upload(
                staged_path, dataset_id=dataset_id, parser_name=parser_name, on_progress=on_progress
            )

    def parse_staged_upload(
        self,
        staged_path: Path,
        *,
        dataset_id: str,
        parser_name: str | None = None,
        on_progress: ProgressCallback | None = None,
    ) -> dict:
        """Parse a validated upload staged outside the document tree, then publish it."""
        scan = _scan_decision_for(staged_path, None)
        options: dict = {"parser_name": parser_name} if parser_name is not None else {}
        if scan.ocr is not None:
            options["ocr"] = scan.ocr
        text = read_document_text(staged_path, on_progress=on_progress, **options) or ""
        if not text.strip():
            raise DocumentParseError(f"{staged_path.name} không có nội dung văn bản.")
        if on_progress is not None:
            on_progress(96, "Đang lưu kết quả parse")
        path = dataset_dir(dataset_id) / staged_path.name
        document = SourceDocument(
            path=path,
            text=text,
            parser_name=get_parser_name(staged_path, parser_name),
            is_scanned=scan.scanned,
        )
        return self._save_parsed(document, staged_path=staged_path, dataset_id=dataset_id)

    def store_upload(
        self,
        filename: str,
        content: bytes,
        *,
        dataset_id: str,
        title: str,
        issued_date: date,
        source: str | None = None,
        is_official: bool = True,
        expiry_date: date | None = None,
        audiences: list[dict] | None = None,
        uploaded_by: str | None = None,
        is_scanned: bool | None = None,
    ) -> dict:
        """Lưu tệp và thông tin văn bản, chưa trích xuất. Admin bấm Parse sau.

        ``is_scanned``: cờ đặt tay từ form tải lên; None = để bước parse tự nhận diện.
        """
        init_db()
        cleaned_title = title.strip()
        if not cleaned_title:
            raise DocumentUploadError("Nhập tên văn bản.")
        if expiry_date is not None and expiry_date < issued_date:
            raise DocumentUploadError(
                "Ngày hết hạn phải sau hoặc bằng ngày ban hành.",
                status_code=422,
            )
        cleaned_source = (source or "").strip() or None

        with TemporaryDirectory(prefix="ptit-store-") as folder:
            staged_path = prepare_upload(filename, content, Path(folder))
            destination = dataset_dir(dataset_id) / staged_path.name
            with SessionLocal() as session:
                from app.db.models import Dataset as _Dataset

                if session.get(_Dataset, dataset_id) is None:
                    raise DatasetNotFound("Không tìm thấy nhóm tri thức.")
                if _same_name_document(session, dataset_id, staged_path.name) is not None:
                    raise DocumentStateError(
                        f"Nhóm đã có tài liệu “{staged_path.name}”. Hãy đổi tên tệp hoặc xóa bản cũ."
                    )
                size = _file_size(staged_path)
                source_path = _source_path(destination)
                record = Document(
                    id=uuid4().hex,
                    dataset_id=dataset_id,
                    source_path=source_path,
                    file_name=staged_path.name[:255],
                    title=cleaned_title[:500],
                    file_type=staged_path.suffix.lower().lstrip(".") or None,
                    content_hash=sha256(staged_path.read_bytes()).hexdigest(),
                    status="processing",
                    parsed_text=None,
                    parsed_at=None,
                    document_metadata={
                        "source": source_path,
                        "file_name": staged_path.name,
                        "size_bytes": size,
                        **({"is_scanned_source": "manual"} if is_scanned is not None else {}),
                    },
                    source=cleaned_source,
                    is_official=is_official,
                    is_scanned=bool(is_scanned),
                    issued_date=issued_date,
                    expiry_date=expiry_date,
                    uploaded_by=uploaded_by,
                )
                try:
                    with publish_upload(staged_path, destination):
                        session.add(record)
                        session.flush()
                        for item in audiences or []:
                            cohort = item.get("cohort") or None
                            major = item.get("major") or None
                            if not cohort and not major:
                                continue
                            session.add(
                                Audience(
                                    id=str(uuid4()),
                                    document_id=record.id,
                                    cohort=cohort,
                                    major=major,
                                )
                            )
                        session.commit()
                except IntegrityError as exc:
                    session.rollback()
                    raise DocumentStateError(
                        f"Nhóm đã có tài liệu “{staged_path.name}”. Hãy đổi tên tệp hoặc xóa bản cũ."
                    ) from exc
                stored = session.get(Document, record.id)
                payload = _serialize(session, stored, size)
                payload["audiences"] = [
                    {"cohort": item.get("cohort") or None, "major": item.get("major") or None}
                    for item in (audiences or [])
                    if item.get("cohort") or item.get("major")
                ]
                return payload

    def parse_path(
        self,
        path: Path,
        *,
        document_id: str | None = None,
        dataset_id: str | None = None,
        parser_name: str | None = None,
        on_progress: ProgressCallback | None = None,
    ) -> dict:
        """Parse a file on disk; a new document needs ``dataset_id``, an existing one keeps its dataset."""
        scan = _scan_decision_for(path, document_id)
        options: dict = {"parser_name": parser_name} if parser_name is not None else {}
        if scan.ocr is not None:
            # Bản scan: OCR cho riêng lượt này dù công tắc chung đang tắt. Cờ đặt tay "không phải
            # bản scan": tắt OCR cho riêng lượt này dù công tắc chung đang bật.
            options["ocr"] = scan.ocr
        text = read_document_text(path, on_progress=on_progress, **options) or ""
        if not text.strip():
            raise DocumentParseError(f"{path.name} không có nội dung văn bản.")
        if on_progress is not None:
            on_progress(96, "Đang lưu kết quả parse")
        document = SourceDocument(
            path=path,
            text=text,
            parser_name=get_parser_name(path, parser_name),
            is_scanned=scan.scanned,
        )
        return self._save_parsed(document, document_id=document_id, dataset_id=dataset_id)

    def save_markdown(self, document_id: str, text: str, *, base_hash: str | None = None) -> dict | None:
        """Replace a document's parsed Markdown with a manual edit; chunking stays separate.

        Returns the stored Markdown with its new content_hash for the editor's next save.
        """
        init_db()
        with SessionLocal() as session:
            document = session.get(Document, document_id)
            if document is None:
                return None
            if document.parsed_text is None:
                raise DocumentStateError("Tài liệu chưa có bản parse đã lưu; hãy parse lại trước khi sửa Markdown.")
            if base_hash is not None and base_hash != document.content_hash:
                raise DocumentStateError(
                    "Markdown của tài liệu đã thay đổi kể từ khi mở trình sửa; hãy tải lại rồi sửa tiếp."
                )
            content_hash = _content_hash(text)
            metadata = dict(document.document_metadata or {})
            if content_hash != document.content_hash:
                metadata["markdown_edited"] = True
            record = DocumentRecord(
                id=document.id,
                source_path=document.source_path,
                title=document.title,
                file_type=document.file_type,
                content_hash=content_hash,
                metadata=metadata,
                parsed_text=text,
            )
            stored = save_parsed_document(session, record)
            session.commit()
            session.refresh(stored)
            return serialize_markdown(stored)

    def _save_parsed(
        self,
        document: SourceDocument,
        *,
        document_id: str | None = None,
        staged_path: Path | None = None,
        dataset_id: str | None = None,
    ) -> dict:
        init_db()
        path = document.path
        with SessionLocal() as session:
            if dataset_id is not None:
                from app.db.models import Dataset as _Dataset

                if session.get(_Dataset, dataset_id) is None:
                    raise DatasetNotFound("Không tìm thấy nhóm tri thức.")
            if document_id is None:
                # A repaired source path can differ from the path that originally
                # generated the stored ID. Reuse that identity for uploads as well.
                document_id = get_document_id_by_source_path(session, _source_path(path))
                if document_id is None and staged_path is not None and dataset_id is not None:
                    # Tài liệu cùng tên của dataset có thể nằm ngoài datasets/<id>/
                    # (kho cũ ở data/raw/...): bản tải lên thay thế nó tại chỗ.
                    same_name = _same_name_document(session, dataset_id, path.name)
                    if same_name is not None:
                        document_id, stored_path = same_name
                        path = _replacement_path(stored_path, path)
                        document = replace(document, path=path)
            elif session.get(Document, document_id) is None:
                # A background parse must not recreate a document deleted while
                # the parser was running. Dataset may itself have been deleted.
                if dataset_id is not None:
                    raise DatasetNotFound("Nhóm tri thức đã bị xóa trong lúc parse; hãy tải lại danh sách.")
                raise DocumentStateError("Tài liệu đã bị xóa trong lúc parse; hãy tải lại danh sách.")
            resolved_dataset = dataset_id
            if document_id is not None and dataset_id is None:
                existing_doc = session.get(Document, document_id)
                if existing_doc is not None:
                    resolved_dataset = existing_doc.dataset_id
            if resolved_dataset is None:
                raise DocumentStateError("Tài liệu chưa thuộc nhóm tri thức nào.")
            record = _document_record(
                document,
                document_id=document_id,
                dataset_id=resolved_dataset,
                size_bytes=_file_size(staged_path or path),
            )
            stored = save_parsed_document(session, record)
            # Parsing and the DB flush have succeeded before publication.
            # A failed commit rolls back both the stored text and the source file.
            publication = publish_upload(staged_path, path) if staged_path is not None else nullcontext()
            with publication:
                session.commit()
            return _serialize(session, stored, _file_size(path))

    # ---- Chunk step ----

    def chunk_document(self, document_id: str, *, on_progress: ProgressCallback | None = None) -> dict | None:
        """Split, embed and index one document from its stored Markdown."""
        def report(value: float, message: str) -> None:
            if on_progress is not None:
                on_progress(max(0, min(99, int(value))), message)

        init_db()
        with SessionLocal() as session:
            document = session.get(Document, document_id)
            if document is None:
                return None
            parsed = _ParsedDocument.from_model(document)
        if parsed.text is None:
            raise DocumentStateError("Tài liệu chưa có bản parse đã lưu; hãy parse lại trước khi chia đoạn.")

        report(
            4,
            "Đang chia đoạn theo Chương, Điều, Khoản và theo cửa sổ cố định"
            if settings.fixed_chunks_enabled
            else "Đang chia đoạn theo Chương, Điều, Khoản",
        )
        chunk_records, chunks_payload = _document_chunk_records(parsed.id, parsed.source_path, parsed.title, parsed.text)
        report(12, f"Đã chia {_strategy_summary(chunk_records)}, đang nhúng vector")
        chunk_records, embeddings = self._embed(
            chunk_records, chunks_payload, on_progress=lambda p, m: report(12 + p * 0.8, m)
        )
        report(93, "Đang lưu chỉ mục")

        with SessionLocal() as session:
            document = _current_document(session, parsed)
            existing_ids = get_document_vector_ids(session, document_id)
            replace_document_chunks(session, document, chunk_records)
            session.commit()
            item = _serialize(session, document)

        self._replace_vectors(existing_ids, chunks_payload, embeddings)
        invalidate_bm25_cache()
        _schedule_graph_sync([document_id])
        report(99, "Đã lập chỉ mục")
        return item

    def extract_document(
        self,
        path: Path,
        *,
        document_id: str,
        parser_name: str | None = None,
        on_progress: ProgressCallback | None = None,
    ) -> dict:
        """Trích xuất tài liệu đã lưu, rồi chia đoạn và lập chỉ mục.

        Một bước nền để client theo một thanh tiến trình: parse chiếm 70% đầu,
        chia đoạn phần còn lại. Bản scan đi hết bước này như mọi tài liệu khác;
        cờ bản scan chỉ quyết định OCR của lượt parse.
        """
        def report(value: float, message: str) -> None:
            if on_progress is not None:
                on_progress(max(0, min(99, int(value))), message)

        self.parse_path(
            path,
            document_id=document_id,
            parser_name=parser_name,
            on_progress=lambda p, m: report(p * 0.7, m),
        )
        chunked = self.chunk_document(
            document_id, on_progress=lambda p, m: report(70 + p * 0.3, m)
        )
        if chunked is None:
            raise DocumentStateError("Tài liệu đã bị xóa trong lúc trích xuất.")
        return {**chunked, "indexed": True}

    def chunk_documents(self, dataset_id: str | None = None) -> dict:
        """Re-chunk every parsed document from its stored Markdown, without parsing.

        Documents indexed before parse results were stored have no Markdown to read
        and are skipped; parsing them again stores it.
        """
        init_db()
        with SessionLocal() as session:
            query = (
                select(Document)
                .options(undefer(Document.parsed_text))
                .where(Document.status.not_in(INACTIVE_DOCUMENT_STATUSES))
            )
            if dataset_id is not None:
                from app.db.models import Dataset as _Dataset

                if session.get(_Dataset, dataset_id) is None:
                    raise DatasetNotFound("Không tìm thấy nhóm tri thức.")
                query = query.where(Document.dataset_id == dataset_id)
            documents = session.scalars(query).all()
            parsed = [_ParsedDocument.from_model(item) for item in documents if item.parsed_text is not None]
            skipped = len(documents) - len(parsed)

        records_by_document: dict[str, list[ChunkRecord]] = {}
        chunk_records: list[ChunkRecord] = []
        chunks_payload: list[dict] = []
        for item in parsed:
            records, payload = _document_chunk_records(item.id, item.source_path, item.title, item.text)
            chunk_records.extend(records)
            chunks_payload.extend(payload)
        chunk_records, embeddings = self._embed(chunk_records, chunks_payload)
        for record in chunk_records:
            records_by_document.setdefault(record.document_id, []).append(record)

        # One transaction: either every document gets its new chunks or none does.
        existing_ids: list[str] = []
        with SessionLocal() as session:
            for item in parsed:
                document = _current_document(session, item)
                existing_ids.extend(get_document_vector_ids(session, item.id))
                replace_document_chunks(session, document, records_by_document.get(item.id, []))
            session.commit()

        self._replace_vectors(existing_ids, chunks_payload, embeddings)
        invalidate_bm25_cache()
        _schedule_graph_sync([item.id for item in parsed])
        return {
            "documents": len(parsed),
            "chunks": len(chunks_payload),
            "skipped": skipped,
            "collection": self.vector_store.collection_name,
        }

    # ---- Embed step ----

    def embed_chunks(
        self,
        *,
        dataset_id: str | None = None,
        document_id: str | None = None,
        document_ids: list[str] | None = None,
        include_current: bool = False,
        on_progress: ProgressCallback | None = None,
    ) -> dict:
        """Nhúng lại vector của các đoạn hiện có bằng mô hình đang chạy, không chia đoạn lại.

        Mặc định chỉ nhúng đoạn cần nhúng (chưa có vector, hoặc vector của mô hình khác);
        ``include_current`` nhúng lại cả đoạn đã khớp. Phạm vi: một tài liệu, một tập tài liệu
        (``document_ids``), một dataset hoặc toàn kho. Ghi theo từng lô; đoạn bị chia đoạn lại
        hoặc xoá trong lúc chạy (nội dung khác lúc đọc) được bỏ qua để không gắn vector của
        văn bản cũ cho đoạn mới.
        """
        init_db()
        signature = _current_signature(self.embedding_model)
        query = select(ChunkRow.id, ChunkRow.document_id, ChunkRow.text, ChunkRow.search_text).order_by(
            ChunkRow.document_id, ChunkRow.chunk_index
        )
        if dataset_id is not None:
            query = query.join(Document, ChunkRow.document_id == Document.id).where(Document.dataset_id == dataset_id)
        if document_id is not None:
            query = query.where(ChunkRow.document_id == document_id)
        if document_ids is not None:
            # Lô rỗng phải không nhúng gì, không rơi về "toàn kho".
            query = query.where(ChunkRow.document_id.in_(document_ids))
        if not include_current:
            query = query.where(stale_chunk_condition(signature))
        with SessionLocal() as session:
            rows = session.execute(query).all()

        total = len(rows)
        updated = 0
        documents: set[str] = set()
        for start in range(0, total, EMBED_BATCH_SIZE):
            batch = rows[start : start + EMBED_BATCH_SIZE]
            payload = [
                {"id": row.id, "text": row.text, "search_text": row.search_text or row.text, "metadata": {}}
                for row in batch
            ]
            vectors, batch_signature = embed_signed(
                self.embedding_model, [_embedding_input(item) for item in payload]
            )
            written: list[tuple[dict, list[float]]] = []
            with SessionLocal() as session:
                for row, item, vector in zip(batch, payload, vectors):
                    result = session.execute(
                        update(ChunkRow)
                        .where(ChunkRow.id == row.id, ChunkRow.text == row.text, ChunkRow.search_text == row.search_text)
                        .values(embedding=vector, embedding_signature=batch_signature)
                    )
                    if result.rowcount:
                        written.append((item, vector))
                        documents.add(row.document_id)
                session.commit()
            updated += len(written)
            if written and self._uses_external_store():
                self.vector_store.add([item for item, _ in written], [vector for _, vector in written])
            if on_progress is not None:
                done = start + len(batch)
                on_progress(done * 100 // total, f"Đã nhúng {done}/{total} đoạn")

        return {"documents": len(documents), "chunks": updated, "skipped": total - updated}

    # ---- Removal ----

    @staticmethod
    def _deletion_block_reason(document_id: str, status: str) -> str | None:
        from app.ingestion.jobs import parse_jobs as _parse_jobs

        if status == "superseded":
            return "Tài liệu đã bị thay thế; chỉ xem được."
        if _parse_jobs.active_for_document(document_id) is not None:
            return "Tài liệu đang trích xuất."
        return None

    def delete_ingested_document(self, document_id: str) -> dict | None:
        init_db()
        with SessionLocal() as session:
            existing = session.get(Document, document_id)
            if existing is None:
                return None
            reason = self._deletion_block_reason(document_id, existing.status)
            if reason is not None:
                raise DocumentStateError(reason)
            vector_ids = get_document_vector_ids(session, document_id)
            document = delete_document(session, document_id)
            if document is None:
                return None
            source_path = document.source_path
            session.commit()

        if self._uses_external_store() and vector_ids:
            self.vector_store.delete(vector_ids)

        delete_source_file(source_path)
        invalidate_bm25_cache()
        return {"id": document_id, "deleted": True}

    def bulk_delete_documents(self, document_ids: list[str]) -> dict:
        """Xóa hẳn hàng loạt: bản ghi, đoạn, vector và tệp nguồn.

        Bản đã bị thay thế không xóa (giữ lịch sử phiên bản); tài liệu đang có job
        cũng bị bỏ qua để job không ghi vào bản ghi vừa xóa. Lô không dừng khi một
        tài liệu lỗi: trả về danh sách đã xóa và danh sách bỏ qua kèm lý do.
        """
        init_db()
        deleted: list[str] = []
        skipped: list[dict] = []
        purge_paths: list[str] = []
        purge_vector_ids: list[str] = []
        with SessionLocal() as session:
            documents = {item.id: item for item in get_documents_by_ids(session, list(dict.fromkeys(document_ids)))}
            # Chặn theo trạng thái lúc chọn: xóa bản thay sẽ đưa bản cũ về active, bản cũ
            # cùng lô vẫn phải được giữ dù đứng trước hay sau bản thay.
            blocked = {doc_id: self._deletion_block_reason(doc_id, item.status) for doc_id, item in documents.items()}
            for doc_id in dict.fromkeys(document_ids):
                document = documents.get(doc_id)
                if document is None:
                    skipped.append({"id": doc_id, "title": None, "reason": "Không tìm thấy tài liệu."})
                    continue
                title = document.title or Path(document.source_path).name
                reason = blocked[doc_id]
                if reason is not None:
                    skipped.append({"id": doc_id, "title": title, "reason": reason})
                    continue
                purge_vector_ids.extend(get_document_vector_ids(session, doc_id))
                removed = delete_document(session, doc_id)
                if removed is None:
                    skipped.append({"id": doc_id, "title": title, "reason": "Không tìm thấy tài liệu."})
                    continue
                purge_paths.append(removed.source_path)
                deleted.append(doc_id)
            session.commit()

        if self._uses_external_store() and purge_vector_ids:
            self.vector_store.delete(purge_vector_ids)
        for source_path in purge_paths:
            delete_source_file(source_path)
        if deleted:
            invalidate_bm25_cache()
        return {"deleted": deleted, "skipped": skipped}

    def delete_dataset(self, dataset_id: str) -> dict:
        """Xóa hẳn nhóm cùng tài liệu, đoạn, vector và file nguồn (file/vector sau commit)."""
        from app.ingestion.jobs import NON_BLOCKING_KINDS as _NON_BLOCKING_KINDS
        from app.ingestion.jobs import parse_jobs as _parse_jobs

        init_db()
        with SessionLocal() as session:
            from app.db.models import Dataset as _Dataset

            if session.get(_Dataset, dataset_id) is None:
                raise DatasetNotFound("Không tìm thấy nhóm tri thức.")
            doc_ids = list(
                session.scalars(select(Document.id).where(Document.dataset_id == dataset_id))
            )
            # Job tải lên chưa có document_id nên phải tra cả theo nhóm; job nhúng không chặn.
            busy = any(
                job.kind not in _NON_BLOCKING_KINDS
                for job in _parse_jobs.list(dataset_id=dataset_id, active_only=True, limit=10_000)
            ) or any(_parse_jobs.active_for_document(doc_id) is not None for doc_id in doc_ids)
            if busy:
                raise DatasetConflict(
                    "Nhóm còn tài liệu đang tải lên, xử lý hoặc trích xuất; hãy chờ job hiện tại xong."
                )
            records = delete_dataset_records(session, dataset_id)
            session.commit()
        source_paths, vector_ids = records.source_paths, records.vector_ids

        for source_path in source_paths:
            delete_source_file(source_path)
        # Dọn thư mục rỗng của dataset (file cũ ngoài datasets/ không bị ảnh hưởng).
        try:
            target = dataset_dir(dataset_id)
            if target.is_dir() and target.resolve().is_relative_to(
                settings.documents_path.resolve()
            ):
                try:
                    next(target.iterdir())
                except StopIteration:
                    target.rmdir()
        except OSError:
            pass
        if self._uses_external_store() and vector_ids:
            self.vector_store.delete(vector_ids)
        invalidate_bm25_cache()
        return {
            "id": dataset_id,
            "deleted": True,
            "documents": records.documents,
            "chunks": records.chunks,
        }

    def move_documents(self, document_ids: list[str], target_id: str) -> dict:
        """Chuyển tài liệu sang dataset khác, giữ nguyên id/chunk/embedding."""
        from app.ingestion.jobs import parse_jobs as _parse_jobs

        init_db()
        if not document_ids or len(document_ids) > 500:
            raise DatasetConflict("Chọn từ 1 đến 500 tài liệu để chuyển.")
        with SessionLocal() as session:
            from app.db.models import Dataset as _Dataset

            if session.get(_Dataset, target_id) is None:
                raise DatasetNotFound("Không tìm thấy nhóm tri thức đích.")
            documents = get_documents_by_ids(session, list(dict.fromkeys(document_ids)))
            if len(documents) != len(set(document_ids)):
                raise DatasetNotFound("Không tìm thấy một số tài liệu cần chuyển.")
            for document in documents:
                if _parse_jobs.active_for_document(document.id) is not None:
                    raise DatasetConflict(
                        f"Tài liệu “{Path(document.source_path).name}” đang parse; hãy chờ job xong."
                    )
            # Trùng tên ở đích → 409, không đổi gì (so cả lô với nhau và với tài liệu sẵn có).
            existing_names = list_dataset_filenames(session, target_id)
            moving_names: dict[str, str] = {}
            for document in documents:
                if document.dataset_id == target_id:
                    continue
                lowered = Path(document.source_path).name.casefold()
                if lowered in moving_names:
                    raise DatasetConflict(
                        f"Có nhiều tài liệu cùng tên “{Path(document.source_path).name}” trong lô chuyển."
                    )
                owner = existing_names.get(lowered)
                if owner is not None and owner not in {d.id for d in documents}:
                    raise DatasetConflict(
                        f"Nhóm đích đã có file “{Path(document.source_path).name}”."
                    )
                moving_names[lowered] = document.id

            moves: list[tuple[Document, Path, Path]] = []
            for document in documents:
                if document.dataset_id == target_id:
                    continue
                file_name = Path(document.source_path).name
                dest = dataset_dir(target_id) / file_name
                dest.parent.mkdir(parents=True, exist_ok=True)
                src_resolved = resolve_source_path(document.source_path)
                moves.append((document, src_resolved, dest) if src_resolved else (document, None, dest))

            new_paths: dict[str, str] = {}
            for document, _src, dest in moves:
                new_paths[document.id] = _source_path(dest)

            renamed: list[tuple[Path, Path, bool]] = []
            try:
                for document, src, dest in moves:
                    if src is not None and src.is_file():
                        if dest.exists():
                            raise DatasetConflict(
                                f"Nhóm đích đã có file “{dest.name}”."
                            )
                        try:
                            dest.parent.mkdir(parents=True, exist_ok=True)
                            src.replace(dest)
                        except OSError as exc:
                            raise DatasetConflict(
                                "File đang được sử dụng, không thể chuyển lúc này."
                            ) from exc
                        renamed.append((src, dest, True))
                    for doc_row in documents:
                        if doc_row.id == document.id:
                            apply_document_move(session, doc_row, target_id, new_paths[document.id])
                            break
                session.commit()
            except Exception:
                session.rollback()
                for src, dest, _done in reversed(renamed):
                    try:
                        if dest.is_file():
                            dest.replace(src)
                    except OSError:
                        pass
                raise
        invalidate_bm25_cache()
        moved = len(moves)
        return {"moved": moved, "dataset_id": target_id}

    def enqueue_dataset_parse(self, dataset_id: str) -> dict:
        """Đưa mỗi tài liệu của dataset vào job parse nền với parser đã lưu.

        Bỏ qua Markdown sửa tay; tài liệu đang có job hoặc mất file nguồn tính vào
        ``skipped_busy``. ``jobs`` là các ``ParseJob`` vừa tạo.
        """
        from app.ingestion.jobs import ParseJobConflict
        from app.ingestion.jobs import parse_jobs as _parse_jobs

        init_db()
        with SessionLocal() as session:
            from app.db.models import Dataset as _Dataset

            if session.get(_Dataset, dataset_id) is None:
                raise DatasetNotFound("Không tìm thấy nhóm tri thức.")
            rows = session.execute(
                select(
                    Document.id,
                    Document.source_path,
                    Document.document_metadata,
                ).where(
                    Document.dataset_id == dataset_id,
                    Document.status.not_in(INACTIVE_DOCUMENT_STATUSES),
                )
            ).all()
        jobs = []
        skipped_edited = 0
        skipped_busy = 0
        for doc_id, source_path, metadata in rows:
            metadata = metadata if isinstance(metadata, dict) else {}
            if metadata.get("markdown_edited"):
                skipped_edited += 1
                continue
            if _parse_jobs.active_for_document(doc_id) is not None:
                skipped_busy += 1
                continue
            path = resolve_source_path(source_path)
            if path is None or not path.is_file():
                skipped_busy += 1
                continue
            stored_parser = metadata.get("parser")
            try:
                job = _parse_jobs.enqueue_parse(
                    doc_id,
                    path,
                    file_name=Path(source_path).name,
                    parser_name=resolve_parser_name(
                        path, stored_parser if isinstance(stored_parser, str) else None
                    ),
                )
            except ParseJobConflict:
                # Một parse khác vừa nhận tài liệu này giữa lúc kiểm tra và enqueue.
                skipped_busy += 1
                continue
            jobs.append(job)
        return {"jobs": jobs, "skipped_edited": skipped_edited, "skipped_busy": skipped_busy}

    def bulk_parse_documents(self, document_ids: list[str], parser_name: str | None = None) -> dict:
        """Xếp job trích xuất cho từng tài liệu được chọn, không dừng khi một tài liệu lỗi.

        Bộ trích xuất chỉ định áp cho cả lô; để trống thì dùng bộ đã lưu của từng tài liệu
        (hoặc mặc định của định dạng tệp). Tài liệu đã bị thay thế/đã xóa, đang có job,
        mất tệp nguồn hoặc có Markdown sửa tay được trả trong ``skipped`` kèm lý do.
        """
        from app.ingestion.jobs import ParseJobConflict
        from app.ingestion.jobs import parse_jobs as _parse_jobs

        init_db()
        jobs = []
        skipped: list[dict] = []
        with SessionLocal() as session:
            documents = {item.id: item for item in get_documents_by_ids(session, list(dict.fromkeys(document_ids)))}
        for doc_id in dict.fromkeys(document_ids):
            document = documents.get(doc_id)
            if document is None:
                skipped.append({"id": doc_id, "title": None, "reason": "Không tìm thấy tài liệu."})
                continue
            title = document.title or Path(document.source_path).name
            if document.status in INACTIVE_DOCUMENT_STATUSES:
                skipped.append(
                    {"id": doc_id, "title": title, "reason": "Tài liệu đã bị thay thế hoặc đã xóa."}
                )
                continue
            metadata = document.document_metadata if isinstance(document.document_metadata, dict) else {}
            if metadata.get("markdown_edited"):
                skipped.append(
                    {
                        "id": doc_id,
                        "title": title,
                        "reason": "Markdown đã sửa tay; trích xuất lại sẽ ghi đè bản sửa.",
                    }
                )
                continue
            if _parse_jobs.active_for_document(doc_id) is not None:
                skipped.append({"id": doc_id, "title": title, "reason": "Tài liệu đang trích xuất."})
                continue
            path = resolve_source_path(document.source_path)
            if path is None or not path.is_file():
                skipped.append({"id": doc_id, "title": title, "reason": "Không còn tệp nguồn."})
                continue
            stored_parser = metadata.get("parser")
            resolved = parser_name or resolve_parser_name(
                path, stored_parser if isinstance(stored_parser, str) else None
            )
            try:
                jobs.append(
                    _parse_jobs.enqueue_extract(
                        doc_id,
                        path,
                        file_name=Path(document.source_path).name,
                        **({"parser_name": resolved} if resolved else {}),
                    )
                )
            except ParseJobConflict:
                skipped.append({"id": doc_id, "title": title, "reason": "Tài liệu đang trích xuất."})
        return {"jobs": jobs, "skipped": skipped}

    # ---- Helpers ----

    def _embed(
        self,
        chunk_records: list[ChunkRecord],
        chunks_payload: list[dict],
        on_progress: ProgressCallback | None = None,
    ) -> tuple[list[ChunkRecord], list[list[float]]]:
        """Embed in batches so a big document can report progress while it runs."""
        if not chunks_payload:
            if on_progress is not None:
                on_progress(100, "Không có đoạn nào để nhúng")
            return chunk_records, []
        total = len(chunks_payload)
        embeddings: list[list[float]] = []
        signature: str | None = None
        for start in range(0, total, EMBED_BATCH_SIZE):
            batch = chunks_payload[start : start + EMBED_BATCH_SIZE]
            batch_embeddings, signature = embed_signed(
                self.embedding_model, [_embedding_input(item) for item in batch]
            )
            embeddings.extend(batch_embeddings)
            if on_progress is not None:
                done = start + len(batch)
                on_progress(done * 100 // total, f"Đang nhúng đoạn {done}/{total}")
        return [
            replace(record, embedding=emb, embedding_signature=signature)
            for record, emb in zip(chunk_records, embeddings)
        ], embeddings

    def _uses_external_store(self) -> bool:
        # pgvector stores embeddings in the chunk rows written above.
        return not hasattr(self.vector_store, "session_factory")

    def _replace_vectors(self, old_ids: list[str], chunks_payload: list[dict], embeddings: list[list[float]]) -> None:
        if not self._uses_external_store():
            return
        if old_ids:
            self.vector_store.delete(old_ids)
        if chunks_payload and embeddings:
            self.vector_store.add(chunks_payload, embeddings)


def _current_signature(model: EmbeddingModel) -> str | None:
    """Chữ ký mô hình sẽ nhúng (runtime: tạo nếu chưa có, lỗi thì ném); mô hình khác → None."""
    current = getattr(model, "current_signature", None)
    return current() if callable(current) else None


def adopt_unsigned_vectors() -> int:
    """Lúc khởi động: gán chữ ký mô hình đang chạy cho vector chưa có chữ ký.

    Vector tạo trước migration 0009 không có chữ ký; coi chúng là của mô hình đang chạy lúc
    nâng cấp để không bắt nhúng lại toàn bộ. Embedder chưa chạy được thì để nguyên: các đoạn
    đó được tính là cần nhúng. Không bao giờ ném.
    """
    signature = embedding_runtime.signature()
    if signature is None:
        return 0
    try:
        with SessionLocal() as session:
            adopted = _adopt_unsigned_vectors(session, signature)
            session.commit()
    except SQLAlchemyError as exc:
        logger.warning("Không gán được chữ ký embedding cho đoạn cũ: %s", exc)
        return 0
    if adopted:
        logger.info("Gán chữ ký embedding %s cho %d đoạn cũ.", signature, adopted)
    return adopted


def _load_sources() -> list[SourceDocument]:
    # A bulk parse keeps each document's parser choice (e.g. LlamaParse) instead of
    # silently re-reading it with the format default, and keeps manual Markdown edits.
    with SessionLocal() as session:
        stored_parsers = get_document_parsers(session)
        edited_markdown = get_edited_markdown(session)
    return load_documents(
        settings.documents_path,
        parser_for=lambda path: stored_parsers.get(_source_path(path)),
        edited_text_for=lambda path: edited_markdown.get(_source_path(path)),
    )


def _same_name_document(session, dataset_id: str, file_name: str) -> tuple[str, str] | None:
    """(id, source_path) của tài liệu trong dataset có cùng tên file, không phân biệt hoa/thường."""
    wanted = file_name.casefold()
    rows = session.execute(
        select(Document.id, Document.source_path)
        .where(Document.dataset_id == dataset_id)
        .order_by(Document.source_path)
    )
    for doc_id, source_path in rows:
        if Path(source_path).name.casefold() == wanted:
            return doc_id, source_path
    return None


def _replacement_path(source_path: str, fallback: Path) -> Path:
    """Đường dẫn đã lưu của tài liệu bị thay thế, chỉ khi nó nằm trong DOCUMENTS_PATH."""
    stored = Path(source_path)
    candidate = stored if stored.is_absolute() else PROJECT_ROOT / stored
    try:
        candidate.resolve().relative_to(settings.documents_path.resolve())
    except (OSError, ValueError):
        return fallback
    return candidate


def _current_document(session, parsed: _ParsedDocument) -> Document:
    """Return the document if its Markdown is still the one that was chunked."""
    document = session.get(Document, parsed.id)
    if document is None or document.content_hash != parsed.content_hash:
        raise DocumentStateError(
            "Tài liệu vừa được parse lại, sửa hoặc xóa trong lúc chia đoạn; hãy chia đoạn lại."
        )
    return document


def _serialize(session, document: Document, size_bytes: int | None = None) -> dict:
    session.refresh(document)
    _document, chunk_count = get_document_with_chunk_count(session, document.id)
    return serialize_document(document, chunk_count, size_bytes)


def _resolve_identity(
    path: Path,
    identities: dict[str, tuple[str, str]],
    known_datasets: set[str],
) -> tuple[str | None, str] | None:
    """(document_id|None, dataset_id) của một file khi quét kho; None nếu chưa thuộc nhóm tri thức nào.

    Tài liệu đã có trong DB giữ dataset cũ; file mới chỉ nhận khi nằm dưới
    datasets/<id>/ của một dataset tồn tại, còn lại bị bỏ qua.
    """
    source_path = _source_path(path)
    identity = identities.get(source_path)
    if identity is not None:
        return identity
    inferred = dataset_id_from_path(path)
    if inferred is not None and inferred in known_datasets:
        return None, inferred
    logger.warning("Bỏ qua %s: file chưa thuộc nhóm tri thức nào.", source_path)
    return None


def _records_for_document(
    document: SourceDocument,
    *,
    identities: dict[str, tuple[str, str]],
    known_datasets: set[str],
) -> tuple[DocumentRecord, list[ChunkRecord], list[dict]] | None:
    resolved = _resolve_identity(document.path, identities, known_datasets)
    if resolved is None:
        return None
    document_id, dataset_id = resolved
    document_record = _document_record(document, document_id=document_id, dataset_id=dataset_id)
    chunk_records, chunks_payload = _document_chunk_records(
        document_record.id,
        document_record.source_path,
        document_record.title or document.path.stem,
        document.text,
    )
    return document_record, chunk_records, chunks_payload


def _document_record(
    document: SourceDocument,
    *,
    document_id: str | None = None,
    dataset_id: str | None = None,
    size_bytes: int | None = None,
) -> DocumentRecord:
    if document_id is None:
        # Tài liệu mới dùng uuid để chuyển dataset không đổi identity (D-01, S-02).
        document_id = uuid4().hex
    source_path = _source_path(document.path)
    if size_bytes is None:
        size_bytes = _file_size(document.path)
    metadata = {
        "source": source_path,
        "file_name": document.path.name,
        "size_bytes": size_bytes,
        "parser": document.parser_name,
    }
    if document.markdown_edited:
        metadata["markdown_edited"] = True
    return DocumentRecord(
        id=document_id,
        dataset_id=dataset_id,
        source_path=source_path,
        title=document.path.stem,
        file_type=document.path.suffix.lower().lstrip("."),
        content_hash=_content_hash(document.text),
        metadata=metadata,
        parsed_text=document.text,
        is_scanned=document.is_scanned,
    )


def _document_chunk_records(
    document_id: str, source_path: str, document_title: str, text: str
) -> tuple[list[ChunkRecord], list[dict]]:
    """Bộ đoạn ``legal`` (theo cấu trúc), thêm bộ ``fixed`` (cửa sổ cố định) khi ``FIXED_CHUNKS_ENABLED``."""
    legal_records, legal_payload = _chunk_records(document_id, source_path, document_title, text)
    if not settings.fixed_chunks_enabled:
        return legal_records, legal_payload
    fixed_records, fixed_payload = _fixed_chunk_records(document_id, source_path, text)
    return legal_records + fixed_records, legal_payload + fixed_payload


def _strategy_summary(chunk_records: list[ChunkRecord]) -> str:
    legal = sum(1 for record in chunk_records if record.chunk_strategy == "legal")
    fixed = len(chunk_records) - legal
    if not fixed:
        return f"{legal} đoạn theo cấu trúc"
    return f"{legal} đoạn theo cấu trúc và {fixed} đoạn cố định"


def _chunk_records(
    document_id: str, source_path: str, document_title: str, text: str
) -> tuple[list[ChunkRecord], list[dict]]:
    """Bộ đoạn ``legal``; offset trỏ vào ``text`` (``documents.extracted_text``)."""
    chunk_records: list[ChunkRecord] = []
    chunks_payload: list[dict] = []
    source_name = Path(source_path).name
    cleaned = clean_text(text)
    row_index = table_row_search_index(cleaned)
    chunks = _split_document(text)
    spans = locate_chunks(
        text,
        [chunk.text for chunk in chunks],
        lookback=max(settings.chunk_overlap, settings.child_chunk_overlap),
    )
    unlocated = [chunk.index for chunk, span in zip(chunks, spans) if span is None]
    if unlocated:
        logger.warning(
            "Tài liệu %s: %d/%d đoạn không định vị được trong văn bản gốc (offset NULL), vd. đoạn %s.",
            document_id,
            len(unlocated),
            len(chunks),
            unlocated[:5],
        )
    for chunk, span in zip(chunks, spans):
        if isinstance(chunk, ParentChildChunk):
            parent_index = chunk.parent_index
            child_index = chunk.child_index
            parent_id = _parent_id(document_id, parent_index)
            chunk_id = _child_id(document_id, parent_index, child_index)
            parent_text = chunk.parent_text
        else:
            parent_index = chunk.index
            child_index = 0
            chunk_id = _chunk_id(document_id, chunk.index)
            parent_id = chunk_id
            parent_text = chunk.text
        search_text = compose_search_text(
            document_title, chunk.section_path, table_search_body(chunk.text, row_index)
        )
        metadata = {
            "source": source_path,
            "source_name": source_name,
            "document_id": document_id,
            "chunk_id": chunk_id,
            "heading": chunk.heading,
            "heading_level": chunk.heading_level,
            "section_path": chunk.section_path,
            "chunk_index": chunk.index,
            "parent_id": parent_id,
            "parent_index": parent_index,
            "child_index": child_index,
            "parent_text": parent_text,
            "chunk_type": "child",
            "is_toc": is_toc_heading(chunk.heading),
            **legal_metadata(chunk),
        }
        chunk_records.append(
            ChunkRecord(
                id=chunk_id,
                document_id=document_id,
                chunk_index=chunk.index,
                text=chunk.text,
                search_text=search_text,
                # Kết quả tách từ cho chỉ mục BM25 có dấu; rỗng khi cờ tách từ tắt.
                tokenized_text=build_tokenized_text(search_text),
                token_count=_estimate_token_count(chunk.text),
                vector_id=chunk_id,
                metadata=metadata,
                chunk_strategy="legal",
                start_offset=span[0] if span else None,
                end_offset=span[1] if span else None,
                section_path=chunk.section_path,
            )
        )
        chunks_payload.append(
            {
                "id": chunk_id,
                "text": chunk.text,
                "search_text": search_text,
                "metadata": metadata,
            }
        )

    # Chỉ bộ legal: bộ fixed cố ý cắt ngang bảng và sẽ báo vi phạm giả.
    _log_table_coverage(document_id, cleaned, [record.text for record in chunk_records])
    return chunk_records, chunks_payload


def _fixed_chunk_records(document_id: str, source_path: str, text: str) -> tuple[list[ChunkRecord], list[dict]]:
    """Bộ đoạn ``fixed`` (RAG cơ bản): cửa sổ ký tự trên văn bản gốc, không theo cấu trúc.

    Không chép heading, không parent-child, không Điều/Khoản; ``search_text`` là chính
    nội dung đoạn và offset khớp tuyệt đối (``text[start:end] == content``).
    """
    chunk_records: list[ChunkRecord] = []
    chunks_payload: list[dict] = []
    source_name = Path(source_path).name
    for chunk in split_fixed(text, settings.chunk_size, settings.chunk_overlap):
        chunk_id = _fixed_chunk_id(document_id, chunk.index)
        # Không ghi parent_text: mọi chỗ đọc đã lấy chính nội dung đoạn khi thiếu.
        metadata = {
            "source": source_path,
            "source_name": source_name,
            "document_id": document_id,
            "chunk_id": chunk_id,
            "heading": "",
            "chunk_index": chunk.index,
            "parent_id": chunk_id,
            "chunk_type": "child",
        }
        chunk_records.append(
            ChunkRecord(
                id=chunk_id,
                document_id=document_id,
                chunk_index=chunk.index,
                text=chunk.text,
                search_text=chunk.text,
                tokenized_text=build_tokenized_text(chunk.text),
                token_count=_estimate_token_count(chunk.text),
                vector_id=chunk_id,
                metadata=metadata,
                chunk_strategy="fixed",
                start_offset=chunk.start,
                end_offset=chunk.end,
            )
        )
        chunks_payload.append({"id": chunk_id, "text": chunk.text, "search_text": chunk.text, "metadata": metadata})
    return chunk_records, chunks_payload


def _log_table_coverage(document_id: str, cleaned: str, child_texts: list[str]) -> None:
    """Cảnh báo khi bảng có nguy cơ mất dữ liệu (không chặn ingest).

    ``cleaned`` là văn bản đã qua ``clean_text``. Hai dấu hiệu: tài liệu có
    nhiều dòng bắt đầu bằng ``|`` nhưng chunker không nhận ra bảng nào, hoặc
    bất biến bảo toàn hàng S-02 báo vi phạm.
    """
    pipe_lines = sum(1 for line in cleaned.splitlines() if line.strip().startswith("|"))
    if pipe_lines < 5:
        return
    tables = count_recognized_tables(cleaned)
    if tables == 0:
        logger.warning(
            "Tài liệu %s có %d dòng bắt đầu bằng '|' nhưng chunker không nhận ra bảng nào.",
            document_id,
            pipe_lines,
        )
        return
    issues = find_table_coverage_issues(cleaned, child_texts)
    if issues:
        by_kind: dict[str, int] = {}
        for issue in issues:
            by_kind[issue.kind] = by_kind.get(issue.kind, 0) + 1
        summary = ", ".join(f"{kind}={count}" for kind, count in sorted(by_kind.items()))
        logger.warning(
            "Tài liệu %s vi phạm bất biến bảng (%d bảng, %s).",
            document_id,
            tables,
            summary,
        )


def _embedding_input(chunk_payload: dict) -> str:
    """Pick the field fed to the embedding model according to configuration."""
    field = settings.embedding_input_field.strip().lower()
    if field == "search_text":
        return chunk_payload["search_text"]
    return chunk_payload["text"]


def _file_size(path: Path) -> int | None:
    try:
        return path.stat().st_size
    except OSError:
        return None


def _document_id(path: Path) -> str:
    # ID mới dùng uuid để chuyển dataset không đổi identity; tài liệu cũ giữ ID.
    return uuid4().hex


def _source_path(path: Path) -> str:
    try:
        return path.relative_to(PROJECT_ROOT).as_posix()
    except ValueError:
        return path.as_posix()


def _content_hash(text: str) -> str:
    return sha256(text.encode("utf-8")).hexdigest()


def _estimate_token_count(text: str) -> int:
    return max(1, len(text.split()))


def _chunk_id(document_id: str, chunk_index: int) -> str:
    return f"{document_id}::chunk-{chunk_index}"


def _fixed_chunk_id(document_id: str, chunk_index: int) -> str:
    return f"{document_id}::fixed-{chunk_index}"


def _parent_id(document_id: str, parent_index: int) -> str:
    return f"{document_id}::parent-{parent_index}"


def _child_id(document_id: str, parent_index: int, child_index: int) -> str:
    return f"{_parent_id(document_id, parent_index)}::child-{child_index}"


def _split_document(text: str) -> list[Chunk | ParentChildChunk]:
    if settings.parent_child_chunking_enabled:
        return split_parent_child(
            text,
            parent_size=settings.chunk_size,
            parent_overlap=settings.chunk_overlap,
            child_size=settings.child_chunk_size,
            child_overlap=settings.child_chunk_overlap,
            min_child_size=settings.min_child_chunk_chars,
        )
    return split_text(text, settings.chunk_size, settings.chunk_overlap)


ingestion_pipeline = IngestionPipeline()
