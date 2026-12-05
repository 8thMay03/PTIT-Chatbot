"""Hiệu lực của tài liệu khi truy xuất (QT3): bỏ bản đã bị thay hoặc đã quá hạn."""

from __future__ import annotations

from datetime import date

from app.core.vn_time import VN_TZ, today_vn

__all__ = ("INACTIVE_DOCUMENT_STATUSES", "VN_TZ", "is_document_valid", "today_vn")

# Tài liệu ở các trạng thái này không còn được trích dẫn (mục 2.6, documents.status).
# Xóa tài liệu là xóa hẳn khỏi kho nên chỉ còn bản bị thay thế.
INACTIVE_DOCUMENT_STATUSES = ("superseded",)


def is_document_valid(status: str | None, expiry_date: date | None, today: date | None = None) -> bool:
    if status in INACTIVE_DOCUMENT_STATUSES:
        return False
    return expiry_date is None or expiry_date >= (today or today_vn())
