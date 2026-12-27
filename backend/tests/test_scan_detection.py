"""Nhận diện bản scan và OCR theo từng tệp (UC07 3a, ticket 12).

Kiểm hành vi nhìn thấy từ bên ngoài: cờ bản scan, chế độ OCR của lượt parse, trạng thái tài
liệu sau khi trích xuất, và việc cờ đặt tay thắng kết quả tự nhận diện.
"""

from __future__ import annotations

from datetime import date
from io import BytesIO
from pathlib import Path

import pytest
from sqlalchemy import create_engine, event, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.config import settings
from app.db.models import Base, Chunk, Dataset, Document
from app.embeddings.models import HashEmbeddingModel
from app.ingestion.pipeline import IngestionPipeline
from app.parsers import docling
from app.parsers.scanned import detect_scanned_pdf

DATASET_ID = "ds-scan"
LONG_LINE = "Hoc phi mot tin chi nam hoc moi la bao nhieu tien vay thay co"


class _RecordingStore:
    collection_name = "scan-test"

    def __init__(self) -> None:
        self.added: list[str] = []

    def reset(self) -> None:
        self.added.clear()

    def add(self, chunks, embeddings) -> None:
        self.added.extend(item["id"] for item in chunks)

    def delete(self, ids) -> None:
        pass

    def search(self, query_embedding, top_k, dataset_ids=None):
        return []


def _pdf(*, text: str | None, pages: int = 2) -> bytes:
    """PDF tổng hợp: có ``text`` thì mỗi trang có một dòng chữ, None thì tờ giấy trắng (như scan)."""
    from pypdf import PdfWriter
    from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject

    writer = PdfWriter()
    for _ in range(pages):
        writer.add_blank_page(width=595, height=842)
    if text is not None:
        for page in writer.pages:
            stream = DecodedStreamObject()
            stream.set_data(f"BT /F1 12 Tf 72 780 Td ({text}) Tj ET".encode())
            page[NameObject("/Contents")] = stream
            font = DictionaryObject()
            font[NameObject("/Type")] = NameObject("/Font")
            font[NameObject("/Subtype")] = NameObject("/Type1")
            font[NameObject("/BaseFont")] = NameObject("/Helvetica")
            fonts = DictionaryObject()
            fonts[NameObject("/F1")] = font
            resources = DictionaryObject()
            resources[NameObject("/Font")] = fonts
            page[NameObject("/Resources")] = resources
    buffer = BytesIO()
    writer.write(buffer)
    return buffer.getvalue()


def test_blank_pdf_is_detected_as_a_scan(tmp_path: Path) -> None:
    path = tmp_path / "scan.pdf"
    path.write_bytes(_pdf(text=None))

    assert detect_scanned_pdf(path) is True


def test_pdf_with_text_layer_is_not_a_scan(tmp_path: Path) -> None:
    path = tmp_path / "van-ban.pdf"
    path.write_bytes(_pdf(text=LONG_LINE))

    assert detect_scanned_pdf(path) is False


def test_non_pdf_is_inconclusive(tmp_path: Path) -> None:
    path = tmp_path / "note.docx"
    path.write_bytes(b"PK\x03\x04")

    assert detect_scanned_pdf(path) is None


def test_unreadable_pdf_is_inconclusive_rather_than_a_scan(tmp_path: Path) -> None:
    path = tmp_path / "broken.pdf"
    path.write_bytes(b"%PDF khong phai pdf that")

    assert detect_scanned_pdf(path) is None


@pytest.fixture
def pipeline_env(tmp_path: Path, monkeypatch):
    engine = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool, future=True
    )

    @event.listens_for(engine, "connect")
    def _fk(dbapi_connection, connection_record) -> None:
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, autoflush=False, autocommit=False, future=True)
    with factory() as session:
        session.add(Dataset(id=DATASET_ID, name="Scan"))
        session.commit()
    monkeypatch.setattr("app.ingestion.pipeline.SessionLocal", factory)
    monkeypatch.setattr("app.ingestion.pipeline.init_db", lambda: None)
    monkeypatch.setattr("app.ingestion.pipeline.invalidate_bm25_cache", lambda: None)
    monkeypatch.setattr(settings, "documents_path", tmp_path / "data")
    monkeypatch.setattr(settings, "converted_documents_path", tmp_path / "cache")
    monkeypatch.setattr(settings, "docling_ocr_enabled", False)
    seen_ocr: list[bool | None] = []

    def convert(path, ocr=None, **kwargs):
        seen_ocr.append(ocr)
        return "# Văn bản\n\nNội dung trích xuất."

    monkeypatch.setattr(docling, "convert_with_docling", convert)
    pipeline = IngestionPipeline(embedding_model=HashEmbeddingModel(), vector_store=_RecordingStore())
    return pipeline, factory, seen_ocr


def _document(factory, document_id: str) -> Document:
    with factory() as session:
        return session.get(Document, document_id)


def _chunk_count(factory, document_id: str) -> int:
    with factory() as session:
        return len(session.scalars(select(Chunk).where(Chunk.document_id == document_id)).all())


def test_scanned_pdf_turns_ocr_on_for_that_parse_only(pipeline_env) -> None:
    pipeline, factory, seen_ocr = pipeline_env

    result = pipeline.parse_upload("scan.pdf", _pdf(text=None), dataset_id=DATASET_ID)

    assert seen_ocr == [True]
    assert result["is_scanned"] is True
    assert _document(factory, result["id"]).is_scanned is True


def test_pdf_with_text_layer_keeps_ocr_off_and_goes_straight_to_chunking(pipeline_env) -> None:
    pipeline, factory, seen_ocr = pipeline_env

    result = pipeline.parse_upload("van-ban.pdf", _pdf(text=LONG_LINE), dataset_id=DATASET_ID)

    assert seen_ocr == [False]  # không OCR: công tắc chung đang tắt
    assert result["is_scanned"] is False
    assert _document(factory, result["id"]).is_scanned is False


def test_global_ocr_switch_still_forces_ocr_for_text_pdfs(tmp_path: Path, monkeypatch) -> None:
    """Công tắc chung bật = "luôn OCR mọi tệp", kể cả PDF có lớp chữ."""
    path = tmp_path / "van-ban.pdf"
    path.write_bytes(_pdf(text=LONG_LINE))
    monkeypatch.setattr(settings, "converted_documents_path", tmp_path / "cache")
    conversions: list[bool | None] = []

    def convert(file_path, on_progress=None, ocr=None):
        conversions.append(ocr)
        return "# Văn bản\n\nNội dung."

    monkeypatch.setattr(docling, "convert_with_docling", convert)
    monkeypatch.setattr(settings, "docling_ocr_enabled", True)

    docling.DoclingParser().parse(path)

    # Công tắc chung quyết định chế độ khi lượt parse không ép: OCR bật.
    assert conversions == [True]


def test_ocr_and_non_ocr_parses_use_separate_cache_entries(tmp_path: Path, monkeypatch) -> None:
    """Đệm tách theo chế độ OCR: cùng tệp, khác chế độ thì không trả nhầm kết quả."""
    path = tmp_path / "van-ban.pdf"
    path.write_bytes(_pdf(text=LONG_LINE))
    monkeypatch.setattr(settings, "converted_documents_path", tmp_path / "cache")
    conversions: list[bool | None] = []

    def convert(file_path, on_progress=None, ocr=None):
        conversions.append(ocr)
        return f"# Văn bản\n\nChế độ OCR={ocr}."

    monkeypatch.setattr(docling, "convert_with_docling", convert)
    parser = docling.DoclingParser()

    without_ocr = parser.parse(path, ocr=False)
    with_ocr = parser.parse(path, ocr=True)
    # Lần thứ hai mỗi chế độ dùng lại đệm, không chuyển đổi lại.
    assert parser.parse(path, ocr=False) == without_ocr
    assert parser.parse(path, ocr=True) == with_ocr

    assert "OCR=False" in without_ocr
    assert "OCR=True" in with_ocr
    assert conversions == [False, True]


def test_manual_scan_flag_wins_over_detection_on_parse(pipeline_env) -> None:
    pipeline, factory, _seen_ocr = pipeline_env

    stored = pipeline.store_upload(
        "co-chu.pdf",
        _pdf(text=LONG_LINE),
        dataset_id=DATASET_ID,
        title="Văn bản có chữ",
        issued_date=date(2026, 1, 1),
        is_scanned=True,
    )
    assert _document(factory, stored["id"]).is_scanned is True

    parsed = pipeline.parse_path(
        settings.documents_path / "datasets" / DATASET_ID / "co-chu.pdf",
        document_id=stored["id"],
    )

    # Cờ đặt tay thắng kết quả tự nhận diện (tệp có lớp chữ nhưng admin khai là bản scan).
    assert parsed["is_scanned"] is True
    assert _document(factory, stored["id"]).is_scanned is True


def test_manual_scan_flag_also_turns_ocr_on_for_that_parse(pipeline_env) -> None:
    """Ticket 12: lần parse đó phải dùng **đúng lựa chọn của người**, kể cả chế độ OCR.

    Tệp có lớp chữ nhưng admin đã khai là bản scan: bộ dò thấy chữ nên trước đây parse không OCR,
    trái với ý người đặt cờ — OCR mới là thứ khiến bản scan đọc được.
    """
    pipeline, factory, seen_ocr = pipeline_env

    stored = pipeline.store_upload(
        "co-chu-nhung-la-scan.pdf",
        _pdf(text=LONG_LINE),
        dataset_id=DATASET_ID,
        title="Có chữ nhưng admin khai là bản scan",
        issued_date=date(2026, 1, 1),
        is_scanned=True,
    )

    pipeline.parse_path(
        settings.documents_path / "datasets" / DATASET_ID / "co-chu-nhung-la-scan.pdf",
        document_id=stored["id"],
    )

    assert seen_ocr == [True]


def test_manual_flag_saying_not_a_scan_keeps_ocr_off(pipeline_env) -> None:
    pipeline, factory, seen_ocr = pipeline_env

    stored = pipeline.store_upload(
        "scan-nhung-khong-phai.pdf",
        _pdf(text=None),
        dataset_id=DATASET_ID,
        title="Admin khai không phải bản scan",
        issued_date=date(2026, 1, 1),
        is_scanned=False,
    )

    parsed = pipeline.parse_path(
        settings.documents_path / "datasets" / DATASET_ID / "scan-nhung-khong-phai.pdf",
        document_id=stored["id"],
    )

    assert parsed["is_scanned"] is False
    # Cờ đặt tay = không phải bản scan thì không bật OCR riêng cho tệp (theo công tắc chung).
    assert seen_ocr == [False]


def test_manual_flag_cleared_lets_detection_decide_again(pipeline_env) -> None:
    pipeline, factory, _seen_ocr = pipeline_env

    stored = pipeline.store_upload(
        "that-la-scan.pdf",
        _pdf(text=LONG_LINE),
        dataset_id=DATASET_ID,
        title="Khai nhầm là scan",
        issued_date=date(2026, 1, 1),
        is_scanned=True,
    )
    with factory() as session:
        document = session.get(Document, stored["id"])
        document.is_scanned = False
        document.document_metadata = {**document.document_metadata, "is_scanned_source": "manual"}
        session.commit()

    parsed = pipeline.parse_path(
        settings.documents_path / "datasets" / DATASET_ID / "that-la-scan.pdf",
        document_id=stored["id"],
    )

    assert parsed["is_scanned"] is False


def test_scanned_document_is_chunked_and_indexed(pipeline_env) -> None:
    """Bản scan qua bước trích xuất nền thì được chia đoạn và lập chỉ mục, vẫn bật OCR."""
    pipeline, factory, seen_ocr = pipeline_env

    stored = pipeline.store_upload(
        "scan.pdf",
        _pdf(text=None),
        dataset_id=DATASET_ID,
        title="Bản scan",
        issued_date=date(2026, 1, 1),
    )

    result = pipeline.extract_document(
        settings.documents_path / "datasets" / DATASET_ID / "scan.pdf",
        document_id=stored["id"],
    )

    assert result["indexed"] is True
    assert result["is_scanned"] is True
    assert seen_ocr == [True]
    assert _chunk_count(factory, stored["id"]) > 0
    assert _document(factory, stored["id"]).status == "active"
    assert _document(factory, stored["id"]).is_scanned is True


def test_scanned_replacement_supersedes_the_active_document(pipeline_env) -> None:
    """Bản scan làm phiên bản mới thì bản đang hiệu lực thành đã thay thế ngay sau trích xuất."""
    pipeline, factory, _seen_ocr = pipeline_env

    previous = pipeline.store_upload(
        "ban-cu.pdf",
        _pdf(text=LONG_LINE),
        dataset_id=DATASET_ID,
        title="Bản cũ",
        issued_date=date(2025, 1, 1),
    )
    pipeline.extract_document(
        settings.documents_path / "datasets" / DATASET_ID / "ban-cu.pdf",
        document_id=previous["id"],
    )
    assert _document(factory, previous["id"]).status == "active"

    replacement = pipeline.store_upload(
        "ban-moi.pdf",
        _pdf(text=None),
        dataset_id=DATASET_ID,
        title="Bản scan mới",
        issued_date=date(2026, 1, 1),
    )
    with factory() as session:
        document = session.get(Document, replacement["id"])
        document.supersedes_id = previous["id"]
        session.commit()

    pipeline.extract_document(
        settings.documents_path / "datasets" / DATASET_ID / "ban-moi.pdf",
        document_id=replacement["id"],
    )

    assert _document(factory, previous["id"]).status == "superseded"
    assert _document(factory, replacement["id"]).status == "active"
    assert _document(factory, replacement["id"]).is_scanned is True


def test_text_document_is_chunked_and_indexed(pipeline_env) -> None:
    pipeline, factory, _seen_ocr = pipeline_env

    stored = pipeline.store_upload(
        "van-ban.pdf",
        _pdf(text=LONG_LINE),
        dataset_id=DATASET_ID,
        title="Văn bản",
        issued_date=date(2026, 1, 1),
    )

    result = pipeline.extract_document(
        settings.documents_path / "datasets" / DATASET_ID / "van-ban.pdf",
        document_id=stored["id"],
    )

    assert result["indexed"] is True
    assert result["is_scanned"] is False
    assert _chunk_count(factory, stored["id"]) > 0
