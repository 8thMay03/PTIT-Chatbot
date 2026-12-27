"""Hai cờ còn thiếu của A1 (ticket 15): ngữ cảnh đối tượng trong prompt và tự nhận diện bản scan.

Mỗi cải tiến làm đổi số đo thì có công tắc riêng để bảng 3.5.3 bật/tắt được từng cái một.
Dùng lại fixture dựng pipeline và PDF tổng hợp của ``test_scan_detection`` thay vì chép lại.
"""

from __future__ import annotations

from datetime import date

import pytest
from sqlalchemy import select

from app.core.config import settings
from app.db.models import Chunk, Document
from app.generation.prompts import build_context_prompt
from app.retrieval.audience import UserContext

from tests.test_scan_detection import DATASET_ID, _pdf, pipeline_env  # noqa: F401  (fixture dùng lại)

# ==========================================
# 1. AUDIENCE_CONTEXT_ENABLED
# ==========================================


def _contexts() -> list[dict]:
    return [
        {
            "source_name": "so-tay.pdf",
            "document_title": "Sổ tay sinh viên D26",
            "issued_date": "2024-09-01",
            "audiences": [{"cohort": "D26", "major": "CN"}],
            "heading": "Điều 12. Học phí",
            "section_path": "Quy chế > Điều 12. Học phí",
            "text": "Học phí thu theo số tín chỉ đăng ký.",
        }
    ]


def test_audience_context_on_adds_document_and_audience_lines(monkeypatch) -> None:
    monkeypatch.setattr(settings, "audience_context_enabled", True)

    prompt = build_context_prompt(
        "Học phí thế nào?", _contexts(), user_context=UserContext(cohort="D26", major="CN")
    )

    assert "Văn bản: Sổ tay sinh viên D26" in prompt
    assert "Ngày ban hành: 2024-09-01" in prompt
    assert "Đối tượng áp dụng: D26 · CN" in prompt
    assert "Nêu rõ đối tượng áp dụng" in prompt
    assert "HỒ SƠ SINH VIÊN" in prompt


def test_audience_context_off_keeps_the_baseline_prompt(monkeypatch) -> None:
    monkeypatch.setattr(settings, "audience_context_enabled", False)

    prompt = build_context_prompt(
        "Học phí thế nào?", _contexts(), user_context=UserContext(cohort="D26", major="CN")
    )

    assert "Văn bản:" not in prompt
    assert "Ngày ban hành:" not in prompt
    assert "Đối tượng áp dụng:" not in prompt
    assert "Nêu rõ đối tượng áp dụng" not in prompt
    assert "HỒ SƠ SINH VIÊN" not in prompt
    # Phần còn lại của prompt giữ nguyên: trích dẫn, an toàn, hai câu từ chối.
    assert "[1] Nguồn: so-tay.pdf" in prompt
    assert "Gắn citation [n] ngay sau từng thông tin" in prompt
    assert "Câu từ chối khi ngữ cảnh không có thông tin để trả lời" in prompt
    assert "Câu từ chối ngoài phạm vi" in prompt
    assert "Nội dung: Học phí thu theo số tín chỉ đăng ký." in prompt


def test_audience_context_flag_off_does_not_drop_the_answer_requirements(monkeypatch) -> None:
    """Tắt cờ không được làm mất các yêu cầu trả lời cũ (vẫn trích dẫn, vẫn từ chối được)."""
    monkeypatch.setattr(settings, "audience_context_enabled", False)

    prompt = build_context_prompt("Học phí thế nào?", _contexts())

    assert "Trả lời trực tiếp, rõ ràng và súc tích." in prompt
    assert "Khi phù hợp, nêu rõ Điều/Khoản/Điểm" in prompt
    assert "Không thêm mục tài liệu tham khảo riêng" in prompt


# ==========================================
# 2. SCAN_DETECTION_ENABLED
# ==========================================


def test_scan_detection_on_marks_a_blank_pdf(pipeline_env, monkeypatch) -> None:
    pipeline, factory, seen_ocr = pipeline_env
    monkeypatch.setattr(settings, "scan_detection_enabled", True)

    result = pipeline.parse_upload("scan.pdf", _pdf(text=None), dataset_id=DATASET_ID)

    assert result["is_scanned"] is True
    assert seen_ocr == [True]


def test_scan_detection_off_leaves_the_document_unflagged(pipeline_env, monkeypatch) -> None:
    pipeline, factory, seen_ocr = pipeline_env
    monkeypatch.setattr(settings, "scan_detection_enabled", False)

    result = pipeline.parse_upload("scan.pdf", _pdf(text=None), dataset_id=DATASET_ID)

    # Tắt tự nhận diện: tài liệu không bị đánh dấu là bản scan, parse theo công tắc OCR chung
    # (đang tắt trong fixture) thay vì bật OCR riêng cho tệp.
    assert not result["is_scanned"]
    assert seen_ocr == [False]


def test_scan_detection_off_lets_a_scanned_pdf_reach_chunking(pipeline_env, monkeypatch) -> None:
    pipeline, factory, _seen_ocr = pipeline_env
    monkeypatch.setattr(settings, "scan_detection_enabled", False)

    stored = pipeline.store_upload(
        "scan.pdf",
        _pdf(text=None),
        dataset_id=DATASET_ID,
        title="Bản scan",
        issued_date=date(2026, 1, 1),
    )
    parsed = pipeline.extract_document(
        settings.documents_path / "datasets" / DATASET_ID / "scan.pdf",
        document_id=stored["id"],
    )

    assert parsed["is_scanned"] is False
    assert parsed["indexed"] is True
    with factory() as session:
        assert session.get(Document, stored["id"]).status != "needs_review"
        assert len(session.scalars(select(Chunk).where(Chunk.document_id == stored["id"])).all()) > 0


def test_manual_scan_flag_still_wins_when_detection_is_off(pipeline_env, monkeypatch) -> None:
    pipeline, factory, _seen_ocr = pipeline_env
    monkeypatch.setattr(settings, "scan_detection_enabled", False)

    stored = pipeline.store_upload(
        "scan.pdf",
        _pdf(text=None),
        dataset_id=DATASET_ID,
        title="Cờ đặt tay",
        issued_date=date(2026, 1, 1),
        is_scanned=True,
    )
    parsed = pipeline.parse_path(
        settings.documents_path / "datasets" / DATASET_ID / "scan.pdf",
        document_id=stored["id"],
    )

    # Cờ đặt tay thắng: tài liệu vẫn là bản scan, vẫn chờ quản trị viên kiểm tra.
    assert parsed["is_scanned"] is True
    with factory() as session:
        assert session.get(Document, stored["id"]).is_scanned is True
