"""Tên học phần, ngành, chương trình đang có trong đồ thị, và cách nhận chúng trong câu hỏi."""

from __future__ import annotations

import re
import threading
import time
from collections import defaultdict
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

from app.graph.catalog import (
    REGULAR_SYSTEM,
    cohort_year,
    course_key,
    load_course_aliases,
    load_major_aliases,
    load_programmes,
    programme_names,
)
from app.graph.names import folded_key, name_key
from app.guardrails.normalization import strip_accents
from app.retrieval.audience import query_cohorts

NAMES_TTL_SECONDS = 60.0

PROGRAMMES_QUERY = """
MATCH (n:Nganh)-[:CO_CHUONG_TRINH]->(c:ChuongTrinh)
OPTIONAL MATCH (c)-[:CO_CHUYEN_NGANH]->(s:ChuyenNganh)
WITH n, c, s ORDER BY s.thu_tu
RETURN c.id AS id, c.ten AS ten, c.he AS he, c.khoa_tu AS khoa_tu, c.khoa_den AS khoa_den,
       n.ten AS nganh, collect(s.ten) AS chuyen_nganh
ORDER BY id
"""
COURSES_QUERY = "MATCH (h:HocPhan) RETURN h.khoa AS khoa, h.ten AS ten"

# Viết tắt trong tên học phần, mở ra khi tra tên người dùng gõ đầy đủ (và ngược lại).
_ABBREVIATIONS = {
    "nckh": "nghiên cứu khoa học",
    "vn": "việt nam",
    "attt": "an toàn thông tin",
    "cntt": "công nghệ thông tin",
    "tmđt": "thương mại điện tử",
    "csdl": "cơ sở dữ liệu",
    "đpt": "đa phương tiện",
    "httt": "hệ thống thông tin",
    "ttnt": "trí tuệ nhân tạo",
}
_TOKEN_RE = re.compile(r"[\w+#]+")
_ROMAN = {"I": "1", "II": "2", "III": "3", "IV": "4", "V": "5"}
# Tên gọi tắt trùng một từ thường khi bỏ dấu ("AI"/"ai", "IT"/"ít") chỉ nhận khi viết hoa hoặc
# đứng ngay sau từ chỉ ngành, chương trình.
_SHORT_ALIAS_LENGTH = 3
_SCOPE_WORDS = {"nganh", "trinh", "khoa", "mon", "phan"}
# Phần thừa quanh tên chương trình do người dùng hoặc LLM ghi kèm.
_PROGRAMME_PREFIX_RE = re.compile(
    r"^(?:(?:chương trình đào tạo|chương trình|chuyên ngành|ngành|ctđt|ctdt)\s+)+", re.IGNORECASE
)
_TIME_TAIL_RE = re.compile(
    r"[\s,]+(?:(?:học\s+)?k[ỳìi]\s*\d+|học kỳ\s*\d+|năm\s+(?:thứ\s+)?(?:nhất|hai|ba|tư|cuối|\d))\s*$", re.IGNORECASE
)
# "Kế toán hệ thường", "CNTT đại trà": vẫn là chương trình hệ thường của ngành.
_REGULAR_TAIL_RE = re.compile(r"\s*\(?(?:hệ\s+)?(?:thường|đại trà|chính quy|chuẩn)\)?\s*$", re.IGNORECASE)
_COHORT_TAIL_RE = re.compile(
    r"[\s,(–-]*(?:(?:của|cho|áp dụng (?:từ|cho))\s+)?(?:sinh viên\s+)?(?:kh(?:óa|oá|oa)\s+)?(?:[dk]\s?)?(?:20)?(?P<year>1[5-9]|2\d|3[0-5])\)?\s*$",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class ProgrammeNode:
    id: str
    name: str
    major: str
    system: str
    cohort_from: str | None
    cohort_to: str | None
    specialisations: tuple[str, ...] = ()

    @property
    def is_regular(self) -> bool:
        return self.system == REGULAR_SYSTEM

    def cohort_text(self) -> str | None:
        if self.cohort_from and self.cohort_to:
            return f"áp dụng cho khóa {self.cohort_from}–{self.cohort_to}"
        if self.cohort_from:
            return f"áp dụng từ khóa {self.cohort_from}"
        if self.cohort_to:
            return f"áp dụng đến khóa {self.cohort_to}"
        return None


@dataclass(frozen=True)
class ProgrammeChoice:
    """Chương trình được chọn cho một tên trong câu hỏi, và các ghi chú phải nói với sinh viên."""

    programme: ProgrammeNode
    notes: tuple[str, ...] = ()


@dataclass
class GraphNames:
    programmes: dict[str, ProgrammeNode]
    courses: dict[str, str]
    _course_index: dict[str, set[str]] = field(default_factory=lambda: defaultdict(set))
    _course_folded: dict[str, set[str]] = field(default_factory=lambda: defaultdict(set))
    _programme_index: dict[str, set[str]] = field(default_factory=lambda: defaultdict(set))
    _major_index: dict[str, set[str]] = field(default_factory=lambda: defaultdict(set))
    _short: set[str] = field(default_factory=set)
    _max_tokens: int = 1

    def __post_init__(self) -> None:
        for key, name in self.courses.items():
            self._add_course(name, key)
            self._add_course(_expand_abbreviations(name), key, only_if_new=True)
        for alias, name in load_course_aliases():
            key = course_key(name)
            if key in self.courses:
                self._add_course(alias, key)
        listed = {programme.file_name: programme for programme in load_programmes()}
        majors = {programme.major for programme in self.programmes.values()}
        for major in majors:
            for name in (major, *load_major_aliases().get(major, ())):
                self._major_index[self._indexed(name)].add(major)
        for node in self.programmes.values():
            names = programme_names(listed[node.id]) if node.id in listed else (node.name,)
            for name in names:
                key = self._indexed(name)
                # Tên chương trình hệ thường trùng tên ngành: để bước chọn theo khóa quyết định.
                if key not in self._major_index:
                    self._programme_index[key].add(node.id)

    def _indexed(self, name: str) -> str:
        key = folded_key(name)
        self._max_tokens = max(self._max_tokens, len(key.split()))
        if len(key) <= _SHORT_ALIAS_LENGTH:
            self._short.add(key)
        return key

    def _add_course(self, name: str, key: str, *, only_if_new: bool = False) -> None:
        exact = name_key(name)
        if only_if_new and exact in self.courses:
            return
        self._course_index[exact].add(key)
        self._course_folded[self._indexed(name)].add(key)

    # ---- Nhận tên trong câu hỏi (luật lọc trước) ----
    def mentions(self, question: str) -> tuple[list[str], list[str]]:
        """(tên học phần, tên ngành/chương trình) nhận ra trong câu, ưu tiên cụm dài nhất."""
        tokens = [match.group(0) for match in _TOKEN_RE.finditer(question)]
        folded = [strip_accents(name_key(token)) for token in tokens]
        courses: list[str] = []
        programmes: list[str] = []
        index = 0
        while index < len(tokens):
            for size in range(min(self._max_tokens, len(tokens) - index), 0, -1):
                words = folded[index : index + size]
                last = tokens[index + size - 1]
                key = " ".join([*words[:-1], _ROMAN[last]] if size > 1 and last in _ROMAN else words)
                if key in self._short and not self._short_alias_ok(tokens, folded, index, size):
                    continue
                phrase = " ".join(tokens[index : index + size])
                if key in self._programme_index or key in self._major_index:
                    # "Trí tuệ nhân tạo" vừa là ngành vừa là học phần: ghi cả hai, LLM chọn theo câu.
                    programmes.append(phrase)
                    if key in self._course_folded:
                        courses.append(phrase)
                elif key in self._course_folded:
                    courses.append(phrase)
                else:
                    continue
                index += size
                break
            else:
                index += 1
        return list(dict.fromkeys(courses)), list(dict.fromkeys(programmes))

    @staticmethod
    def _short_alias_ok(tokens: list[str], folded: list[str], index: int, size: int) -> bool:
        if all(token.isupper() or token.isdigit() for token in tokens[index : index + size]):
            return True
        return index > 0 and folded[index - 1] in _SCOPE_WORDS

    # ---- Đối chiếu tham số ----
    def resolve_courses(self, name: str) -> list[str]:
        """Khóa học phần của một tên; nhiều khóa khi tên là phần chung của "X 1", "X 2".

        Rỗng khi không nhận ra hoặc tên bỏ dấu khớp nhiều học phần khác nhau (vi mô/vĩ mô).
        """
        cleaned = re.sub(r"^(?:học phần|môn học|môn)\s+", "", " ".join(name.split()), flags=re.IGNORECASE)
        exact = self._course_index.get(name_key(cleaned)) or self._course_index.get(course_key(cleaned))
        if exact:
            return sorted(exact)
        folded = folded_key(cleaned)
        matched = self._course_folded.get(folded, set())
        if matched:
            return sorted(matched) if len(matched) == 1 else []
        base = name_key(cleaned)
        if not base:
            return []
        numbered = [key for key in self.courses if re.fullmatch(rf"{re.escape(base)} \d", key)]
        if not numbered:
            numbered = [
                key for key in self.courses if re.fullmatch(rf"{re.escape(folded)} \d", strip_accents(key))
            ]
            # Bỏ dấu mà ra hai họ tên khác nhau thì không đoán.
            if len({key.rsplit(" ", 1)[0] for key in numbered}) > 1:
                return []
        return sorted(numbered)

    def numbered_siblings(self, key: str) -> list[str]:
        """"Kinh tế vi mô" → "Kinh tế vi mô 1": cùng họ tên nhưng tài liệu có chương trình ghi thêm số."""
        return sorted(other for other in self.courses if re.fullmatch(rf"{re.escape(key)} \d", other))

    def is_guessed(self, name: str, question: str) -> bool:
        """LLM tự thêm dấu cho tên gõ không dấu mà bản không dấu khớp nhiều học phần khác nhau."""
        cleaned = re.sub(r"^(?:học phần|môn học|môn)\s+", "", name.strip(), flags=re.IGNORECASE)
        if len(self._course_folded.get(folded_key(cleaned), set())) < 2:
            return False
        return f" {name_key(cleaned)} " not in f" {name_key(question)} "

    def resolve_programme(self, name: str, question: str, profile_cohort: str | None) -> ProgrammeChoice | None:
        cleaned = _TIME_TAIL_RE.sub("", " ".join(name.split()))
        tail = _COHORT_TAIL_RE.search(cleaned)
        # "CNTT 2024": năm trần sau tên chương trình là khóa tuyển sinh.
        cohorts = query_cohorts(name) or (frozenset({f"D{tail['year']}"}) if tail else query_cohorts(question))
        for candidate in (cleaned, _PROGRAMME_PREFIX_RE.sub("", cleaned)):
            found = self._lookup_programme(candidate)
            if found is not None:
                return ProgrammeChoice(found)
        stripped = _COHORT_TAIL_RE.sub("", _PROGRAMME_PREFIX_RE.sub("", cleaned)) or cleaned
        stripped = _REGULAR_TAIL_RE.sub("", stripped) or stripped
        found = self._lookup_programme(stripped)
        if found is not None:
            return ProgrammeChoice(found)
        majors = self._major_index.get(folded_key(stripped), set()) | self._major_index.get(folded_key(cleaned), set())
        if len(majors) != 1:
            return None
        return self._choose_for_major(next(iter(majors)), cohorts, profile_cohort)

    def _lookup_programme(self, name: str) -> ProgrammeNode | None:
        ids = self._programme_index.get(folded_key(name), set())
        return self.programmes[next(iter(ids))] if len(ids) == 1 else None

    def _choose_for_major(
        self, major: str, cohorts: frozenset[str], profile_cohort: str | None
    ) -> ProgrammeChoice | None:
        """Câu chỉ nêu ngành: chương trình hệ thường đúng khóa, nói rõ đang dùng chương trình nào."""
        in_major = [p for p in self.programmes.values() if p.major == major]
        regular = [p for p in in_major if p.is_regular]
        notes: list[str] = []
        if regular:
            regular.sort(key=lambda p: cohort_year(p.cohort_from) or 0)
        elif len(in_major) == 1:
            regular = in_major
            notes.append(f"Tài liệu hiện có chỉ có một chương trình thuộc ngành {major}.")
        else:
            return None
        cohort, origin = None, ""
        if len(cohorts) == 1:
            cohort, origin = next(iter(cohorts)), "bạn hỏi"
        elif not cohorts and profile_cohort:
            cohort, origin = profile_cohort, "trong hồ sơ của bạn"
        year = cohort_year(cohort)
        if year is None:
            chosen = regular[-1]
            if len(regular) > 1:
                notes.append(
                    f"Câu hỏi chưa nêu khóa nên câu trả lời dùng chương trình mới nhất: {_label(chosen)}. "
                    "Bạn có thể hỏi lại kèm khóa, ví dụ “khóa D24”."
                )
            else:
                notes.append(f"Câu trả lời dùng {_label(chosen)}.")
        else:
            covering = [p for p in regular if _covers(p, year)]
            chosen = covering[-1] if covering else min(regular, key=lambda p: _distance(p, year))
            if not covering:
                notes.append(
                    f"Tài liệu hiện có không có chương trình ngành {major} cho khóa {cohort} ({origin}); "
                    f"câu trả lời dùng {_label(chosen)}, có thể không đúng với khóa này."
                )
            elif chosen.cohort_text() is None:
                notes.append(
                    f"Câu trả lời dùng {_label(chosen)}; tài liệu không ghi chương trình này áp dụng cho khóa nào "
                    f"nên bạn cần đối chiếu cho khóa {cohort}."
                )
            else:
                notes.append(f"Câu trả lời dùng {_label(chosen)}, theo khóa {cohort} ({origin}).")
        others = [p.name for p in in_major if p.id != chosen.id]
        if others:
            notes.append(f"Ngành {major} còn có: {'; '.join(others)}.")
        return ProgrammeChoice(chosen, tuple(notes))

    def resolve_specialisation(self, programme: ProgrammeNode, name: str) -> str | None:
        wanted = folded_key(re.sub(r"^chuyên ngành\s*:?\s*", "", name.strip(), flags=re.IGNORECASE))
        wanted_full = folded_key(_expand_abbreviations(name))
        for specialisation in programme.specialisations:
            # "Công nghệ phần mềm – SOFTWARE ENGINEERING": người dùng chỉ gọi phần tiếng Việt.
            local = specialisation.split(" – ")[0]
            keys = {folded_key(specialisation), folded_key(local), "".join(w[0] for w in folded_key(local).split())}
            if wanted in keys or wanted_full in keys:
                return specialisation
        return None


def _label(programme: ProgrammeNode) -> str:
    cohort = programme.cohort_text()
    if cohort is None or "áp dụng" in programme.name.casefold():
        return f"chương trình {programme.name}"
    return f"chương trình {programme.name} ({cohort})"


def _covers(programme: ProgrammeNode, year: int) -> bool:
    first, last = cohort_year(programme.cohort_from), cohort_year(programme.cohort_to)
    return (first is None or first <= year) and (last is None or year <= last)


def _distance(programme: ProgrammeNode, year: int) -> int:
    bounds = [b for b in (cohort_year(programme.cohort_from), cohort_year(programme.cohort_to)) if b is not None]
    return min((abs(bound - year) for bound in bounds), default=99)


def _expand_abbreviations(name: str) -> str:
    return " ".join(_ABBREVIATIONS.get(token, token) for token in name_key(name).split())


def build_names(programme_rows: list[dict[str, Any]], course_rows: list[dict[str, Any]]) -> GraphNames:
    return GraphNames(
        programmes={
            row["id"]: ProgrammeNode(
                id=row["id"],
                name=row["ten"],
                major=row["nganh"],
                system=row["he"],
                cohort_from=row["khoa_tu"],
                cohort_to=row["khoa_den"],
                specialisations=tuple(row["chuyen_nganh"]),
            )
            for row in programme_rows
        },
        courses={row["khoa"]: row["ten"] for row in course_rows},
    )


class NamesCache:
    """Giữ danh sách tên trong ``NAMES_TTL_SECONDS`` để mỗi lượt không phải đọc lại cả đồ thị."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._names: GraphNames | None = None
        self._expires = 0.0

    def get(self, read: Callable[..., list[dict]]) -> GraphNames:
        with self._lock:
            if self._names is not None and time.monotonic() < self._expires:
                return self._names
        names = build_names(read(PROGRAMMES_QUERY), read(COURSES_QUERY))
        with self._lock:
            self._names, self._expires = names, time.monotonic() + NAMES_TTL_SECONDS
        return names

    def clear(self) -> None:
        with self._lock:
            self._names = None


names_cache = NamesCache()
