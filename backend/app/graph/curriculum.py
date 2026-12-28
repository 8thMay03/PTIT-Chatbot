"""Trích cấu trúc chương trình đào tạo từ Markdown đã lưu, bằng luật, không gọi LLM.

Tài liệu nguồn có một dạng cố định::

    ## Cấu trúc chương trình
    ### <chuyên ngành, hoặc tên chương trình khi chỉ có một khối>
    #### Học kỳ 2
    - Toán rời rạc 2 (3 tín chỉ)                 → học phần bắt buộc
    - Học phần tự chọn 1 (3 tín chỉ)             → ô tự chọn: số tín chỉ phải chọn
    - **Các học phần tự chọn:**
      - Lập trình Web (3 tín chỉ)                → học phần để chọn, không cộng tín chỉ

Dòng giống một học phần mà không đọc được thì vào ``unparsed`` để lệnh dựng báo ra.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

REQUIRED = "bat_buoc"
ELECTIVE = "tu_chon"
SLOT = "o_tu_chon"

_SECTION_RE = re.compile(r"^##\s+(.+?)\s*$")
_BLOCK_RE = re.compile(r"^###\s+(.+?)\s*$")
_SEMESTER_RE = re.compile(r"^####\s+Học kỳ\s+(\d+)\s*$", re.IGNORECASE)
_ITEM_RE = re.compile(r"^(?P<indent>\s*)-\s+(?P<body>.+?)\s*$")
_CREDITS_RE = re.compile(r"^(?P<name>.+?)\s*\((?P<credits>\d+(?:[.,]\d+)?)\s*tín chỉ\)$", re.IGNORECASE)
# Ô chờ chọn ở cấp ngoài: "Học phần tự chọn 1", "2 học phần tự chọn", "Tổ hợp môn tự chọn KHMT",
# "Lựa chọn kỹ năng mềm 1", "Toán rời rạc tự chọn".
_SLOT_RE = re.compile(r"\b(?:tự|lựa)\s+chọn\b", re.IGNORECASE)
_SPECIALISATION_PREFIX_RE = re.compile(r"^(?:chuyên ngành\s*:?\s*)+", re.IGNORECASE)


@dataclass(frozen=True)
class CourseLine:
    """Một dòng học phần, với vị trí ``[start, end)`` trong Markdown để tìm đoạn gốc."""

    order: int
    specialisation: str | None
    semester: int
    name: str
    credits: float
    kind: str
    start: int
    end: int


@dataclass(frozen=True)
class CurriculumParse:
    courses: list[CourseLine] = field(default_factory=list)
    specialisations: list[str] = field(default_factory=list)
    # (số dòng tính từ 1, nội dung) của dòng trông như học phần nhưng không trích được.
    unparsed: list[tuple[int, str]] = field(default_factory=list)


def clean_specialisation(heading: str) -> str:
    return " ".join(_SPECIALISATION_PREFIX_RE.sub("", heading.strip()).split())


def parse_curriculum(text: str) -> CurriculumParse:
    blocks: list[str] = []
    rows: list[tuple[str, CourseLine]] = []
    unparsed: list[tuple[int, str]] = []
    in_structure = False
    block = ""
    semester: int | None = None
    offset = 0
    for number, raw in enumerate(text.splitlines(keepends=True), start=1):
        start, line = offset, raw.rstrip("\r\n")
        offset += len(raw)
        if match := _SECTION_RE.match(line):
            in_structure = "cấu trúc chương trình" in match.group(1).casefold()
            block, semester = "", None
            continue
        if not in_structure:
            continue
        if match := _BLOCK_RE.match(line):
            block, semester = clean_specialisation(match.group(1)), None
            if block not in blocks:
                blocks.append(block)
            continue
        if match := _SEMESTER_RE.match(line):
            semester = int(match.group(1))
            continue
        item = _ITEM_RE.match(line)
        if item is None or item["body"].startswith("**"):
            continue
        credits = _CREDITS_RE.match(item["body"])
        if credits is None or semester is None:
            unparsed.append((number, line.strip()))
            continue
        name = " ".join(credits["name"].split())
        if item["indent"]:
            kind = ELECTIVE
        else:
            kind = SLOT if _SLOT_RE.search(name) else REQUIRED
        rows.append(
            (
                block,
                CourseLine(
                    order=len(rows),
                    specialisation=block,
                    semester=semester,
                    name=name,
                    credits=float(credits["credits"].replace(",", ".")),
                    kind=kind,
                    start=start + len(item["indent"]),
                    end=start + len(line),
                ),
            )
        )
    # Một khối duy nhất là cả chương trình ("Bắt buộc chung", tên chương trình): không có chuyên ngành.
    single = len(blocks) <= 1
    courses = [
        CourseLine(**{**line.__dict__, "specialisation": None}) if single else line for _, line in rows
    ]
    return CurriculumParse(courses=courses, specialisations=[] if single else blocks, unparsed=unparsed)


def count_course_lines(text: str) -> int:
    """Đếm độc lập số dòng học phần (không dùng bộ trích) để đối chiếu với số quan hệ đã ghi."""
    _, _, structure = text.partition("## Cấu trúc chương trình")
    structure = re.split(r"^## ", structure, maxsplit=1, flags=re.MULTILINE)[0]
    return len(re.findall(r"^\s*-\s.*tín chỉ\s*\)?\s*$", structure, flags=re.MULTILINE))
