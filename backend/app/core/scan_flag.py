"""Nguồn của cờ bản scan: người đặt tay hay bộ dò tự nhận diện (UC07 3a, A1 ticket 12).

Cờ đặt tay thắng bộ dò ở lần parse sau, nên phải biết cờ hiện tại do ai đặt. Trạng thái đó nằm
trong ``documents.document_metadata`` dưới khóa ``is_scanned_source``:

- ``"manual"``: quản trị viên đã đặt cờ; lần parse sau dùng đúng lựa chọn đó cho cả cờ tài liệu
  lẫn chế độ OCR, không dò lại.
- không có khóa: để bộ dò tự nhận diện.

Ba chỗ đọc/ghi cùng một khóa (form tải lên, API sửa thông tin, repository lưu kết quả parse), nên
định nghĩa khóa và hai phép đọc/ghi ở đây để chúng không lệch nhau.
"""

from __future__ import annotations

# Khóa trong ``documents.document_metadata``.
MANUAL_SCAN_KEY = "is_scanned_source"
MANUAL = "manual"
AUTO = "auto"


def is_manual(document_metadata: dict | None) -> bool:
    """Cờ bản scan của tài liệu có phải do người đặt tay không."""
    return (document_metadata or {}).get(MANUAL_SCAN_KEY) == MANUAL


def with_source(document_metadata: dict | None, *, manual: bool) -> dict:
    """Bản metadata mới, đặt/gỡ cờ đặt tay mà không làm mất các khóa khác."""
    metadata = dict(document_metadata or {})
    if manual:
        metadata[MANUAL_SCAN_KEY] = MANUAL
    else:
        metadata.pop(MANUAL_SCAN_KEY, None)
    return metadata
