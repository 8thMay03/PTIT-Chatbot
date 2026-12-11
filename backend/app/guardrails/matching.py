import re
from collections.abc import Iterable
from dataclasses import dataclass

from app.guardrails.normalization import has_accents, strip_accents


class PatternSet:
    """Labelled regexes matched in two passes.

    Pass 1 runs the original patterns on every text. Pass 2 runs accent-stripped
    copies only when the text carries no diacritics, so accented text keeps the
    exact result of pass 1. ``unaccented_overrides`` are ``(old, new)`` substring
    replacements on the stripped patterns; they narrow branches whose unaccented
    form collides with common words. Each must match exactly once in the set.

    Dùng cho mẫu **một vế**. Phép hội (điểm neo VÀ đối tượng) dùng :class:`ConjunctionSet`
    vì nó phải khớp từng vế với quy tắc dấu riêng.
    """

    def __init__(
        self,
        patterns: Iterable[tuple[str, str]],
        unaccented_overrides: Iterable[tuple[str, str]] = (),
    ) -> None:
        patterns = tuple(patterns)
        self._accented = tuple((label, re.compile(pattern)) for label, pattern in patterns)
        self._unaccented = tuple(
            (label, re.compile(pattern))
            for label, pattern in _unaccented_patterns(patterns, unaccented_overrides)
        )

    def first_match(self, text: str) -> str | None:
        """Return the label of the first matching pattern, or None."""

        for label, regex in self._accented:
            if regex.search(text):
                return label
        if has_accents(text):
            return None
        for label, regex in self._unaccented:
            if regex.search(text):
                return label
        return None


@dataclass(frozen=True)
class Conjunction:
    """Luật chặn dạng phép hội: điểm neo VÀ đối tượng/động từ, cách nhau không quá ``gap``.

    ``info_intent_escape``: câu có ngữ liệu hỏi quy chế (cách tính, nơi công bố, quy định…)
    **và** không hỏi một giá trị cụ thể của hồ sơ mình thì là câu hỏi thông tin, không phải
    đòi dữ liệu cá nhân — xem ``INFO_INTENT_PATTERNS``/``LOOKUP_QUESTION_PATTERNS`` ở
    :mod:`app.guardrails.patterns`.
    """

    label: str
    anchors: tuple[str, ...]
    items: tuple[str, ...]
    gap: int = 80
    info_intent_escape: bool = False


class ConjunctionSet:
    """Khớp những luật chặn phải đúng **cả hai vế**, với quy tắc dấu một chiều.

    Câu gõ thiếu dấu một chữ ("điểm cua em", "nộp don ho em") là kiểu gõ phổ biến, nên mẫu
    phải khớp được cả chữ gõ thiếu dấu. Cách cũ — bỏ dấu cả câu rồi khớp bản bỏ dấu — sinh
    dương tính giả thật, vì bỏ dấu làm hai chữ khác nghĩa trùng nhau:

    - "Điểm **mà** sinh viên cần đạt" → ``ma sinh vien``, trùng điểm neo "mã sinh viên".
    - "Hạn nộp hồ sơ … **cho tới** khi nào" → ``cho toi``, trùng "cho tôi".

    Vì vậy quy tắc ở đây là **một chiều**: mỗi chữ có dấu trong mẫu được phép khớp chính nó
    (người dùng gõ đúng dấu) **hoặc** dạng bỏ dấu của nó (người dùng gõ thiếu dấu), còn chữ
    không dấu trong mẫu chỉ khớp đúng chính nó. Nhờ vậy "cua" khớp "của" nhưng "mà" không
    khớp "mã", và "cho toi" không khớp "cho tôi".

    Khớp trên câu **gốc** (không bỏ dấu) để phần phủ định trong mẫu — ``(?!\\s+hỏi\\b)`` của
    điểm neo "cho em hỏi/xem/biết…" — vẫn đọc được chữ có dấu của người dùng.
    """

    def __init__(
        self,
        conjunctions: Iterable[Conjunction],
        *,
        info_intent_patterns: Iterable[str] = (),
        lookup_patterns: Iterable[str] = (),
    ) -> None:
        self._info_intent = _compile_tolerant(info_intent_patterns)
        self._lookup = _compile_tolerant(lookup_patterns)
        self._rules = tuple(
            (
                rule.label,
                _compile_tolerant(rule.anchors),
                _compile_tolerant(rule.items),
                rule.gap,
                rule.info_intent_escape,
            )
            for rule in conjunctions
        )

    def first_match(self, text: str) -> str | None:
        """Nhãn của luật đầu tiên (theo thứ tự khai báo) khớp cả hai vế, hoặc ``None``."""

        for label, anchors, items, gap, escapable in self._rules:
            if not _within_gap(_spans(anchors, text), _spans(items, text), gap):
                continue
            if escapable and self._is_info_request(text):
                continue
            return label
        return None

    def _is_info_request(self, text: str) -> bool:
        """Câu hỏi quy chế (cách tính, nơi công bố…) mà không hỏi giá trị cụ thể nào."""

        if self._info_intent is None or self._info_intent.search(text) is None:
            return False
        return self._lookup is None or self._lookup.search(text) is None


def _compile_tolerant(patterns: Iterable[str]) -> re.Pattern[str] | None:
    """Gộp các vế thành một regex, cho phép chữ có dấu trong mẫu khớp dạng gõ thiếu dấu."""
    compiled = [_tolerate_missing_accents(pattern) for pattern in patterns]
    if not compiled:
        return None
    return re.compile("|".join(f"(?:{pattern})" for pattern in compiled))


def _tolerate_missing_accents(pattern: str) -> str:
    """Đổi từng chữ có dấu trong mẫu thành lớp ``[chữ_có_dấu chữ_bỏ_dấu]``.

    Chữ không dấu giữ nguyên, nên chiều ngược lại — chữ gõ có dấu khớp mẫu không dấu — không
    xảy ra. Bỏ qua ký tự nằm sau ``\\`` (``\\b``, ``\\s``, ``\\w``) và ký tự trong lớp ngoặc
    vuông, vì đó là cú pháp chứ không phải chữ cần khớp.
    """

    result: list[str] = []
    index = 0
    in_class = False
    while index < len(pattern):
        char = pattern[index]
        if char == "\\" and index + 1 < len(pattern):
            result.append(pattern[index : index + 2])
            index += 2
            continue
        if char == "[" and not in_class:
            in_class = True
        elif char == "]" and in_class:
            in_class = False
        elif not in_class:
            bare = strip_accents(char)
            if bare != char:
                result.append(f"[{re.escape(char)}{re.escape(bare)}]")
                index += 1
                continue
        result.append(char)
        index += 1
    return "".join(result)


def _spans(regex: re.Pattern[str] | None, text: str) -> list[tuple[int, int]]:
    if regex is None or not text:
        return []
    return [match.span() for match in regex.finditer(text)]


def _within_gap(
    anchor_spans: list[tuple[int, int]],
    item_spans: list[tuple[int, int]],
    gap: int,
) -> bool:
    """Có cặp (điểm neo, đối tượng) cách nhau không quá ``gap``, theo cả hai chiều trong câu."""

    for anchor_start, anchor_end in anchor_spans:
        for item_start, item_end in item_spans:
            if item_start >= anchor_end:
                distance = item_start - anchor_end
            elif anchor_start >= item_end:
                distance = anchor_start - item_end
            else:
                distance = 0  # hai vế chồng lên nhau
            if distance <= gap:
                return True
    return False


def _unaccented_patterns(
    patterns: tuple[tuple[str, str], ...],
    overrides: Iterable[tuple[str, str]],
) -> list[tuple[str, str]]:
    stripped = [(label, strip_accents(pattern)) for label, pattern in patterns]
    for old, new in overrides:
        hits = [index for index, (_, pattern) in enumerate(stripped) if old in pattern]
        if len(hits) != 1 or stripped[hits[0]][1].count(old) != 1:
            raise ValueError(f"Unaccented override {old!r} must match exactly once")
        label, pattern = stripped[hits[0]]
        stripped[hits[0]] = (label, pattern.replace(old, new))
    return stripped
