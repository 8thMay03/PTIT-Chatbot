"""Nhận diện PDF là bản scan bằng cách đọc lớp chữ của tệp (UC07 3a).

Một PDF scan không có lớp chữ (chữ nằm trong ảnh), nên số ký tự trích được mỗi trang rất thấp.
Chỉ cần đọc vài trang đầu là đủ phân biệt; đọc cả tệp thì chậm mà không chính xác hơn.
"""

from __future__ import annotations

import logging
from pathlib import Path

logger = logging.getLogger(__name__)

# Ngưỡng ký tự trung bình mỗi trang. Trang văn bản thật thường 800–2000 ký tự; trang scan chỉ
# có vài ký tự rác của dấu trang hoặc rỗng. 30 đủ thấp để không nhận nhầm PDF có chữ thưa (bảng
# biểu nhiều ô trống), đủ cao để bắt trang scan trắng. Đo trên `data/raw/Sổ tay sinh viên D26.pdf`
# (PDF có lớp chữ, ~1500 ký tự/trang) và các mẫu scan 1 trang trong bộ test.
MIN_TEXT_CHARS_PER_PAGE = 30

# Số trang đầu đem đọc: đủ để nhận ra bản scan mà không phải tách chữ cả quyển.
PROBE_PAGES = 5


def detect_scanned_pdf(path: Path, *, min_chars_per_page: int = MIN_TEXT_CHARS_PER_PAGE) -> bool | None:
    """True nếu PDF gần như không có lớp chữ; None nếu không phải PDF hoặc không đọc được.

    ``None`` khác ``False``: không kết luận được thì để nguyên cờ hiện có của tài liệu thay vì
    ghi đè bằng một phán đoán sai.
    """
    if path.suffix.lower() != ".pdf":
        return None
    try:
        from pypdf import PdfReader
    except ImportError:  # pragma: no cover - phụ thuộc khai báo trong pyproject
        logger.warning("Chưa cài pypdf: bỏ qua nhận diện bản scan cho %s.", path.name)
        return None
    try:
        reader = PdfReader(str(path))
        pages = reader.pages[:PROBE_PAGES]
        if not pages:
            return None
        characters = sum(len((page.extract_text() or "").strip()) for page in pages)
    except Exception as error:  # noqa: BLE001 - PDF hỏng thì để parser báo lỗi, không chặn ở đây
        logger.warning("Không đọc được lớp chữ của %s: %s", path.name, type(error).__name__)
        return None
    return characters / len(pages) < min_chars_per_page
