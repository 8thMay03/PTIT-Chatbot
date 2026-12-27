from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

from sqlalchemy import and_, delete, func, or_, select, update
from sqlalchemy.orm import Session

from app.core import scan_flag
from app.db.models import (
    Audience,
    Chunk,
    Conversation,
    Dataset,
    Document,
    Message,
    MessageSource,
)
from app.generation.citations import numbered_contexts
from app.retrieval.validity import INACTIVE_DOCUMENT_STATUSES


class DatasetNotFound(RuntimeError):
    """Nhóm tri thức không tồn tại."""


class DatasetConflict(RuntimeError):
    """Tên nhóm trùng hoặc thao tác bị cấm (còn job)."""


def validate_dataset_name(name: str) -> str:
    """Trim và kiểm tra tên dataset; raise ValueError (422) khi không hợp lệ."""
    cleaned = str(name or "").strip()
    if not cleaned or len(cleaned) > 100:
        raise ValueError("Tên nhóm phải từ 1 đến 100 ký tự.")
    if any(ord(ch) < 32 or ord(ch) == 127 for ch in cleaned):
        raise ValueError("Tên nhóm không được chứa ký tự điều khiển.")
    return cleaned


def validate_dataset_description(description: str | None) -> str | None:
    if description is None:
        return None
    text = str(description).strip()
    if not text:
        return None
    if len(text) > 500:
        raise ValueError("Mô tả nhóm tối đa 500 ký tự.")
    return text


def validate_group_department(department: str | None) -> str:
    """Phòng ban phụ trách nhóm (QT2); rỗng được phép với dữ liệu cũ, API `/datasets` bắt buộc."""
    text = str(department or "").strip()
    if len(text) > 150:
        raise ValueError("Phòng ban tối đa 150 ký tự.")
    return text


def validate_group_contact(contact: str | None) -> str | None:
    text = str(contact or "").strip()
    if len(text) > 255:
        raise ValueError("Thông tin liên hệ tối đa 255 ký tự.")
    return text or None


DEFAULT_GROUP_DISABLED_DETAIL = "Nhóm mặc định luôn bật, không thể tắt."


def ensure_default_group_enabled(*, is_default: bool, enabled: bool) -> None:
    """Nhóm mặc định luôn bật: chặn trạng thái vừa mặc định vừa tắt; raise DatasetConflict (409).

    Chỉ chặn chiều tắt, nên môi trường cũ đang có nhóm mặc định bị tắt vẫn bật lại được.
    """
    if is_default and not enabled:
        raise DatasetConflict(DEFAULT_GROUP_DISABLED_DETAIL)


def set_default_group(session: Session, group: Dataset, is_default: bool) -> None:
    """Đặt/bỏ nhóm mặc định; tối đa một nhóm (uq_knowledge_groups_default)."""
    if not is_default:
        group.is_default = False
        return
    ensure_default_group_enabled(is_default=True, enabled=group.enabled)
    for other in session.scalars(select(Dataset).where(Dataset.is_default.is_(True), Dataset.id != group.id)):
        other.is_default = False
    # Bỏ cờ nhóm cũ trước khi bật nhóm mới để chỉ mục UNIQUE bộ phận không vi phạm.
    session.flush()
    group.is_default = True


def get_dataset(session: Session, dataset_id: str) -> Dataset | None:
    return session.get(Dataset, dataset_id)


def get_dataset_by_name_ci(session: Session, name: str) -> Dataset | None:
    cleaned = str(name or "").strip()
    if not cleaned:
        return None
    lowered = cleaned.casefold()
    for dataset in session.scalars(select(Dataset)):
        if (dataset.name or "").strip().casefold() == lowered:
            return dataset
    return None


def list_datasets(session: Session) -> list[Dataset]:
    rows = list(session.scalars(select(Dataset)))
    rows.sort(key=lambda d: (d.name or "").casefold())
    return rows


def create_dataset(
    session: Session,
    name: str,
    description: str | None = None,
    *,
    department: str = "",
    contact: str | None = None,
    enabled: bool = True,
    is_default: bool = False,
) -> Dataset:
    cleaned = validate_dataset_name(name)
    if get_dataset_by_name_ci(session, cleaned) is not None:
        raise DatasetConflict(f"Nhóm “{cleaned}” đã tồn tại.")
    ensure_default_group_enabled(is_default=bool(is_default), enabled=bool(enabled))
    dataset = Dataset(
        id=uuid4().hex,
        name=cleaned,
        description=validate_dataset_description(description),
        enabled=bool(enabled),
        department=validate_group_department(department),
        contact=validate_group_contact(contact),
        is_default=False,
    )
    session.add(dataset)
    session.flush()
    if is_default:
        set_default_group(session, dataset, True)
        session.flush()
    return dataset


def update_dataset(
    session: Session,
    dataset_id: str,
    *,
    name: str | None = None,
    description: str | None = None,
    enabled: bool | None = None,
    department: str | None = None,
    contact: str | None = None,
    is_default: bool | None = None,
    _clear_description: bool = False,
    _clear_contact: bool = False,
) -> Dataset:
    dataset = session.get(Dataset, dataset_id)
    if dataset is None:
        raise DatasetNotFound("Không tìm thấy nhóm tri thức.")
    # Kiểm tra trên trạng thái sau khi áp mọi trường của request, trước khi sửa bản ghi.
    ensure_default_group_enabled(
        is_default=dataset.is_default if is_default is None else bool(is_default),
        enabled=dataset.enabled if enabled is None else bool(enabled),
    )
    if name is not None:
        cleaned = validate_dataset_name(name)
        other = get_dataset_by_name_ci(session, cleaned)
        if other is not None and other.id != dataset.id:
            raise DatasetConflict(f"Nhóm “{cleaned}” đã tồn tại.")
        dataset.name = cleaned
    if _clear_description or description is not None:
        dataset.description = validate_dataset_description(description) if not _clear_description else None
    if enabled is not None:
        if bool(enabled) != dataset.enabled:
            # Bật/tắt nhóm đổi tập tài liệu được trả lời: hủy đệm của nhóm (QT6).
            invalidate_cache_for_groups(session, [dataset.id])
        dataset.enabled = bool(enabled)
    if department is not None:
        dataset.department = validate_group_department(department)
    if _clear_contact or contact is not None:
        dataset.contact = None if _clear_contact else validate_group_contact(contact)
    if is_default is not None:
        set_default_group(session, dataset, is_default)
    dataset.updated_at = datetime.now(timezone.utc)
    session.flush()
    return dataset


def get_dataset_stats(
    session: Session, dataset_id: str
) -> tuple[int, int, int, int | None]:
    """Trả (số tài liệu, số đoạn ``legal``, số chờ chia đoạn, dung lượng bytes|None)."""
    from sqlalchemy import func as sa_func

    doc_count = session.scalar(
        select(sa_func.count()).select_from(Document).where(Document.dataset_id == dataset_id)
    ) or 0
    chunk_count = session.scalar(
        select(sa_func.count())
        .select_from(Chunk)
        .join(Document, Chunk.document_id == Document.id)
        .where(Document.dataset_id == dataset_id, Chunk.chunk_strategy == DEFAULT_CHUNK_STRATEGY)
    ) or 0
    pending_count = session.scalar(
        select(sa_func.count())
        .select_from(Document)
        .where(Document.dataset_id == dataset_id, Document.status == "needs_review")
    ) or 0
    size_bytes: int | None = None
    total = 0
    has_size = False
    for (metadata,) in session.execute(
        select(Document.document_metadata).where(Document.dataset_id == dataset_id)
    ):
        raw = (metadata or {}).get("size_bytes") if isinstance(metadata, dict) else None
        if isinstance(raw, int):
            total += raw
            has_size = True
    if has_size:
        size_bytes = total
    return doc_count, chunk_count, pending_count, size_bytes


def serialize_dataset(
    dataset: Dataset,
    document_count: int,
    chunk_count: int,
    pending_count: int,
    size_bytes: int | None,
    coverage: dict | None = None,
) -> dict:
    coverage = coverage or {}
    return {
        "id": dataset.id,
        "name": dataset.name,
        "description": dataset.description,
        "enabled": bool(dataset.enabled),
        "department": dataset.department or "",
        "contact": dataset.contact,
        "is_default": bool(dataset.is_default),
        "document_count": document_count,
        "chunk_count": chunk_count,
        "pending_count": pending_count,
        "stale_document_count": coverage.get("stale_documents", 0),
        "stale_chunk_count": coverage.get("stale_chunks", 0),
        "size_bytes": size_bytes,
        "created_at": dataset.created_at,
        "updated_at": dataset.updated_at,
    }


def list_datasets_with_stats(session: Session, signature: str | None = None) -> list[dict]:
    """``signature``: chữ ký mô hình nhúng đang chạy, để đếm đoạn cần nhúng lại."""
    payloads: list[dict] = []
    for dataset in list_datasets(session):
        doc_count, chunk_count, pending_count, size_bytes = get_dataset_stats(session, dataset.id)
        coverage = embedding_coverage(session, signature, dataset_id=dataset.id)
        payloads.append(
            serialize_dataset(dataset, doc_count, chunk_count, pending_count, size_bytes, coverage)
        )
    return payloads


def get_dataset_with_stats(session: Session, dataset_id: str, signature: str | None = None) -> dict | None:
    dataset = session.get(Dataset, dataset_id)
    if dataset is None:
        return None
    doc_count, chunk_count, pending_count, size_bytes = get_dataset_stats(session, dataset.id)
    coverage = embedding_coverage(session, signature, dataset_id=dataset.id)
    return serialize_dataset(dataset, doc_count, chunk_count, pending_count, size_bytes, coverage)


def stale_chunk_condition(signature: str | None):
    """Đoạn cần nhúng (lại) so với mô hình có chữ ký ``signature``.

    Chưa có vector, chưa có chữ ký (dữ liệu cũ chưa được gán) hoặc chữ ký khác. Không biết
    mô hình đang chạy (``None``) thì chỉ tính đoạn chưa có vector.
    """
    if signature is None:
        return Chunk.embedding.is_(None)
    return or_(
        Chunk.embedding.is_(None),
        Chunk.embedding_signature.is_(None),
        Chunk.embedding_signature != signature,
    )


def count_stale_chunks_by_document(
    session: Session,
    signature: str | None,
    *,
    dataset_id: str | None = None,
    document_ids: list[str] | None = None,
    strategy: str | None = None,
) -> dict[str, int]:
    """Số đoạn cần nhúng lại của từng tài liệu (tài liệu không có đoạn nào cần thì vắng mặt).

    ``strategy``: chỉ đếm một bộ đoạn (dòng tài liệu hiển thị ``legal``); ``None`` đếm mọi
    bộ, khớp với việc nhúng lại xử lý cả hai bộ.
    """
    if document_ids is not None and not document_ids:
        return {}
    query = (
        select(Chunk.document_id, func.count(Chunk.id))
        .where(stale_chunk_condition(signature))
        .group_by(Chunk.document_id)
    )
    if strategy is not None:
        query = query.where(Chunk.chunk_strategy == strategy)
    if dataset_id is not None:
        query = query.join(Document, Chunk.document_id == Document.id).where(Document.dataset_id == dataset_id)
    if document_ids is not None:
        query = query.where(Chunk.document_id.in_(document_ids))
    return {document_id: count for document_id, count in session.execute(query)}


def embedding_coverage(session: Session, signature: str | None, *, dataset_id: str | None = None) -> dict:
    """``{total_chunks, stale_chunks, stale_documents}`` của một dataset hoặc toàn kho.

    Tính cả hai bộ đoạn (legal, fixed) vì nhúng lại xử lý cả hai, nên ``stale ≤ total``.
    """
    total_query = select(func.count(Chunk.id))
    if dataset_id is not None:
        total_query = total_query.join(Document, Chunk.document_id == Document.id).where(
            Document.dataset_id == dataset_id
        )
    stale = count_stale_chunks_by_document(session, signature, dataset_id=dataset_id)
    return {
        "total_chunks": session.scalar(total_query) or 0,
        "stale_chunks": sum(stale.values()),
        "stale_documents": len(stale),
    }


def adopt_unsigned_vectors(session: Session, signature: str) -> int:
    """Gán ``signature`` cho vector chưa có chữ ký (dữ liệu trước migration 0009); trả số đoạn."""
    result = session.execute(
        update(Chunk)
        .where(Chunk.embedding.is_not(None), Chunk.embedding_signature.is_(None))
        .values(embedding_signature=signature)
    )
    return result.rowcount or 0


def get_enabled_dataset_ids(session: Session) -> list[str]:
    return list(
        session.scalars(select(Dataset.id).where(Dataset.enabled.is_(True)))
    )


def dataset_has_enabled(session: Session, dataset_id: str) -> bool:
    return (
        session.scalar(select(Dataset.enabled).where(Dataset.id == dataset_id)) is True
    )


@dataclass(frozen=True)
class DocumentRecord:
    id: str
    source_path: str
    title: str | None
    file_type: str | None
    content_hash: str
    metadata: dict | None = None
    parsed_text: str | None = None
    dataset_id: str | None = None
    # Cờ bản scan do bước parse tự nhận diện. None = không kết luận được, giữ nguyên cờ tài liệu.
    is_scanned: bool | None = None


@dataclass(frozen=True)
class ChunkRecord:
    id: str
    document_id: str
    chunk_index: int
    text: str
    vector_id: str
    search_text: str = ""
    # Kết quả tách từ tiếng Việt của ``search_text`` (rỗng = BM25 tách tại chỗ lúc dựng chỉ mục).
    tokenized_text: str = ""
    token_count: int | None = None
    metadata: dict | None = None
    embedding: list[float] | None = None
    embedding_signature: str | None = None
    chunk_strategy: str = "legal"
    # Vị trí [start, end) trong documents.extracted_text; None khi chưa định vị được.
    start_offset: int | None = None
    end_offset: int | None = None
    section_path: str | None = None


# Số đoạn hiển thị cho quản trị chỉ tính bộ legal; bộ fixed là bản sao song song để thực nghiệm.
DEFAULT_CHUNK_STRATEGY = "legal"

# Độ dài cột chunks.section_path (VARCHAR(500)); Postgres từ chối chuỗi dài hơn.
SECTION_PATH_MAX_LENGTH = 500


def chunk_section_path(section_path: str | None) -> str | None:
    """Giá trị cột ``section_path``: cắt theo độ dài cột, chuỗi rỗng lưu NULL."""
    return (section_path or "")[:SECTION_PATH_MAX_LENGTH] or None


def replace_knowledge_base(
    session: Session,
    documents: list[DocumentRecord],
    chunks: list[ChunkRecord],
) -> None:
    for document in documents:
        if document.dataset_id is None:
            raise ValueError(f"Tài liệu {document.source_path} chưa thuộc nhóm tri thức nào.")
    clear_answer_cache(session)
    session.execute(delete(Document))
    session.flush()

    parsed_at = datetime.now(timezone.utc)
    session.add_all(
        Document(
            id=document.id,
            dataset_id=document.dataset_id,
            source_path=document.source_path,
            title=document.title,
            file_type=document.file_type,
            content_hash=document.content_hash,
            status="active",
            parsed_text=document.parsed_text,
            parsed_at=parsed_at if document.parsed_text is not None else None,
            document_metadata=document.metadata,
        )
        for document in documents
    )
    session.flush()
    session.add_all(_chunk_model(chunk) for chunk in chunks)
    session.flush()



def list_documents(
    session: Session, dataset_id: str | None = None
) -> list[tuple[Document, int]]:
    chunk_count = func.count(Chunk.id).label("chunk_count")
    query = (
        select(Document, chunk_count)
        .outerjoin(Chunk, _legal_chunks_of_document())
        .group_by(Document.id)
        .order_by(Document.updated_at.desc(), Document.title.asc())
    )
    if dataset_id is not None:
        query = query.where(Document.dataset_id == dataset_id)
    rows = session.execute(query).all()
    return [(document, count) for document, count in rows]


def _legal_chunks_of_document():
    # Điều kiện chiến lược phải nằm trong ON của outerjoin: đặt ở WHERE sẽ loại mất
    # tài liệu chưa có đoạn nào (processing / needs_review).
    return and_(Chunk.document_id == Document.id, Chunk.chunk_strategy == DEFAULT_CHUNK_STRATEGY)


def get_document_with_chunk_count(session: Session, document_id: str) -> tuple[Document, int] | None:
    chunk_count = func.count(Chunk.id).label("chunk_count")
    row = session.execute(
        select(Document, chunk_count)
        .outerjoin(Chunk, _legal_chunks_of_document())
        .where(Document.id == document_id)
        .group_by(Document.id)
    ).first()
    if row is None:
        return None
    return row[0], row[1]


def get_document_vector_ids(session: Session, document_id: str) -> list[str]:
    return list(session.scalars(select(Chunk.vector_id).where(Chunk.document_id == document_id)))


def get_document_id_by_source_path(session: Session, source_path: str) -> str | None:
    return session.scalar(select(Document.id).where(Document.source_path == source_path))


def get_document_parsers(session: Session) -> dict[str, str]:
    """Map source_path to the parser recorded at ingestion, for documents that have one."""
    parsers: dict[str, str] = {}
    for source_path, metadata in session.execute(select(Document.source_path, Document.document_metadata)):
        parser = (metadata or {}).get("parser")
        if isinstance(parser, str) and parser:
            parsers[source_path] = parser
    return parsers


def get_document_identities(session: Session) -> dict[str, tuple[str, str]]:
    """Map source_path to (id, dataset_id) để rebuild giữ identity khi nạp lại toàn bộ."""
    return {
        source_path: (doc_id, dataset_id)
        for source_path, doc_id, dataset_id in session.execute(
            select(Document.source_path, Document.id, Document.dataset_id)
        )
    }


def get_documents_by_ids(session: Session, document_ids: list[str]) -> list[Document]:
    if not document_ids:
        return []
    return list(session.scalars(select(Document).where(Document.id.in_(document_ids))))


def list_dataset_filenames(session: Session, dataset_id: str) -> dict[str, str]:
    """Map tên file (casefold) tới document id trong một dataset."""
    mapping: dict[str, str] = {}
    for doc_id, source_path in session.execute(
        select(Document.id, Document.source_path).where(Document.dataset_id == dataset_id)
    ):
        mapping[Path(source_path).name.casefold()] = doc_id
    return mapping


def get_edited_markdown(session: Session) -> dict[str, str]:
    """Map source_path to manually edited Markdown, which bulk re-parsing must keep."""
    rows = session.execute(
        select(Document.source_path, Document.parsed_text, Document.document_metadata).where(
            Document.parsed_text.is_not(None)
        )
    )
    return {
        source_path: text
        for source_path, text, metadata in rows
        if (metadata or {}).get("markdown_edited")
    }


def save_parsed_document(session: Session, document: DocumentRecord) -> Document:
    """Store a parse result or manual edit without touching the document's chunks.

    Existing chunks keep serving retrieval until the chunk step replaces them. The
    document stays "active" only when its text is unchanged since they were built.
    """
    now = datetime.now(timezone.utc)
    existing = session.get(Document, document.id)
    if existing is None:
        if document.dataset_id is None:
            raise ValueError(f"Tài liệu {document.source_path} chưa thuộc nhóm tri thức nào.")
        existing = Document(
            id=document.id,
            dataset_id=document.dataset_id,
            status="needs_review",
        )
        session.add(existing)
    else:
        if existing.status not in INACTIVE_DOCUMENT_STATUSES and (
            existing.status != "active" or existing.content_hash != document.content_hash
        ):
            existing.status = "needs_review"
        existing.updated_at = now
        if document.dataset_id is not None:
            existing.dataset_id = document.dataset_id
    existing.source_path = document.source_path
    # Bản ghi parse chỉ mang tên tệp. Giữ tên admin đã lưu khi tài liệu đã tồn tại.
    if not (existing.title and existing.title.strip()):
        existing.title = document.title
    existing.file_type = document.file_type
    existing.content_hash = document.content_hash
    existing.parsed_text = document.parsed_text
    existing.parsed_at = now
    # Cờ do quản trị viên đặt tay được giữ qua các lần parse (metadata ``is_scanned_source``).
    manual_scan = scan_flag.is_manual(existing.document_metadata)
    metadata = dict(document.metadata or {})
    existing.document_metadata = (
        scan_flag.with_source(metadata, manual=True) if manual_scan else metadata
    )
    # Cờ đặt tay thắng kết quả tự nhận diện; không kết luận được (None) thì giữ nguyên.
    if document.is_scanned is not None and not manual_scan:
        existing.is_scanned = document.is_scanned
    session.flush()
    return existing


def replace_document_chunks(session: Session, document: Document, chunks: list[ChunkRecord]) -> None:
    """Replace every chunk of a document; its chunks now match its parsed text.

    Hủy đệm của cả nhóm chứa tài liệu vì tập đoạn được truy xuất của nhóm đổi. Tài liệu
    là bản thay của một bản đang hiệu lực thì cùng giao dịch này chuyển bản cũ sang
    `superseded`.
    """
    invalidate_cache_for_document_groups(session, [document.id])
    session.execute(delete(Chunk).where(Chunk.document_id == document.id))
    session.flush()
    session.add_all(_chunk_model(chunk) for chunk in chunks)
    now = datetime.now(timezone.utc)
    if document.status not in INACTIVE_DOCUMENT_STATUSES:
        document.status = "active"
        if document.supersedes_id is not None:
            replaced = session.get(Document, document.supersedes_id)
            if replaced is not None and replaced.status == "active":
                replaced.status = "superseded"
                replaced.updated_at = now
    document.updated_at = now
    session.flush()


def _chunk_model(chunk: ChunkRecord) -> Chunk:
    return Chunk(
        id=chunk.id,
        document_id=chunk.document_id,
        chunk_index=chunk.chunk_index,
        text=chunk.text,
        search_text=chunk.search_text or chunk.text,
        tokenized_text=chunk.tokenized_text or "",
        token_count=chunk.token_count,
        vector_id=chunk.vector_id,
        embedding=chunk.embedding,
        embedding_signature=chunk.embedding_signature if chunk.embedding is not None else None,
        chunk_metadata=chunk.metadata,
        chunk_strategy=chunk.chunk_strategy,
        start_offset=chunk.start_offset,
        end_offset=chunk.end_offset,
        section_path=chunk_section_path(chunk.section_path),
    )


def delete_document(session: Session, document_id: str) -> Document | None:
    """Xóa hẳn một tài liệu (đoạn, đối tượng áp dụng đi kèm) và cập nhật chuỗi phiên bản.

    - Bản mới hơn trỏ `supersedes_id` vào tài liệu này phải mất liên kết trước, vì khóa
      ngoại không có ON DELETE; nếu không, xóa hẳn sẽ vi phạm ràng buộc.
    - Nếu bản bị xóa là bản thay thế hiện hành (chưa bị thay thế bởi bản khác) thì
      khôi phục trạng thái bản cũ tương ứng để không bị kẹt ở `superseded` vĩnh viễn.
    """
    document = session.get(Document, document_id)
    if document is None:
        return None
    cache_doc_ids = [document.id]
    replaced: Document | None = None
    if document.supersedes_id is not None and document.status != "superseded":
        replaced = session.get(Document, document.supersedes_id)
        if replaced is not None and replaced.status == "superseded":
            cache_doc_ids.append(replaced.id)
        else:
            replaced = None
    invalidate_cache_for_document_groups(session, cache_doc_ids)
    session.execute(
        update(Document).where(Document.supersedes_id == document.id).values(supersedes_id=None)
    )
    if replaced is not None:
        has_chunks = (
            session.scalar(select(Chunk.id).where(Chunk.document_id == replaced.id).limit(1))
            is not None
        )
        replaced.status = "active" if has_chunks else "needs_review"
        replaced.updated_at = datetime.now(timezone.utc)
    session.delete(document)
    session.flush()
    return document


def apply_document_move(
    session: Session,
    document: Document,
    target_id: str,
    new_source_path: str,
) -> None:
    """Cập nhật dataset/source của một tài liệu và chunk metadata đi kèm (không commit)."""
    invalidate_cache_for_groups(session, [document.dataset_id, target_id])
    document.dataset_id = target_id
    document.source_path = new_source_path
    metadata = dict(document.document_metadata or {})
    metadata["source"] = new_source_path
    metadata["file_name"] = Path(new_source_path).name
    document.document_metadata = metadata
    document.updated_at = datetime.now(timezone.utc)
    chunks = list(session.scalars(select(Chunk).where(Chunk.document_id == document.id)))
    for chunk in chunks:
        chunk_meta = dict(chunk.chunk_metadata or {})
        chunk_meta["source"] = new_source_path
        chunk_meta["source_name"] = Path(new_source_path).name
        chunk.chunk_metadata = chunk_meta
    session.flush()


@dataclass
class DeletedDatasetRecords:
    """Kết quả xóa nhóm trong DB; file nguồn và vector ngoài do pipeline xóa sau commit."""

    documents: int
    # Số đoạn bộ ``legal`` (khớp ``chunk_count`` của nhóm), không gồm bộ ``fixed``.
    chunks: int
    source_paths: list[str]
    # Vector của mọi đoạn (cả ``legal`` lẫn ``fixed``).
    vector_ids: list[str]


def delete_dataset_records(session: Session, dataset_id: str) -> DeletedDatasetRecords:
    """Xóa hẳn tài liệu + nhóm trong một transaction (không commit).

    - Tài liệu nhóm khác trỏ ``supersedes_id`` vào tài liệu bị xóa mất liên kết (khóa ngoại
      không có ON DELETE); nếu tài liệu bị xóa đang là bản thay thế hiện hành của một bản
      ``superseded`` ở nhóm khác thì bản cũ được khôi phục trạng thái, như ``delete_document``.
    - Câu hỏi gợi ý của nhóm còn nguyên, chỉ mất ``group_id``.
    """
    from app.db.models import SuggestedQuestion

    dataset = session.get(Dataset, dataset_id)
    if dataset is None:
        raise DatasetNotFound("Không tìm thấy nhóm tri thức.")
    rows = list(
        session.execute(
            select(Document.id, Document.source_path, Document.supersedes_id, Document.status).where(
                Document.dataset_id == dataset_id
            )
        )
    )
    document_ids = [row.id for row in rows]
    source_paths = [row.source_path for row in rows]
    vector_ids: list[str] = []
    chunk_count = 0
    if document_ids:
        deleted = set(document_ids)
        replaced_ids = {
            row.supersedes_id
            for row in rows
            if row.supersedes_id is not None and row.supersedes_id not in deleted and row.status != "superseded"
        }
        replaced = (
            [
                document
                for document in session.scalars(select(Document).where(Document.id.in_(replaced_ids)))
                if document.status == "superseded"
            ]
            if replaced_ids
            else []
        )
        invalidate_cache_for_document_groups(session, [*document_ids, *(document.id for document in replaced)])
        session.execute(
            update(Document).where(Document.supersedes_id.in_(document_ids)).values(supersedes_id=None)
        )
        for document in replaced:
            has_chunks = (
                session.scalar(select(Chunk.id).where(Chunk.document_id == document.id).limit(1))
                is not None
            )
            document.status = "active" if has_chunks else "needs_review"
            document.updated_at = datetime.now(timezone.utc)
        vector_ids = list(
            session.scalars(select(Chunk.vector_id).where(Chunk.document_id.in_(document_ids)))
        )
        chunk_count = session.scalar(
            select(func.count())
            .select_from(Chunk)
            .where(Chunk.document_id.in_(document_ids), Chunk.chunk_strategy == DEFAULT_CHUNK_STRATEGY)
        ) or 0
        session.execute(delete(Document).where(Document.dataset_id == dataset_id))
        session.flush()
    session.execute(
        update(SuggestedQuestion).where(SuggestedQuestion.group_id == dataset_id).values(group_id=None)
    )
    session.delete(dataset)
    session.flush()
    return DeletedDatasetRecords(
        documents=len(document_ids),
        chunks=chunk_count,
        source_paths=source_paths,
        vector_ids=vector_ids,
    )


def get_document_preview_text(session: Session, document_id: str, limit: int = 2500) -> str | None:
    texts = list(
        session.scalars(
            select(Chunk.text)
            .where(Chunk.document_id == document_id, Chunk.chunk_strategy == DEFAULT_CHUNK_STRATEGY)
            .order_by(Chunk.chunk_index)
            .limit(4)
        )
    )
    if not texts:
        return None
    joined = "\n\n".join(texts)
    if len(joined) <= limit:
        return joined
    return joined[:limit].rstrip() + "…"


def get_document_full_text(session: Session, document_id: str) -> str | None:
    """Tái tạo toàn văn tài liệu từ tất cả các đoạn (chunks) trong cơ sở dữ liệu."""
    texts = list(
        session.scalars(
            select(Chunk.text)
            .where(Chunk.document_id == document_id, Chunk.chunk_strategy == DEFAULT_CHUNK_STRATEGY)
            .order_by(Chunk.chunk_index.asc())
        ).all()
    )
    if not texts:
        return None
    return "\n\n".join(texts)


def get_document_chunks(
    session: Session,
    document_id: str,
    offset: int = 0,
    limit: int = 100,
    strategy: str = DEFAULT_CHUNK_STRATEGY,
) -> list[Chunk]:
    return list(
        session.scalars(
            select(Chunk)
            .where(Chunk.document_id == document_id, Chunk.chunk_strategy == strategy)
            .order_by(Chunk.chunk_index)
            .offset(offset)
            .limit(limit)
        )
    )


def serialize_document(
    document: Document, chunk_count: int, size_bytes: int | None = None, stale_chunk_count: int = 0
) -> dict:
    metadata = document.document_metadata if isinstance(getattr(document, "document_metadata", None), dict) else (getattr(document, "document_metadata", None) or {})
    # Tương thích test cũ dùng SimpleNamespace chưa có dataset_id.
    dataset_id = getattr(document, "dataset_id", None)
    file_name = Path(document.source_path).name
    if size_bytes is None:
        raw_size = metadata.get("size_bytes") if isinstance(metadata, dict) else None
        size_bytes = raw_size if isinstance(raw_size, int) else None
    return {
        "id": document.id,
        "dataset_id": dataset_id,
        "title": document.title or Path(document.source_path).stem,
        "file_name": file_name,
        "source_path": document.source_path,
        "file_type": document.file_type,
        "status": document.status,
        "markdown_edited": bool(metadata.get("markdown_edited")),
        # Set only once Markdown is stored, so clients know whether it can be edited or chunked.
        "parsed_at": document.parsed_at,
        "chunk_count": chunk_count,
        # Đoạn chưa có vector của mô hình nhúng đang chạy (chỉ tìm được bằng BM25).
        "stale_chunk_count": stale_chunk_count,
        "size_bytes": size_bytes,
        # Metadata nghiệp vụ mục 2.6 (màn A2); getattr vì test cũ dùng SimpleNamespace.
        "source": getattr(document, "source", None),
        "is_official": bool(getattr(document, "is_official", False)),
        "is_scanned": bool(getattr(document, "is_scanned", False)),
        "issued_date": getattr(document, "issued_date", None),
        "expiry_date": getattr(document, "expiry_date", None),
        "version": getattr(document, "version", None) or 1,
        "supersedes_id": getattr(document, "supersedes_id", None),
        "created_at": document.created_at,
        "updated_at": document.updated_at,
    }


def serialize_markdown(document: Document) -> dict:
    """A document's stored Markdown with the hash an editor sends back to detect conflicts."""
    return {
        "document_id": document.id,
        "text": document.parsed_text,
        "content_hash": document.content_hash,
        "status": document.status,
        "parsed_at": document.parsed_at,
        "markdown_edited": bool((document.document_metadata or {}).get("markdown_edited")),
    }


def ensure_conversation(
    session: Session,
    conversation_id: str | None,
    user_id: str | None = None,
    title: str | None = None,
) -> Conversation | None:
    """Trả hội thoại theo id nếu thuộc owner (user_id), hoặc tạo mới.

    Nếu hội thoại tồn tại mà ``user_id`` khác ``conversations.user_id`` trả về
    None: caller (route chat) phải trả 404, tránh nối tiếp hội thoại của phiên
    khác. ``user_id`` lúc này là owner key của phiên ẩn danh, không phải giá trị
    client tự khai.
    """
    if conversation_id:
        conversation = session.get(Conversation, conversation_id)
        if conversation is not None:
            if user_id is not None and conversation.user_id != user_id:
                return None
            return conversation

    conversation = Conversation(id=conversation_id or str(uuid4()), user_id=user_id, title=title)
    session.add(conversation)
    session.flush()
    return conversation


def add_message(
    session: Session,
    conversation_id: str,
    role: str,
    content: str,
    metadata: dict | None = None,
    **columns,
) -> Message:
    """``columns``: cột mục 2.6 của messages (answer_status, rewritten_question, latency_ms…)."""
    message = Message(
        id=str(uuid4()),
        conversation_id=conversation_id,
        role=role,
        content=content,
        message_metadata=metadata,
        created_at=datetime.now(timezone.utc),
        **columns,
    )
    session.add(message)
    session.execute(
        update(Conversation)
        .where(Conversation.id == conversation_id)
        .values(updated_at=func.now())
    )
    session.flush()
    return message


def get_recent_conversation_history(
    session: Session,
    conversation_id: str,
    max_messages: int,
    max_chars: int,
) -> list[dict[str, str]]:
    if max_messages <= 0 or max_chars <= 0:
        return []

    messages = list(
        session.scalars(
            select(Message)
            .where(Message.conversation_id == conversation_id)
            .order_by(Message.created_at.desc())
            .limit(max_messages)
        )
    )
    chronological = [
        {"role": message.role, "content": message.content}
        for message in reversed(messages)
        if message.role in {"user", "assistant"} and not _is_interrupted_answer(message)
    ]
    return limit_history(chronological, max_messages=max_messages, max_chars=max_chars)


def _is_interrupted_answer(message: Message) -> bool:
    """Câu trả lời bị client ngắt giữa chừng: không đưa vào history (câu hỏi vẫn giữ)."""
    return message.role == "assistant" and bool((message.message_metadata or {}).get("interrupted"))


def update_message_metadata(session: Session, message_id: str, patch: dict) -> Message | None:
    """Gộp ``patch`` vào metadata của tin nhắn; trả None nếu không tìm thấy tin nhắn.

    Gán dict mới (không sửa tại chỗ) để SQLAlchemy nhận thay đổi của cột JSON.
    """
    message = session.get(Message, message_id)
    if message is None:
        return None
    message.message_metadata = {**(message.message_metadata or {}), **patch}
    session.flush()
    return message


def limit_history(
    messages: list[dict[str, str]],
    max_messages: int,
    max_chars: int,
) -> list[dict[str, str]]:
    """Keep the newest complete messages that fit within both memory limits."""
    if max_messages <= 0 or max_chars <= 0:
        return []

    selected: list[dict[str, str]] = []
    remaining_chars = max_chars
    for message in reversed(messages[-max_messages:]):
        content = message.get("content", "").strip()
        if not content or remaining_chars <= 0:
            continue
        if len(content) > remaining_chars:
            content = content[:remaining_chars].rstrip()
        selected.append({"role": message.get("role", "user"), "content": content})
        remaining_chars -= len(content)
    return list(reversed(selected))


def add_message_sources(session: Session, message_id: str, sources: list[dict]) -> None:
    if not sources:
        return

    chunk_ids = [source.get("chunk_id") for source in sources if source.get("chunk_id")]
    existing_chunk_ids = set(
        session.scalars(select(Chunk.id).where(Chunk.id.in_(chunk_ids))).all()
    ) if chunk_ids else set()

    numbered = numbered_contexts(sources)
    rows = []
    for source, (computed_no, _) in zip(sources, numbered):
        explicit = source.get("citation_no") or source.get("citation_id")
        rows.append(
            MessageSource(
                id=str(uuid4()),
                message_id=message_id,
                chunk_id=source.get("chunk_id") if source.get("chunk_id") in existing_chunk_ids else None,
                citation_no=int(explicit) if explicit else computed_no,
                score=source.get("score"),
                excerpt=source.get("text"),
            )
        )
    session.add_all(rows)


def get_document_citation_info(session: Session, document_ids: list[str]) -> dict[str, dict]:
    """Tên văn bản, ngày ban hành, nguồn chính thức và đối tượng cho nguồn trích dẫn (Bảng 3, CN03)."""
    ids = sorted({doc_id for doc_id in document_ids if doc_id})
    if not ids:
        return {}
    rows = session.execute(
        select(Document.id, Document.title, Document.file_name, Document.issued_date, Document.is_official).where(
            Document.id.in_(ids)
        )
    ).all()
    audiences_by_doc: dict[str, list[dict[str, str | None]]] = {}
    audience_rows = session.scalars(
        select(Audience).where(Audience.document_id.in_(ids), Audience.chunk_id.is_(None))
    )
    for item in audience_rows:
        audiences_by_doc.setdefault(item.document_id, []).append({"cohort": item.cohort, "major": item.major})
    return {
        doc_id: {
            "document_title": title or file_name,
            "issued_date": issued.isoformat() if issued else None,
            "is_official": bool(is_official),
            "audiences": audiences_by_doc.get(doc_id, []),
        }
        for doc_id, title, file_name, issued, is_official in rows
    }


def load_context_info(session: Session, contexts: list[dict]) -> dict[str, dict]:
    """Tên văn bản, ngày ban hành và **mọi** dòng ``audiences`` của các đoạn trong ngữ cảnh (QT4).

    Một truy vấn tài liệu và một truy vấn ``audiences`` cho cả lượt hỏi. Khác
    :func:`get_document_citation_info` (chỉ dòng cấp tài liệu, dùng cho nguồn trích dẫn), ở đây
    trả cả dòng cấp đoạn để bên gọi tự chọn dòng có hiệu lực bằng ``effective_rows``.
    Đoạn không có ``document_id`` bị bỏ qua; không đoạn nào có thì không truy vấn.
    """
    ids = sorted({str(context["document_id"]) for context in contexts if context.get("document_id")})
    if not ids:
        return {}
    rows = session.execute(
        select(Document.id, Document.title, Document.file_name, Document.issued_date).where(Document.id.in_(ids))
    ).all()
    audiences_by_doc: dict[str, list[dict]] = {}
    audience_rows = session.execute(
        select(Audience.document_id, Audience.chunk_id, Audience.cohort, Audience.major).where(
            Audience.document_id.in_(ids)
        )
    ).all()
    for document_id, chunk_id, cohort, major in audience_rows:
        audiences_by_doc.setdefault(str(document_id), []).append(
            {"chunk_id": chunk_id, "cohort": cohort, "major": major}
        )
    return {
        doc_id: {
            "document_title": title or file_name,
            "issued_date": issued.isoformat() if issued else None,
            "audiences": audiences_by_doc.get(doc_id, []),
        }
        for doc_id, title, file_name, issued in rows
    }


def get_group_contact(session: Session, document_id: str | None) -> tuple[str | None, str | None]:
    """Phòng ban và liên hệ của nhóm chứa tài liệu; không có thì của nhóm mặc định (QT2)."""
    group = None
    if document_id:
        group = session.scalar(
            select(Dataset).join(Document, Document.dataset_id == Dataset.id).where(Document.id == document_id)
        )
    if group is None or not (group.department or "").strip():
        group = session.scalar(select(Dataset).where(Dataset.is_default.is_(True))) or group
    if group is None:
        return None, None
    return group.department or None, group.contact


def get_cache_epochs(session: Session) -> dict[str, int]:
    """cache_epoch của các nhóm đang bật, đọc trước khi truy xuất (QT6, CN13)."""
    rows = session.execute(select(Dataset.id, Dataset.cache_epoch).where(Dataset.enabled.is_(True))).all()
    return {group_id: epoch for group_id, epoch in rows}


# ==========================================
# Lịch sử hội thoại
# ==========================================
def list_conversations(
    session: Session,
    limit: int = 50,
    offset: int = 0,
    user_id: str | None = None,
) -> tuple[list[tuple[Conversation, int]], int]:
    """Trả về các hội thoại kèm số tin nhắn, mới cập nhật trước.

    Bỏ qua hội thoại rỗng: mỗi lần mở màn chat mà không hỏi gì cũng có thể tạo ra
    một bản ghi, và chúng sẽ làm nhiễu danh sách bên thanh bên.
    """
    message_count = (
        select(Message.conversation_id, func.count(Message.id).label("total"))
        .group_by(Message.conversation_id)
        .subquery()
    )

    base = (
        select(Conversation, func.coalesce(message_count.c.total, 0))
        .join(message_count, message_count.c.conversation_id == Conversation.id)
        .where(message_count.c.total > 0)
    )
    if user_id:
        base = base.where(Conversation.user_id == user_id)

    total = session.scalar(select(func.count()).select_from(base.subquery())) or 0
    rows = session.execute(
        base.order_by(Conversation.updated_at.desc()).limit(limit).offset(offset)
    ).all()
    return [(row[0], row[1]) for row in rows], total


def get_conversation(session: Session, conversation_id: str) -> Conversation | None:
    return session.get(Conversation, conversation_id)


def get_owned_conversation(
    session: Session,
    conversation_id: str,
    owner_key: str,
) -> Conversation | None:
    """Hội thoại chỉ khi thuộc owner key cho trước; ngược lại None (route trả 404)."""
    conversation = session.get(Conversation, conversation_id)
    if conversation is None or conversation.user_id != owner_key:
        return None
    return conversation


def get_conversation_messages(session: Session, conversation_id: str) -> list[Message]:
    return list(
        session.scalars(
            select(Message)
            .where(Message.conversation_id == conversation_id)
            .order_by(Message.created_at.asc())
        ).all()
    )


def rename_conversation(session: Session, conversation_id: str, title: str) -> Conversation | None:
    conversation = session.get(Conversation, conversation_id)
    if conversation is None:
        return None
    conversation.title = title
    session.flush()
    return conversation


def delete_conversation(session: Session, conversation_id: str) -> bool:
    conversation = session.get(Conversation, conversation_id)
    if conversation is None:
        return False
    # Message và MessageSource có ondelete="CASCADE" nên bị xoá theo.
    session.delete(conversation)
    session.flush()
    return True


def delete_conversations_for_owner(session: Session, owner_key: str) -> int:
    """Xoá mọi hội thoại (kể cả hội thoại rỗng) của đúng một owner; trả số hội thoại đã xoá.

    Owner rỗng không xoá gì: hội thoại cũ không có ``user_id`` không thuộc phiên nào.
    Xoá qua ORM từng bản ghi để Message/MessageSource bị xoá theo như ``delete_conversation``.
    """
    if not owner_key:
        return 0
    conversations = session.scalars(select(Conversation).where(Conversation.user_id == owner_key)).all()
    for conversation in conversations:
        session.delete(conversation)
    session.flush()
    return len(conversations)


def invalidate_cache_for_document_groups(session: Session, document_ids: list[str]) -> None:
    """QT6: hủy đệm của mọi nhóm chứa các tài liệu (trước khi đoạn của chúng bị thay/xóa)."""
    group_ids = list(
        session.scalars(select(Document.dataset_id).where(Document.id.in_(document_ids)).distinct())
    )
    invalidate_cache_for_groups(session, group_ids)


def invalidate_cache_for_groups(session: Session, group_ids: list[str]) -> None:
    from app.cache import answer_cache

    answer_cache.invalidate_groups(session, group_ids)


def clear_answer_cache(session: Session) -> None:
    from app.cache import answer_cache

    answer_cache.clear_all(session)


def get_document_official_flags(session: Session, document_ids: list[str]) -> dict[str, bool]:
    """Cờ văn bản chính thức theo ``document_id``, một truy vấn cho cả lượt truy xuất (A1).

    Gắn sau khi có tập kết quả thay vì join vào truy vấn vector: đường nhanh của vector store cố ý
    không join bảng tài liệu để giữ query plan HNSW, nên thêm join sẽ đổi kế hoạch truy vấn của mọi
    lượt hỏi chỉ để lấy một cờ boolean.
    """
    ids = sorted({str(document_id) for document_id in document_ids if document_id})
    if not ids:
        return {}
    rows = session.execute(select(Document.id, Document.is_official).where(Document.id.in_(ids))).all()
    return {document_id: bool(is_official) for document_id, is_official in rows}
