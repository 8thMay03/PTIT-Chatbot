"""Một bộ model Docling tại một thời điểm (A1 ticket 14, mục 10).

Bản scan bật OCR cho riêng nó còn PDF có lớp chữ thì không, nên cùng tiến trình đổi chế độ OCR
qua lại. Trước đây mỗi chế độ giữ một ``DocumentConverter`` riêng trong một dict không bao giờ
xóa, tức giữ **hai** bộ model (hàng GB cả RAM lẫn VRAM) suốt vòng đời tiến trình — trong khi
``_conversion_lock`` đã bắt mọi lượt chuyển đổi chạy tuần tự nên không cần hai bộ song song.
"""

from __future__ import annotations

import pytest

from app.parsers import docling


@pytest.fixture
def reset_converters(monkeypatch):
    """Trạng thái sạch cho cache converter và một ``DocumentConverter`` giả."""
    created: list[bool] = []

    monkeypatch.setattr(docling, "_converter", None)
    monkeypatch.setattr(docling, "_converter_options", None)
    monkeypatch.setattr(docling, "_converter_lock", __import__("threading").Lock())

    class FakePdfPipelineOptions:
        do_ocr = False
        do_table_structure = False
        accelerator_options = None
        ocr_batch_size = 0
        layout_batch_size = 0
        table_batch_size = 0

    class FakeAcceleratorOptions:
        def __init__(self, device=None) -> None:
            self.device = device

    class FakePdfFormatOption:
        def __init__(self, pipeline_options=None) -> None:
            self.pipeline_options = pipeline_options

    class FakeDocumentConverter:
        def __init__(self, allowed_formats=None, format_options=None) -> None:
            self.pipeline_options = (format_options or {}).get("pdf")
            created.append(bool(getattr(self.pipeline_options, "pipeline_options", None) and
                                self.pipeline_options.pipeline_options.do_ocr))

    import sys
    import types

    modules = {
        "docling": types.ModuleType("docling"),
        "docling.datamodel": types.ModuleType("docling.datamodel"),
        "docling.datamodel.accelerator_options": types.ModuleType("docling.datamodel.accelerator_options"),
        "docling.datamodel.base_models": types.ModuleType("docling.datamodel.base_models"),
        "docling.datamodel.pipeline_options": types.ModuleType("docling.datamodel.pipeline_options"),
        "docling.document_converter": types.ModuleType("docling.document_converter"),
    }
    modules["docling.datamodel.accelerator_options"].AcceleratorOptions = FakeAcceleratorOptions
    modules["docling.datamodel.base_models"].InputFormat = type("InputFormat", (), {"PDF": "pdf", "DOCX": "docx"})
    modules["docling.datamodel.pipeline_options"].PdfPipelineOptions = FakePdfPipelineOptions
    modules["docling.document_converter"].DocumentConverter = FakeDocumentConverter
    modules["docling.document_converter"].PdfFormatOption = FakePdfFormatOption
    for name, module in modules.items():
        monkeypatch.setitem(sys.modules, name, module)

    return created


def test_switching_ocr_mode_reuses_one_converter_slot(reset_converters, monkeypatch) -> None:
    """Đổi chế độ OCR thì bộ cũ bị bỏ, không giữ song song hai bộ model."""
    monkeypatch.setattr(docling.settings, "docling_device", "cpu")

    first = docling._get_converter(True)
    second = docling._get_converter(True)  # cùng chế độ: dùng lại
    assert second is first
    assert reset_converters == [True]

    third = docling._get_converter(False)  # đổi chế độ: dựng bộ mới, bỏ bộ cũ
    assert third is not first
    assert docling._converter is third
    assert reset_converters == [True, False]

    # Quay lại chế độ đầu: dựng lại (không còn bộ cũ trong bộ nhớ để dùng lại).
    fourth = docling._get_converter(True)
    assert fourth is not first
    assert reset_converters == [True, False, True]


def test_only_one_converter_reference_is_kept(reset_converters, monkeypatch) -> None:
    monkeypatch.setattr(docling.settings, "docling_device", "cpu")

    docling._get_converter(True)
    docling._get_converter(False)

    # Không còn thuộc tính cache dạng dict giữ mọi bộ model.
    assert not hasattr(docling, "_converters")
    assert docling._converter is not None
