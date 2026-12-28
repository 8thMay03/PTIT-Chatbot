"""Chuẩn hóa tên học phần, chương trình và thực thể để gộp các cách viết của cùng một tên.

Hai mức khóa:

- :func:`name_key` **giữ dấu**: bỏ khác biệt chắc chắn không đổi nghĩa (hoa/thường, khoảng trắng,
  dấu câu, vị trí dấu thanh "hoạ"/"họa", số La Mã ở cuối). Dùng làm định danh trong đồ thị.
- :func:`folded_key` bỏ dấu, chỉ để nhận tên trong câu gõ không dấu. Không dùng để gộp nút:
  "Kinh tế vi mô" và "Kinh tế vĩ mô" trùng nhau khi bỏ dấu nhưng là hai học phần.
"""

from __future__ import annotations

import re
import unicodedata

from app.guardrails.normalization import strip_accents

_ROMAN = {"i": "1", "ii": "2", "iii": "3", "iv": "4", "v": "5", "vi": "6"}
# Giữ "+" và "#": "Lập trình C", "C++" và "C#" là các học phần khác nhau.
_SEPARATOR_RE = re.compile(r"[^\w+#]+|_+")
# Dấu thanh của hai vần mở "oa/oe/uy": kiểu cũ đặt ở chữ đầu (họa), kiểu mới ở chữ sau (hoạ).
_TONES = "\u0300\u0301\u0303\u0309\u0323"
_TONE_PLACEMENT_RE = re.compile(rf"(o)([{_TONES}])([ae])(?!\w)|(u)([{_TONES}])(y)(?!\w)")


def _normalize_tone_placement(text: str) -> str:
    """Đưa dấu thanh của oa/oe/uy ở cuối âm tiết về chữ sau: "họa" → "hoạ"."""
    decomposed = unicodedata.normalize("NFD", text)

    def move(match: re.Match[str]) -> str:
        first, tone, second = (part for part in match.groups() if part)
        return f"{first}{second}{tone}"

    return unicodedata.normalize("NFC", _TONE_PLACEMENT_RE.sub(move, decomposed))


# Chú thích của bảng chương trình dính vào tên: "(Tổ hợp tự chọn 4)", dấu "*" hoặc "(*)" ở cuối.
_COURSE_NOTE_RE = re.compile(r"\s*(?:\((?:tổ hợp|nhóm)[^()]*tự chọn[^()]*\)|\(\*+\)|\*+)\s*$", re.IGNORECASE)


def clean_course_name(name: str) -> str:
    """Tên học phần để hiển thị, bỏ chú thích không thuộc tên."""
    text = " ".join(unicodedata.normalize("NFC", name).split())
    return _COURSE_NOTE_RE.sub("", text) or text


def name_key(name: str) -> str:
    """Khóa gộp tên, giữ dấu tiếng Việt."""
    text = _normalize_tone_placement(unicodedata.normalize("NFC", str(name or "")).casefold())
    tokens = [token for token in _SEPARATOR_RE.sub(" ", text).split() if token]
    # Chỉ đổi số La Mã đứng cuối tên có từ hai từ trở lên ("Toán rời rạc II").
    if len(tokens) > 1 and tokens[-1] in _ROMAN:
        tokens[-1] = _ROMAN[tokens[-1]]
    return " ".join(tokens)


def folded_key(name: str) -> str:
    """Khóa bỏ dấu, dùng khi câu hỏi gõ không dấu."""
    return strip_accents(name_key(name))
