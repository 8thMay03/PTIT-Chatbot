"""Trả lời câu hỏi về chương trình đào tạo bằng đồ thị (khớp đồ thị), câu trả lời do hệ thống dựng.

:meth:`CurriculumAnswerer.try_answer` không ném lỗi: không khớp, tên lạ, Neo4j lỗi hay quá giờ đều
trả :class:`CurriculumOutcome` không có câu trả lời kèm ``reason``, và lượt hỏi đi luồng thường.
"""

from __future__ import annotations

import logging
import re
from collections import defaultdict
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field

from sqlalchemy.orm import Session

from app.generation.citations import numbered_contexts
from app.graph.catalog import course_key, load_review_pairs
from app.graph.client import GraphClient, GraphUnavailable, TurnReader, get_graph_client
from app.graph.curriculum import ELECTIVE, REQUIRED, SLOT
from app.graph.curriculum_names import (
    GraphNames,
    NamesCache,
    ProgrammeChoice,
    ProgrammeNode,
    names_cache,
)
from app.graph.curriculum_router import (
    COMMON_COURSES,
    COURSE_DETAIL,
    COURSES_OF_PROGRAMME,
    DIFFERENT_COURSES,
    NO_TEMPLATE,
    PROGRAMMES_WITH_COURSE,
    RoutedQuestion,
    looks_like_curriculum_keywords,
    mentions_known_name,
    route_with_llm,
)
from app.graph.evidence import load_evidence_chunks
from app.llm import BaseLLMProvider, LLMBudget, describe_error, get_query_llm_provider

logger = logging.getLogger(__name__)

MATCHED = "matched"
WARM_UP_SECONDS = 15.0
MAX_TRACE_RELATIONS = 300

_ROW_FIELDS = """
       p.ten AS chuyen_nganh, coalesce(p.thu_tu, 0) AS thu_tu_chuyen_nganh, p:ChuyenNganh AS co_chuyen_nganh,
       h.khoa AS khoa, h.ten AS ten, r.hoc_ky AS hoc_ky, r.tin_chi AS tin_chi, r.loai AS loai,
       r.thu_tu AS thu_tu, r.chunk_id AS chunk_id, r.chunk_hash AS chunk_hash
"""
ROWS_BY_PROGRAMME = f"""
MATCH (c:ChuongTrinh)-[:CO_CHUYEN_NGANH*0..1]->(p)-[r:CO_HOC_PHAN]->(h)
WHERE c.id IN $ids
RETURN c.id AS chuong_trinh, {_ROW_FIELDS}
ORDER BY chuong_trinh, thu_tu
"""
ROWS_BY_COURSE = f"""
MATCH (h:HocPhan)<-[r:CO_HOC_PHAN]-(p)
WHERE h.khoa IN $keys
OPTIONAL MATCH (c:ChuongTrinh)-[:CO_CHUYEN_NGANH]->(p)
RETURN coalesce(c.id, p.id) AS chuong_trinh, {_ROW_FIELDS}
ORDER BY chuong_trinh, thu_tu
"""


@dataclass(frozen=True)
class CourseRow:
    programme_id: str
    specialisation: str | None
    key: str
    name: str
    semester: int
    credits: float
    kind: str
    order: int
    chunk_id: str
    chunk_hash: str


@dataclass
class CurriculumOutcome:
    """``answer`` khác None là khớp đồ thị; ``debug`` chỉ dành cho người vận hành."""

    reason: str
    answer: str | None = None
    contexts: list[dict] = field(default_factory=list)
    debug: dict = field(default_factory=dict)
    # Nút và quan hệ đã đi qua, cho màn Thử câu hỏi.
    relations: list[dict] = field(default_factory=list)


class _NoAnswer(Exception):
    def __init__(self, reason: str) -> None:
        super().__init__(reason)
        self.reason = reason


class CurriculumAnswerer:
    def __init__(
        self,
        session_factory: Callable[[], Session],
        *,
        client_factory: Callable[[], GraphClient] = get_graph_client,
        llm_factory: Callable[[], BaseLLMProvider] = get_query_llm_provider,
        cache: NamesCache = names_cache,
    ) -> None:
        self._session_factory = session_factory
        self._client_factory = client_factory
        self._llm_factory = llm_factory
        self._cache = cache

    def try_answer(
        self,
        question: str,
        *,
        profile_cohort: str | None = None,
        dataset_ids: list[str] | None = None,
        budget: LLMBudget | None = None,
    ) -> CurriculumOutcome:
        debug: dict = {}
        reader: TurnReader | None = None
        try:
            if not looks_like_curriculum_keywords(question):
                raise _NoAnswer("no_rule_match")
            reader = TurnReader(self._client_factory())
            names = self._cache.get(reader)
            if not mentions_known_name(question, names):
                raise _NoAnswer("no_known_name")
            routed = self._route(question, budget)
            debug["route"] = routed.as_dict()
            if routed.template == NO_TEMPLATE:
                raise _NoAnswer("no_template")
            answer, contexts, rows = self._answer(
                question, routed, names, reader, profile_cohort, dataset_ids, debug
            )
            relations = [_relation(row, names) for row in rows[:MAX_TRACE_RELATIONS]]
            outcome = CurriculumOutcome(MATCHED, answer, contexts, debug, relations)
        except (_NoAnswer, GraphUnavailable) as exc:
            outcome = CurriculumOutcome(exc.reason, debug=debug)
        except Exception as exc:
            logger.exception("Lỗi khi trả lời bằng đồ thị chương trình đào tạo")
            outcome = CurriculumOutcome("internal_error", debug={**debug, "error": type(exc).__name__})
        outcome.debug["reason"] = outcome.reason
        if reader is not None:
            outcome.debug["graph_ms"] = reader.elapsed_ms
        return outcome

    def warm_up(self) -> None:
        """Mở kết nối và nạp danh sách tên trước, để câu hỏi đầu tiên không tốn thời gian kết nối."""
        client = self._client_factory()
        self._cache.get(lambda query, params=None: client.read(query, params, timeout=WARM_UP_SECONDS))

    def _route(self, question: str, budget: LLMBudget | None) -> RoutedQuestion:
        llm = self._llm_factory()
        if not llm.is_configured():
            raise _NoAnswer("llm_not_configured")
        step_budget = budget.optional_step(llm.timeout) if budget is not None else None
        if budget is not None and step_budget is None:
            raise _NoAnswer("skipped_budget")
        try:
            routed = route_with_llm(question, llm, step_budget)
        except Exception as exc:
            logger.info("Không chọn được mẫu câu hỏi đồ thị: %s", describe_error(exc))
            raise _NoAnswer("llm_error") from exc
        if routed is None:
            raise _NoAnswer("invalid_route")
        return routed

    def _answer(
        self,
        question: str,
        routed: RoutedQuestion,
        names: GraphNames,
        reader: TurnReader,
        profile_cohort: str | None,
        dataset_ids: list[str] | None,
        debug: dict,
    ) -> tuple[str, list[dict], list[CourseRow]]:
        course_keys: list[str] = []
        course_names = routed.courses
        joined = " và ".join(course_names)
        # "CTDL và giải thuật" là một học phần dù LLM có thể tách thành hai tên.
        if len(course_names) > 1 and names.resolve_courses(joined):
            course_names = (joined,)
        for name in course_names:
            keys = names.resolve_courses(name)
            if not keys:
                raise _NoAnswer("unknown_course")
            if names.is_guessed(name, question):
                raise _NoAnswer("ambiguous_course")
            # Chương trình này ghi "Kinh tế vi mô", chương trình khác ghi "Kinh tế vi mô 1": hỏi tên
            # không số thì trả lời cả hai, mỗi tên một mục, để danh sách không thiếu.
            keys = [*keys, *(other for key in keys for other in names.numbered_siblings(key))]
            course_keys += [key for key in keys if key not in course_keys]
        choices: list[ProgrammeChoice] = []
        if routed.template != PROGRAMMES_WITH_COURSE:
            for name in routed.programmes:
                choice = names.resolve_programme(name, question, profile_cohort)
                if choice is None:
                    raise _NoAnswer("unknown_programme")
                choices.append(choice)
        wanted = {COMMON_COURSES: 2, DIFFERENT_COURSES: 2, PROGRAMMES_WITH_COURSE: 0}.get(routed.template, 1)
        if len(choices) != wanted or (wanted == 2 and choices[0].programme.id == choices[1].programme.id):
            raise _NoAnswer("wrong_parameters")
        if routed.template in (PROGRAMMES_WITH_COURSE, COURSE_DETAIL) and not course_keys:
            raise _NoAnswer("wrong_parameters")
        debug["programmes"] = [choice.programme.id for choice in choices]
        debug["courses"] = course_keys

        if routed.template == PROGRAMMES_WITH_COURSE:
            raw = reader(ROWS_BY_COURSE, {"keys": course_keys})
        else:
            raw = reader(ROWS_BY_PROGRAMME, {"ids": debug["programmes"]})
        rows = [_course_row(row) for row in raw]
        if routed.template == COURSE_DETAIL:
            rows = [row for row in rows if row.key in course_keys]
        if not rows:
            raise _NoAnswer("no_rows")
        with self._session_factory() as session:
            chunks = load_evidence_chunks(session, {(r.chunk_id, r.chunk_hash) for r in rows}, dataset_ids)
        usable = [row for row in rows if row.chunk_id in chunks]
        debug["rows"], debug["dropped_rows"] = len(rows), len(rows) - len(usable)
        if not usable:
            raise _NoAnswer("no_valid_chunk")
        # Chỉ câu "chương trình nào có" vẫn đúng khi bỏ bớt dòng. Danh sách, phép so sánh và tổng của
        # một chương trình mà thiếu dòng thì sai, nên nhường cho luồng thường.
        if len(usable) < len(rows) and routed.template != PROGRAMMES_WITH_COURSE:
            raise _NoAnswer("stale_rows")

        text = _Renderer(names, routed, choices, usable, course_keys).render()
        if text is None:
            raise _NoAnswer("no_rows")
        return *_number_citations(text, chunks), usable


def _relation(row: CourseRow, names: GraphNames) -> dict:
    programme = names.programmes.get(row.programme_id)
    source = programme.name if programme is not None else row.programme_id
    kind = {REQUIRED: "bắt buộc", ELECTIVE: "tự chọn"}.get(row.kind, "ô tự chọn")
    return {
        "source": source if row.specialisation is None else f"{source} › {row.specialisation}",
        "relation": f"học kỳ {row.semester}, {_credits(row.credits)}, {kind}",
        "target": row.name,
        "chunk_id": row.chunk_id,
    }


def _course_row(row: dict) -> CourseRow:
    return CourseRow(
        programme_id=row["chuong_trinh"],
        specialisation=row["chuyen_nganh"] if row["co_chuyen_nganh"] else None,
        key=row["khoa"],
        name=row["ten"],
        semester=int(row["hoc_ky"]),
        credits=float(row["tin_chi"]),
        kind=row["loai"],
        order=int(row["thu_tu"]),
        chunk_id=row["chunk_id"],
        chunk_hash=row["chunk_hash"],
    )


# Dấu chỗ trích dẫn trong lúc dựng câu; đổi thành [n] khi đã biết thứ tự các đoạn.
_CITE_RE = re.compile("\x00([^\x00]+)\x00")


def _cite(rows: Iterable[CourseRow]) -> str:
    return "".join(f"\x00{chunk_id}\x00" for chunk_id in dict.fromkeys(row.chunk_id for row in rows))


def _number_citations(text: str, chunks: dict[str, dict]) -> tuple[str, list[dict]]:
    order = list(dict.fromkeys(_CITE_RE.findall(text)))
    contexts = [chunks[chunk_id] for chunk_id in order]
    numbers = {chunk_id: number for chunk_id, (number, _) in zip(order, numbered_contexts(contexts))}

    def replace(match: re.Match[str]) -> str:
        # Hai đoạn của cùng một mục chung số: "[3][3]" chỉ in một lần.
        found = dict.fromkeys(numbers[chunk_id] for chunk_id in _CITE_RE.findall(match.group(0)))
        return " " + "".join(f"[{number}]" for number in found)

    return re.sub("(?:\x00[^\x00]+\x00)+", replace, text), contexts


def _credits(value: float) -> str:
    return (f"{value:g}").replace(".", ",") + " tín chỉ"


class _Renderer:
    """Khuôn câu trả lời của từng mẫu. Mỗi dòng kết quả mang trích dẫn, danh sách không bị cắt."""

    def __init__(
        self,
        names: GraphNames,
        routed: RoutedQuestion,
        choices: list[ProgrammeChoice],
        rows: list[CourseRow],
        course_keys: list[str],
    ) -> None:
        self.names = names
        self.routed = routed
        self.choices = choices
        self.rows = rows
        self.course_keys = course_keys

    def render(self) -> str | None:
        body = {
            COURSES_OF_PROGRAMME: self._courses_of_programme,
            PROGRAMMES_WITH_COURSE: self._programmes_with_course,
            COMMON_COURSES: self._common,
            DIFFERENT_COURSES: self._different,
            COURSE_DETAIL: self._detail,
        }.get(self.routed.template, self._totals)()
        if body is None:
            return None
        notes = list(dict.fromkeys(note for choice in self.choices for note in choice.notes))
        return body + ("\n\n**Lưu ý**\n" + "\n".join(f"- {note}" for note in notes) if notes else "")

    # ---- Dùng chung ----
    @property
    def _programme(self) -> ProgrammeNode:
        return self.choices[0].programme

    def _filtered(self) -> tuple[list[CourseRow], str]:
        """Dòng sau khi lọc học kỳ, chuyên ngành; và cụm mô tả phạm vi để đưa vào câu mở đầu."""
        rows, scope = self.rows, ""
        if self.routed.specialisation:
            found = self.names.resolve_specialisation(self._programme, self.routed.specialisation)
            if found is None:
                raise _NoAnswer("unknown_specialisation")
            rows = [row for row in rows if row.specialisation == found]
            scope += f", chuyên ngành {found}"
        if self.routed.semesters:
            rows = [row for row in rows if row.semester in self.routed.semesters]
            scope += f", học kỳ {', '.join(map(str, self.routed.semesters))}"
        return rows, scope

    def _by_specialisation(self, rows: list[CourseRow]) -> dict[str | None, list[CourseRow]]:
        groups: dict[str | None, list[CourseRow]] = defaultdict(list)
        for row in rows:
            groups[row.specialisation].append(row)
        return dict(groups)

    # ---- Mẫu 1 ----
    def _courses_of_programme(self) -> str | None:
        rows, scope = self._filtered()
        if self.routed.kind == ELECTIVE:
            rows = [row for row in rows if row.kind != REQUIRED]
            scope += ", phần tự chọn"
        elif self.routed.kind == REQUIRED:
            rows = [row for row in rows if row.kind == REQUIRED]
            scope += ", phần bắt buộc"
        if not rows:
            return None
        groups = self._by_specialisation(rows)
        intro = f"Học phần của chương trình **{self._programme.name}**{scope}:"
        if len(groups) == 1:
            return f"{intro}\n\n{_semester_list(next(iter(groups.values())))}"
        # Phần giống hệt nhau ở mọi chuyên ngành in một lần, sau đó là phần riêng từng chuyên ngành.
        shared = set.intersection(*({_identity(row) for row in group} for group in groups.values()))
        first = next(iter(groups.values()))
        parts = [intro]
        if shared:
            common = [row for row in first if _identity(row) in shared]
            parts.append(f"**Chung cho cả {len(groups)} chuyên ngành**\n\n{_semester_list(common)}")
        for name, group in groups.items():
            own = [row for row in group if _identity(row) not in shared]
            if own:
                parts.append(f"**Riêng chuyên ngành {name}**\n\n{_semester_list(own)}")
        return "\n\n".join(parts)

    # ---- Mẫu 2 ----
    def _programmes_with_course(self) -> str:
        parts = []
        for key in self.course_keys:
            rows = [row for row in self.rows if row.key == key]
            if not rows:
                continue
            by_programme: dict[str, list[CourseRow]] = defaultdict(list)
            for row in rows:
                by_programme[row.programme_id].append(row)
            lines = [
                f"- {self.names.programmes[programme_id].name}: {_placement(group)}"
                for programme_id, group in sorted(
                    by_programme.items(), key=lambda item: self.names.programmes[item[0]].name
                )
                if programme_id in self.names.programmes
            ]
            parts.append(f"Có **{len(lines)} chương trình đào tạo** có học phần **{rows[0].name}**:\n" + "\n".join(lines))
        return "\n\n".join(parts)

    # ---- Mẫu 3 và 4 ----
    def _courses_by_key(self, programme: ProgrammeNode) -> dict[str, list[CourseRow]]:
        found: dict[str, list[CourseRow]] = defaultdict(list)
        for row in self.rows:
            if row.programme_id == programme.id and row.kind != SLOT:
                found[row.key].append(row)
        return found

    def _common(self) -> str | None:
        left, right = (choice.programme for choice in self.choices)
        one, two = self._courses_by_key(left), self._courses_by_key(right)
        shared = [key for key in one if key in two]
        if not shared:
            return None
        lines = []
        for key in shared:
            credits = {row.credits for row in (*one[key], *two[key])}
            if len(credits) == 1:
                detail = _credits(next(iter(credits)))
            else:
                detail = f"{_credits_of(one[key])} ở {left.name}, {_credits_of(two[key])} ở {right.name}"
            elective = _elective_note(one[key], two[key], left.name, right.name)
            lines.append(f"- {one[key][0].name} ({detail}{elective}){_cite((one[key][0], two[key][0]))}")
        return (
            f"Hai chương trình **{left.name}** và **{right.name}** có **{len(shared)} học phần chung** "
            "(so theo tên học phần):\n" + "\n".join(lines)
        )

    def _different(self) -> str | None:
        left, right = (choice.programme for choice in self.choices)
        parts = [self._only_in(left, right)]
        if self.routed.both_ways:
            parts.append(self._only_in(right, left))
        return "\n\n".join(part for part in parts if part) or None

    def _only_in(self, left: ProgrammeNode, right: ProgrammeNode) -> str | None:
        one, two = self._courses_by_key(left), self._courses_by_key(right)
        only = [key for key in one if key not in two]
        if not only:
            return None
        similar = _pending_pairs()
        lines = []
        for key in only:
            near = [two[other][0].name for other in similar.get(key, ()) if other in two]
            hint = f" (có thể là học phần {near[0]} của {right.name}, tên gần giống)" if near else ""
            lines.append(f"- {one[key][0].name}{hint}: {_placement(one[key])}")
        # Căn cứ cho vế "không có": đoạn đầu của chương trình thứ hai.
        other = next(iter(two.values()), None)
        checked = f" Đã đối chiếu với toàn bộ học phần của {right.name}{_cite(other[:1])}." if other else ""
        return (
            f"Chương trình **{left.name}** có **{len(only)} học phần** không có trong **{right.name}** "
            f"(so theo tên học phần):\n" + "\n".join(lines) + (f"\n\n{checked.strip()}" if checked else "")
        )

    # ---- Mẫu 5 ----
    def _detail(self) -> str | None:
        rows, scope = self._filtered()
        lines = []
        for key in self.course_keys:
            group = [row for row in rows if row.key == key]
            if group:
                lines.append(f"- **{group[0].name}**: {_placement(group)}")
        if not lines:
            return None
        return f"Trong chương trình **{self._programme.name}**{scope}:\n" + "\n".join(lines)

    # ---- Mẫu 6 ----
    def _totals(self) -> str | None:
        rows, scope = self._filtered()
        if not rows:
            return None
        groups = self._by_specialisation(rows)
        parts = [f"Khối lượng học tập của chương trình **{self._programme.name}**{scope}:"]
        for name, group in groups.items():
            block, missing = _totals_block(group)
            parts.append((f"**Chuyên ngành {name}**\n" if name and len(groups) > 1 else "") + block)
            if missing:
                parts.append(
                    f"Tài liệu liệt kê học phần tự chọn ở học kỳ {', '.join(map(str, missing))} nhưng không ghi phải "
                    "chọn bao nhiêu tín chỉ, nên các con số trên chỉ gồm phần bắt buộc của học kỳ đó."
                )
        if len(groups) > 1:
            parts.append("Mỗi sinh viên chỉ học một chuyên ngành, không cộng các chuyên ngành với nhau.")
        parts.append("Số liệu cộng từ bảng cấu trúc chương trình trong tài liệu.")
        return "\n\n".join(parts)


def _pending_pairs() -> dict[str, list[str]]:
    """Khóa học phần → khóa có tên gần giống mà người dùng chưa quyết định có phải là một."""
    pairs: dict[str, list[str]] = defaultdict(list)
    for row in load_review_pairs():
        one, two = course_key(row["ten_1"]), course_key(row["ten_2"])
        if row["cung_hoc_phan"].strip() == "" and one != two:
            pairs[one].append(two)
            pairs[two].append(one)
    return pairs


def _identity(row: CourseRow) -> tuple:
    return row.key if row.kind != SLOT else row.name, row.semester, row.credits, row.kind


def _placement(rows: list[CourseRow]) -> str:
    """"học kỳ 3, 3 tín chỉ, tự chọn"; khác nhau giữa các chuyên ngành thì tách ra."""
    by_place: dict[tuple, list[CourseRow]] = defaultdict(list)
    for row in rows:
        by_place[(row.semester, row.credits, row.kind)].append(row)
    every = {row.specialisation for row in rows}
    pieces = []
    for (semester, credits, kind), group in sorted(by_place.items(), key=lambda item: item[0][0]):
        text = f"học kỳ {semester}, {_credits(credits)}" + (", tự chọn" if kind == ELECTIVE else "")
        inside = {row.specialisation for row in group}
        if None not in inside and (inside != every or len(by_place) > 1):
            text += f" (chuyên ngành {', '.join(dict.fromkeys(row.specialisation or '' for row in group))})"
        pieces.append(text + _cite(group))
    return "; ".join(pieces)


def _credits_of(rows: list[CourseRow]) -> str:
    return " hoặc ".join(_credits(value) for value in sorted({row.credits for row in rows}))


def _elective_note(one: list[CourseRow], two: list[CourseRow], left: str, right: str) -> str:
    elective = [all(row.kind == ELECTIVE for row in rows) for rows in (one, two)]
    if all(elective):
        return ", tự chọn"
    if any(elective):
        return f", tự chọn ở {left if elective[0] else right}"
    return ""


def _semester_list(rows: list[CourseRow]) -> str:
    by_semester: dict[int, list[CourseRow]] = defaultdict(list)
    for row in rows:
        by_semester[row.semester].append(row)
    blocks = []
    for semester in sorted(by_semester):
        group = by_semester[semester]
        lines = [f"**Học kỳ {semester}**{_cite(group)}"]
        lines += [f"- {row.name} ({_credits(row.credits)})" for row in group if row.kind != ELECTIVE]
        # Cùng một học phần tự chọn lặp lại dưới nhiều ô "tự chọn 1, 2, 3" của học kỳ.
        options = dict.fromkeys(f"{row.name} ({_credits(row.credits)})" for row in group if row.kind == ELECTIVE)
        if options:
            lines.append("- Các học phần để chọn:")
            lines += [f"  - {option}" for option in options]
        blocks.append("\n".join(lines))
    return "\n\n".join(blocks)


def _totals_block(rows: list[CourseRow]) -> tuple[str, list[int]]:
    by_semester: dict[int, list[CourseRow]] = defaultdict(list)
    for row in rows:
        by_semester[row.semester].append(row)
    lines, missing = [], []
    total = slots_total = 0.0
    courses = 0
    for semester in sorted(by_semester):
        group = by_semester[semester]
        required = [row for row in group if row.kind == REQUIRED]
        slots = [row for row in group if row.kind == SLOT]
        if not slots and any(row.kind == ELECTIVE for row in group):
            missing.append(semester)
        slot_credits = sum(row.credits for row in slots)
        credits = sum(row.credits for row in required) + slot_credits
        text = f"- Học kỳ {semester}: {_credits(credits)}, {len(required)} học phần bắt buộc"
        if slots:
            text += f" và phần tự chọn {_credits(slot_credits)}"
        lines.append(text + _cite(group))
        total += credits
        slots_total += slot_credits
        courses += len(required)
    if len(by_semester) > 1:
        summary = f"- **Tổng: {_credits(total)}**, {courses} học phần bắt buộc"
        if slots_total:
            summary += f", trong đó phần tự chọn là {_credits(slots_total)}"
        lines.append(summary)
    return "\n".join(lines), missing
