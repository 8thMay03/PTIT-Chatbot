"""Bảng chương trình đào tạo, bảng tên gọi khác và quy tắc gộp tên (đồ thị tri thức)."""

from collections import Counter
from itertools import combinations

import pytest

from app.core.config import PROJECT_ROOT
from app.graph import catalog
from app.graph.curriculum import SLOT, parse_curriculum
from app.graph.names import clean_course_name, folded_key, name_key

SOURCE_DIR = PROJECT_ROOT / "data" / "crawled" / "chuong-trinh-dao-tao"
SOURCES = sorted(SOURCE_DIR.glob("*.md")) if SOURCE_DIR.is_dir() else []
needs_sources = pytest.mark.skipif(not SOURCES, reason="Không có tài liệu nguồn chương trình đào tạo.")


@pytest.mark.parametrize(
    ("left", "right"),
    [
        ("Toán rời rạc II", "Toán rời rạc 2"),
        ("Lập trình  web", "Lập trình Web"),
        ("Thiết kế đồ hoạ", "Thiết kế đồ họa"),
        ("Triết học Mác - Lênin", "Triết học Mác-Lênin"),
        ("Tiếng Anh (Course 1_CLC)", "Tiếng Anh ( Course 1 CLC)"),
    ],
)
def test_same_name_written_differently_has_one_key(left: str, right: str) -> None:
    assert name_key(left) == name_key(right)


@pytest.mark.parametrize(
    ("left", "right"),
    [
        ("Giải tích 1", "Giải tích 2"),
        ("Kinh tế vi mô", "Kinh tế vĩ mô"),
        ("Quản lý dự án truyền thông", "Quản lý dự án truyền thống"),
        ("Lập trình C", "Lập trình C++"),
        ("Kế toán quản trị 1", "Kế toán Quản trị 1 - ACCA"),
    ],
)
def test_different_courses_never_share_a_key(left: str, right: str) -> None:
    assert catalog.course_key(left) != catalog.course_key(right)


def test_folded_key_only_removes_accents() -> None:
    assert folded_key("Toán rời rạc II") == "toan roi rac 2"


@pytest.mark.parametrize("name", ["Hình họa (Tổ hợp tự chọn 3)", "Hình họa (*)", "Hình họa*", "Hình họa"])
def test_course_notes_are_not_part_of_the_name(name: str) -> None:
    assert clean_course_name(name) == "Hình họa"


def test_programme_table_has_37_unique_rows() -> None:
    programmes = catalog.load_programmes()

    assert len(programmes) == 37
    assert max(Counter(p.file_name for p in programmes).values()) == 1
    assert max(Counter(name_key(p.name) for p in programmes).values()) == 1
    assert all(p.major and p.system for p in programmes)
    assert {p.major for p in programmes} == set(catalog.load_major_aliases())


def test_blank_cells_are_flagged_for_the_user() -> None:
    for programme in catalog.load_programmes():
        # Khóa kết thúc trống nghĩa là còn áp dụng; chỉ mã ngành và khóa bắt đầu cần người điền.
        blanks = {
            name
            for name, value in (("ma_nganh", programme.major_code), ("khoa_tu", programme.cohort_from))
            if value is None
        }
        assert blanks == set(programme.needs_input), programme.name


def test_at_most_one_regular_programme_per_major_and_cohort() -> None:
    def span(programme: catalog.Programme) -> set[int]:
        first = catalog.cohort_year(programme.cohort_from) or 0
        last = catalog.cohort_year(programme.cohort_to) or 99
        return set(range(first, last + 1))

    regular = [p for p in catalog.load_programmes() if p.is_regular]
    for left, right in combinations(regular, 2):
        if left.major_key == right.major_key:
            assert not span(left) & span(right), (left.name, right.name)


def test_programme_and_major_names_are_not_ambiguous() -> None:
    owners: dict[str, set[str]] = {}
    for major, aliases in catalog.load_major_aliases().items():
        for name in (major, *aliases):
            owners.setdefault(folded_key(name), set()).add(f"ngành {major}")
    for programme in catalog.load_programmes():
        if not programme.is_regular:
            for name in catalog.programme_names(programme):
                owners.setdefault(folded_key(name), set()).add(programme.name)
    assert {key: names for key, names in owners.items() if len(names) > 1} == {}


def test_review_pairs_are_not_merged_until_approved() -> None:
    for row in catalog.load_review_pairs():
        if row["cung_hoc_phan"].lower() != "x":
            assert catalog.course_key(row["ten_1"]) != catalog.course_key(row["ten_2"]), row


@needs_sources
def test_table_covers_every_source_document() -> None:
    assert {path.name for path in SOURCES} == {p.file_name for p in catalog.load_programmes()}


@needs_sources
def test_every_alias_points_to_a_real_course() -> None:
    names = {
        name_key(clean_course_name(line.name))
        for path in SOURCES
        for line in parse_curriculum(path.read_text(encoding="utf-8")).courses
        if line.kind != SLOT
    }
    targets = {name_key(name) for _, name in catalog.load_course_aliases()}
    targets |= {name_key(row[column]) for row in catalog.load_review_pairs() for column in ("ten_1", "ten_2")}
    assert not targets - names
