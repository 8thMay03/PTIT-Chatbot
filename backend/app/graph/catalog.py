"""Bảng chương trình đào tạo và bảng tên gọi khác, do người duy trì trong ``app/graph/data``.

- ``chuong_trinh.csv``: mỗi tài liệu chương trình đào tạo một dòng. Cột ``can_dien`` liệt kê ô mà
  tài liệu nguồn không cho biết và người dùng cần điền; mã không đoán hộ.
- ``ten_nganh.csv``, ``ten_hoc_phan.csv``: tên gọi khác chắc chắn trỏ về cùng một ngành/học phần.
- ``hoc_phan_can_duyet.csv``: cặp tên chỉ gần giống, chờ người dùng quyết định (cột
  ``cung_hoc_phan`` ghi ``x`` thì mới được gộp).
"""

from __future__ import annotations

import csv
from collections.abc import Iterable
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from app.graph.names import clean_course_name, name_key

DATA_DIR = Path(__file__).parent / "data"
REGULAR_SYSTEM = "thường"
HIGH_QUALITY_SYSTEM = "chất lượng cao"
_HIGH_QUALITY_SUFFIXES = ("clc", "hệ clc", "chất lượng cao", "hệ chất lượng cao")


def split_aliases(value: str | None) -> tuple[str, ...]:
    return tuple(item.strip() for item in (value or "").split(";") if item.strip())


def cohort_year(cohort: str | None) -> int | None:
    """``D25`` → 25; giá trị khác dạng ``D{yy}`` → None."""
    text = (cohort or "").strip().upper()
    return int(text[1:]) if len(text) == 3 and text[0] == "D" and text[1:].isdigit() else None


@dataclass(frozen=True)
class Programme:
    file_name: str
    name: str
    major: str
    major_code: str | None
    system: str
    cohort_from: str | None
    cohort_to: str | None
    aliases: tuple[str, ...]
    needs_input: tuple[str, ...]
    note: str

    @property
    def is_regular(self) -> bool:
        return self.system == REGULAR_SYSTEM

    @property
    def major_key(self) -> str:
        return name_key(self.major)


def _rows(name: str) -> list[dict[str, str]]:
    with (DATA_DIR / name).open(encoding="utf-8", newline="") as handle:
        return [{key: (value or "").strip() for key, value in row.items()} for row in csv.DictReader(handle)]


@lru_cache(maxsize=1)
def load_programmes() -> tuple[Programme, ...]:
    return tuple(
        Programme(
            file_name=row["tai_lieu"],
            name=row["ten_chuong_trinh"],
            major=row["nganh"],
            major_code=row["ma_nganh"] or None,
            system=row["he"],
            cohort_from=row["khoa_tu"] or None,
            cohort_to=row["khoa_den"] or None,
            aliases=split_aliases(row["ten_goi_khac"]),
            needs_input=split_aliases(row["can_dien"]),
            note=row["ghi_chu"],
        )
        for row in _rows("chuong_trinh.csv")
    )


@lru_cache(maxsize=1)
def load_major_aliases() -> dict[str, tuple[str, ...]]:
    """Tên ngành → các tên gọi khác."""
    return {row["nganh"]: split_aliases(row["ten_goi_khac"]) for row in _rows("ten_nganh.csv")}


@lru_cache(maxsize=1)
def load_course_aliases() -> tuple[tuple[str, str], ...]:
    """(tên khác, tên học phần chuẩn), gồm cả cặp gần giống người dùng đã duyệt là một."""
    pairs = [(row["ten_khac"], row["ten_hoc_phan"]) for row in _rows("ten_hoc_phan.csv")]
    pairs += [(row["ten_2"], row["ten_1"]) for row in load_review_pairs() if row["cung_hoc_phan"].lower() == "x"]
    return tuple(pairs)


@lru_cache(maxsize=1)
def load_review_pairs() -> tuple[dict[str, str], ...]:
    return tuple(_rows("hoc_phan_can_duyet.csv"))


@lru_cache(maxsize=1)
def _course_alias_keys() -> dict[str, str]:
    return {name_key(alias): name_key(name) for alias, name in load_course_aliases()}


def course_key(name: str) -> str:
    """Định danh học phần trong đồ thị: khóa tên sau khi quy về tên chuẩn."""
    key = name_key(clean_course_name(name))
    aliases = _course_alias_keys()
    seen = {key}
    # Cặp duyệt thêm có thể nối chuỗi (A → B → C); dừng khi gặp vòng.
    while key in aliases and aliases[key] not in seen:
        key = aliases[key]
        seen.add(key)
    return key


def programme_names(programme: Programme) -> tuple[str, ...]:
    """Mọi tên người dùng có thể gọi **riêng** chương trình này (không gồm tên ngành trần)."""
    names = [programme.name, *programme.aliases]
    if programme.system == HIGH_QUALITY_SYSTEM:
        majors = [programme.major, *load_major_aliases().get(programme.major, ())]
        names += [f"{major} {suffix}" for major in majors for suffix in _HIGH_QUALITY_SUFFIXES]
    return tuple(dict.fromkeys(names))


def regular_programmes(major: str, programmes: Iterable[Programme] | None = None) -> list[Programme]:
    key = name_key(major)
    return [p for p in (programmes or load_programmes()) if p.is_regular and p.major_key == key]
