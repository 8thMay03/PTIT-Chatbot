"""Nhận diện bản scan và cờ đặt tay qua API thông tin tài liệu (A1 ticket 14, mục 4 và 5).

Hai lỗi liên quan nhau:

- Form sửa thông tin luôn gửi ``is_scanned``, nên **mọi** lần lưu (kể cả chỉ sửa tên văn bản)
  đều đánh dấu cờ là "đặt tay" và bộ dò thôi chạy lại cho tài liệu đó — không có đường quay về.
- Cờ "không phải bản scan" không tắt OCR của lượt parse, nên công tắc chung đang bật vẫn OCR
  đúng tệp người ta vừa khai là không cần OCR.
"""

from __future__ import annotations

from datetime import date


from app.core import scan_flag
from app.core.config import settings
from app.db.models import Document


from tests.test_scan_detection import DATASET_ID, LONG_LINE, _pdf, pipeline_env  # noqa: F401

# ==========================================
# Mục 4 — cờ đặt tay chỉ bật khi người dùng thật sự đổi nó
# ==========================================


def _seed_document(api_db, *, is_scanned: bool, metadata: dict | None = None) -> str:
    with api_db() as session:
        from app.db.models import Dataset

        if session.get(Dataset, "ds-meta") is None:
            session.add(Dataset(id="ds-meta", name="Nhóm"))
        document = Document(
            id="doc-meta",
            dataset_id="ds-meta",
            source_path="data/datasets/ds-meta/van-ban.pdf",
            file_name="van-ban.pdf",
            title="Văn bản",
            content_hash="hash",
            status="active",
            is_official=True,
            is_scanned=is_scanned,
            issued_date=date(2026, 1, 1),
            document_metadata=dict(metadata or {}),
        )
        session.add(document)
        session.commit()
        return "doc-meta"


def _metadata(api_db) -> dict | None:
    with api_db() as session:
        document = session.get(Document, "doc-meta")
        assert document is not None
        return dict(document.document_metadata or {}) if document.document_metadata else None


def test_saving_metadata_without_changing_the_flag_does_not_mark_it_manual(api_db, admin_client) -> None:
    """Sửa mỗi tên văn bản: form vẫn gửi ``is_scanned`` nhưng cờ **không** thành đặt tay.

    Trước khi sửa, mọi lần lưu đều ghi ``is_scanned_source = "manual"``, khoá vĩnh viễn bộ dò.
    """
    _seed_document(api_db, is_scanned=False)

    response = admin_client.patch(
        "/api/documents/doc-meta/metadata",
        json={"title": "Tên mới", "is_scanned": False},
    )

    assert response.status_code == 200
    assert response.json()["is_scanned_source"] == "auto"
    metadata = _metadata(api_db)
    assert not scan_flag.is_manual(metadata)


def test_changing_the_flag_marks_it_manual(api_db, admin_client) -> None:
    _seed_document(api_db, is_scanned=False)

    response = admin_client.patch(
        "/api/documents/doc-meta/metadata",
        json={"title": "Văn bản", "is_scanned": True},
    )

    assert response.status_code == 200
    assert response.json()["is_scanned_source"] == "manual"
    metadata = _metadata(api_db)
    assert scan_flag.is_manual(metadata)


def test_flag_can_be_returned_to_automatic_detection(api_db, admin_client) -> None:
    """Đường quay về: đặt ``is_scanned_source="auto"`` để lần parse sau bộ dò quyết định lại."""
    _seed_document(api_db, is_scanned=True, metadata={scan_flag.MANUAL_SCAN_KEY: "manual"})

    response = admin_client.patch(
        "/api/documents/doc-meta/metadata",
        json={"is_scanned_source": "auto"},
    )

    assert response.status_code == 200
    assert response.json()["is_scanned_source"] == "auto"
    metadata = _metadata(api_db)
    assert not scan_flag.is_manual(metadata)


def test_metadata_response_reports_the_flag_source(api_db, admin_client) -> None:
    _seed_document(api_db, is_scanned=False)

    body = admin_client.get("/api/documents/doc-meta/metadata").json()

    assert body["is_scanned_source"] == "auto"


# ==========================================
# Mục 5 — cờ "không phải bản scan" phải tắt OCR của lượt parse
# ==========================================


def test_manual_not_a_scan_flag_turns_ocr_off_even_with_the_global_switch_on(
    pipeline_env, monkeypatch
) -> None:
    """Công tắc chung bật ("luôn OCR mọi tệp"), nhưng admin khai tệp này không phải scan.

    Trước khi sửa, pipeline chỉ bao giờ **bật** OCR, không bao giờ tắt, nên lựa chọn của người
    bị bỏ qua và tệp vẫn bị OCR.
    """
    pipeline, factory, seen_ocr = pipeline_env
    monkeypatch.setattr(settings, "docling_ocr_enabled", True)

    stored = pipeline.store_upload(
        "co-chu.pdf",
        _pdf(text=LONG_LINE),
        dataset_id=DATASET_ID,
        title="Admin khai không phải bản scan",
        issued_date=date(2026, 1, 1),
        is_scanned=False,
    )

    pipeline.parse_path(
        settings.documents_path / "datasets" / DATASET_ID / "co-chu.pdf",
        document_id=stored["id"],
    )

    assert seen_ocr == [False]


def test_manual_scan_flag_turns_ocr_on_even_with_the_global_switch_off(
    pipeline_env, monkeypatch
) -> None:
    pipeline, factory, seen_ocr = pipeline_env
    monkeypatch.setattr(settings, "docling_ocr_enabled", False)

    stored = pipeline.store_upload(
        "la-scan.pdf",
        _pdf(text=LONG_LINE),
        dataset_id=DATASET_ID,
        title="Admin khai là bản scan",
        issued_date=date(2026, 1, 1),
        is_scanned=True,
    )

    pipeline.parse_path(
        settings.documents_path / "datasets" / DATASET_ID / "la-scan.pdf",
        document_id=stored["id"],
    )

    assert seen_ocr == [True]


def test_without_a_manual_flag_the_global_switch_still_decides(pipeline_env, monkeypatch) -> None:
    """Không có cờ đặt tay: công tắc chung giữ nguyên nghĩa "luôn OCR mọi tệp"."""
    pipeline, factory, seen_ocr = pipeline_env
    monkeypatch.setattr(settings, "docling_ocr_enabled", True)

    stored = pipeline.store_upload(
        "khong-dat-co.pdf",
        _pdf(text=LONG_LINE),
        dataset_id=DATASET_ID,
        title="Không đặt cờ",
        issued_date=date(2026, 1, 1),
    )

    pipeline.parse_path(
        settings.documents_path / "datasets" / DATASET_ID / "khong-dat-co.pdf",
        document_id=stored["id"],
    )

    assert seen_ocr == [True]
