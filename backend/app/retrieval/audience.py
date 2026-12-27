"""Ưu tiên đoạn đúng khóa, ngành của sinh viên khi truy xuất (QT4).

Thiết kế 2.5.2 yêu cầu Bộ truy xuất nhận (câu hỏi độc lập, khóa, ngành) và sau khi hợp nhất
kết quả thì **ưu tiên** đoạn đúng khóa, ngành — không lọc cứng: đoạn của khóa khác vẫn dùng
được khi không đủ đoạn phù hợp hoặc khi câu hỏi nêu rõ khóa đó (Q-5, Q-8).

Quy ước dữ liệu bảng ``audiences`` (mục 2.6):

- Dòng ``chunk_id`` rỗng áp dụng cho cả tài liệu; có ``chunk_id`` thì chỉ áp dụng cho đoạn đó.
- ``cohort``/``major`` rỗng = mọi khóa/mọi ngành.
- Tài liệu không có dòng nào = áp dụng cho mọi đối tượng.

Module này là hàm thuần trên dữ liệu đã nạp: không gọi mạng, không import ``app.generation``.
"""

from __future__ import annotations

import re
from collections.abc import Callable, Iterable
from dataclasses import dataclass

from app.core.config import settings
from app.retrieval.priority import order_contexts

MATCH = "match"
GENERAL = "general"
MISMATCH = "mismatch"

# Bậc riêng cho ``classify``: ``general`` phải THUA ``match`` (AC-02: match > general > mismatch).
# Bảng bậc dùng khi sắp xếp nằm ở ``app.retrieval.priority`` (ở đó general == match để không đè thứ
# tự liên quan gốc); dùng chung bảng đó thì dòng ``(None, None)`` đứng trước dòng khớp sẽ giữ
# ``best = general`` và che mất ``match``.
_CLASSIFY_RANK = {MATCH: 0, GENERAL: 1, MISMATCH: 2}

# Khóa trong miền năm của dữ liệu (2015..2035): D20, K2021, "khóa 22". Biên ``(?!\w)`` chặn
# ``D21x``; ``(?!-[a-z]{2})`` chặn hậu tố chữ của mã biểu mẫu như ``D21-TS``/``D20-LT`` nhưng
# vẫn nhận ``D21-D22`` (``-D`` rồi tới chữ số nên không khớp hai chữ cái).
_COHORT_CODE_RE = re.compile(
    r"(?<!\w)[dk]\s?(?:20)?(1[5-9]|2\d|3[0-5])(?!\w)(?!-[a-z]{2})",
    re.IGNORECASE,
)
# "khóa 2021", "khoa 21", "khóa D22" — nhưng không nhận "khoa CNTT".
_COHORT_WORD_RE = re.compile(
    r"\bkh(?:óa|oá|oa)\s+(?:[dk]\s?)?(?:20)?(1[5-9]|2\d|3[0-5])\b",
    re.IGNORECASE,
)
# "D21", "K21", "K2021", "D2021", "2021", "21" → D21. Giá trị khác giữ nguyên dạng viết hoa.
_COHORT_FORMAT_RE = re.compile(r"^(?:d|k)?(?:20)?(\d{2})$", re.IGNORECASE)

# Khoảng "K2021-K2023" mở thành mọi khóa ở giữa; dài hơn mức này chỉ lấy hai đầu.
_MAX_RANGE_SPAN = 9


@dataclass(frozen=True)
class UserContext:
    """Khóa, ngành của sinh viên (CN01), dùng cho QT4 và khóa bộ nhớ đệm (CN13)."""

    cohort: str | None = None
    major: str | None = None

    @property
    def complete(self) -> bool:
        return bool(self.cohort and self.major)

    def as_dict(self) -> dict:
        return {"cohort": self.cohort, "major": self.major}


@dataclass(frozen=True)
class AudienceTarget:
    """Đích so khớp đối tượng của một lượt truy xuất.

    ``cohorts`` rỗng = sinh viên chưa có khóa; ``major`` None = chưa có ngành. ``cohort_source``
    ghi khóa lấy từ hồ sơ hay từ câu hỏi (D-03) để tra ``retrieval_debug.audience_targets``.
    """

    cohorts: frozenset[str] = frozenset()
    major: str | None = None
    cohort_source: str = "profile"

    def as_dict(self, query: str) -> dict:
        return {
            "query": query,
            "cohorts": sorted(self.cohorts),
            "major": self.major,
            "cohort_source": self.cohort_source,
        }


def normalize_cohort(value: object) -> str | None:
    """Chuẩn hóa khóa về dạng ``D{yy}`` để so với dòng ``audiences.cohort``.

    ``D21``, ``K21``, ``K2021``, ``D2021``, ``2021``, ``21`` đều thành ``D21``; giá trị không
    nhận dạng được trả nguyên dạng viết hoa (so bằng nhau). Rỗng/None → None.
    """
    if value is None:
        return None
    text = "".join(str(value).split()).upper()
    if not text:
        return None
    match = _COHORT_FORMAT_RE.match(text)
    if match:
        return f"D{match.group(1)}"
    return text


# "Khoảng" giữa hai khóa: gạch nối ASCII, en-dash, em-dash (văn bản Word hay dùng – —).
_RANGE_SEPARATORS = frozenset({"-", "\u2013", "\u2014", "\u2212"})


def query_cohorts(query: str) -> frozenset[str]:
    """Khóa mà câu hỏi nêu rõ (D-03), đã chuẩn hóa ``D{yy}``; rỗng khi câu không nêu khóa."""
    if not query:
        return frozenset()
    matches: list[tuple[int, int, str]] = []
    for regex in (_COHORT_CODE_RE, _COHORT_WORD_RE):
        matches.extend(
            (match.start(), match.end(), f"D{match.group(1)}") for match in regex.finditer(query)
        )
    if not matches:
        return frozenset()
    # Hai mẫu có thể khớp chồng nhau ("khóa d22"); giữ khớp dài nhất bắt đầu sớm nhất.
    matches.sort(key=lambda item: (item[0], -item[1]))
    spans: list[tuple[int, int, str]] = []
    for start, end, cohort in matches:
        if spans and end <= spans[-1][1]:
            continue
        spans.append((start, end, cohort))

    cohorts: set[str] = set()
    index = 0
    while index < len(spans):
        start, end, cohort = spans[index]
        cohorts.add(cohort)
        if index + 1 < len(spans):
            following = spans[index + 1]
            # "K2021–K2023" (en-dash) và "K2021—K2023" (em-dash) cũng là khoảng, không chỉ "-".
            if query[end : following[0]].strip() in _RANGE_SEPARATORS:
                cohorts.update(_expand_range(cohort, following[2]))
                index += 1
        index += 1
    return frozenset(cohorts)


def _expand_range(first: str, last: str) -> set[str]:
    """``D21``–``D23`` → {D21, D22, D23}; khoảng ngược hoặc quá dài chỉ lấy hai đầu."""
    try:
        start, end = int(first[1:]), int(last[1:])
    except ValueError:
        return {first, last}
    if end <= start or end - start > _MAX_RANGE_SPAN:
        return {first, last}
    return {f"D{year}" for year in range(start, end + 1)}


def build_target(user_context: object | None, query: str) -> AudienceTarget | None:
    """Đích so khớp của lượt truy xuất; None = không áp ưu tiên đối tượng.

    Không có hồ sơ, hoặc hồ sơ không có cả khóa lẫn ngành → None (kể cả khi câu hỏi nêu khóa):
    người dùng ẩn danh, màn thử truy xuất và eval giữ nguyên hành vi cũ.
    """
    if user_context is None:
        return None
    major = str(getattr(user_context, "major", None) or "").strip().upper() or None
    profile_cohort = normalize_cohort(getattr(user_context, "cohort", None))
    if not profile_cohort and not major:
        return None
    from_query = query_cohorts(query)
    if from_query:
        return AudienceTarget(cohorts=from_query, major=major, cohort_source="query")
    cohorts = frozenset({profile_cohort}) if profile_cohort else frozenset()
    return AudienceTarget(cohorts=cohorts, major=major, cohort_source="profile")


def _document_ids(contexts: Iterable[dict]) -> list[str]:
    """``document_id`` phân biệt của tập ứng viên; rỗng khi không đoạn nào có ``document_id``."""
    return sorted({str(context["document_id"]) for context in contexts if context.get("document_id")})


def load_audiences(session: object, contexts: Iterable[dict]) -> dict[str, list[dict]]:
    """Nạp mọi dòng ``audiences`` của các tài liệu trong tập ứng viên, gom theo ``document_id``.

    Một truy vấn cho cả lượt truy xuất (dùng chỉ mục ``ix_audiences_document``). Đoạn không có
    ``document_id`` bị bỏ qua; không đoạn nào có ``document_id`` thì không truy vấn.
    """
    document_ids = _document_ids(contexts)
    if not document_ids:
        return {}

    from sqlalchemy import select

    from app.db.models import Audience

    rows = session.execute(
        select(Audience.document_id, Audience.chunk_id, Audience.cohort, Audience.major).where(
            Audience.document_id.in_(document_ids)
        )
    ).all()
    grouped: dict[str, list[dict]] = {}
    for document_id, chunk_id, cohort, major in rows:
        grouped.setdefault(str(document_id), []).append(
            {"chunk_id": chunk_id, "cohort": cohort, "major": major}
        )
    return grouped


def make_audience_loader(session_factory: Callable[[], object]) -> Callable[[list[dict]], dict[str, list[dict]]]:
    """Bộ nạp ``audiences`` mặc định của ``Retriever``: mở một session cho mỗi lượt truy xuất.

    Không đoạn nào có ``document_id`` (hoặc tập ứng viên rỗng) thì trả rỗng luôn, không mượn kết
    nối DB vô ích.
    """

    def loader(contexts: list[dict]) -> dict[str, list[dict]]:
        if not _document_ids(contexts):
            return {}
        with session_factory() as session:  # type: ignore[union-attr]
            return load_audiences(session, contexts)

    return loader


def effective_rows(context: dict, rows: Iterable[dict]) -> list[dict]:
    """Dòng ``audiences`` có hiệu lực với một đoạn.

    Dòng cấp đoạn (``chunk_id`` thuộc ``chunk_id`` hoặc ``matched_child_ids``) thay dòng cấp tài
    liệu; không có dòng cấp đoạn nào thì dùng dòng cấp tài liệu (``chunk_id`` rỗng).
    """
    identifiers = {str(context["chunk_id"])} if context.get("chunk_id") else set()
    identifiers.update(str(child) for child in (context.get("matched_child_ids") or []) if child)
    chunk_rows = [row for row in rows if row.get("chunk_id") and str(row["chunk_id"]) in identifiers]
    if chunk_rows:
        return chunk_rows
    return [row for row in rows if not row.get("chunk_id")]


def _row_level(row: dict, target: AudienceTarget) -> str:
    row_cohort = normalize_cohort(row.get("cohort"))
    row_major = str(row.get("major") or "").strip().upper() or None

    cohort_ok = row_cohort is None or not target.cohorts or row_cohort in target.cohorts
    major_ok = row_major is None or target.major is None or row_major == target.major
    if not (cohort_ok and major_ok):
        return MISMATCH
    # Chỉ là "khớp" khi có ít nhất một trường mà cả dòng lẫn đích đều khác rỗng và bằng nhau;
    # qua được nhờ trường rỗng của dòng hoặc của đích thì chỉ là "áp dụng chung".
    if row_cohort is not None and row_cohort in target.cohorts:
        return MATCH
    if row_major is not None and target.major and row_major == target.major:
        return MATCH
    return GENERAL


def classify(context: dict, rows: Iterable[dict], target: AudienceTarget) -> str:
    """Mức khớp đối tượng của một đoạn: ``match`` > ``general`` > ``mismatch``.

    Đoạn không có dòng ``audiences`` nào có hiệu lực (kể cả tài liệu không khai báo đối tượng)
    là ``general``: áp dụng cho mọi đối tượng.
    """
    effective = effective_rows(context, rows)
    if not effective:
        return GENERAL
    best = MISMATCH
    for row in effective:
        level = _row_level(row, target)
        # Bậc của classify, KHÔNG dùng _LEVEL_ORDER (ở đó general == match nên dòng chung
        # đứng trước sẽ che mất dòng khớp).
        if _CLASSIFY_RANK[level] < _CLASSIFY_RANK[best]:
            best = level
        if best == MATCH:
            break
    return best


def annotate(contexts: list[dict], rows_by_document: dict[str, list[dict]], target: AudienceTarget) -> list[dict]:
    """Gắn ``audience_match`` và ``audiences`` (dòng có hiệu lực) lên từng đoạn, tại chỗ."""
    for context in contexts:
        rows = rows_by_document.get(str(context.get("document_id")), [])
        effective = effective_rows(context, rows)
        context["audience_match"] = classify(context, rows, target)
        context["audiences"] = [
            {
                "cohort": row.get("cohort"),
                "major": row.get("major"),
                "level": "chunk" if row.get("chunk_id") else "document",
            }
            for row in effective
        ]
    return contexts


def prioritize(contexts: list[dict]) -> list[dict]:
    """Ưu tiên đối tượng áp dụng (khóa chính) và văn bản chính thức (khóa phụ).

    Chỉ là một lời gọi ``priority.order_contexts`` để mọi đường ưu tiên của lượt dùng chung một
    quy tắc: đoạn khớp/áp dụng chung đứng trước đoạn của khóa, ngành khác, và trong mỗi nhóm thì
    đoạn từ văn bản chính thức đứng trước. Không đẩy ``match`` lên trên ``general`` để không đè thứ
    tự liên quan của RRF/reranker; tắt ``OFFICIAL_PRIORITY_ENABLED`` thì chỉ còn bước đối tượng.
    """
    return order_contexts(
        contexts,
        official=settings.official_priority_enabled,
        audience=True,
    )


def audience_first(contexts: list[dict]) -> list[dict]:
    """Chỉ đẩy đoạn sai đối tượng xuống, không đụng tới văn bản chính thức.

    Dùng cho mọi bước còn cắt hoặc trộn về sau (round-robin, RRF): ưu tiên văn bản chính thức ở
    đó sẽ đổi tập đoạn được giữ lại, trong khi nó chỉ được phép đổi thứ tự trong ``top_k``.
    """
    return order_contexts(contexts, official=False, audience=True)


def prioritized_cut(contexts: list[dict], top_k: int) -> list[dict]:
    """Sắp theo đối tượng trên cả tập → cắt ``top_k`` → mới ưu tiên văn bản chính thức.

    Đối tượng áp dụng được phép kéo đoạn đúng khóa/ngành từ ngoài ``top_k`` vào (Q-5, Q-8); văn
    bản chính thức thì không (ticket 09): sắp cả hai khóa rồi mới cắt thì một đoạn không chính
    thức nằm trong ``top_k`` bị đoạn chính thức hạng thấp hơn đẩy ra. Tập không có đoạn sai đối
    tượng thì bước đầu là no-op, nên hàm này bằng ``prioritize(contexts[:top_k])``.
    """
    return prioritize(audience_first(contexts)[:top_k])


def is_mismatched(context: dict) -> bool:
    """Đoạn bị đánh dấu sai đối tượng áp dụng của hồ sơ."""
    return context.get("audience_match") == MISMATCH


def has_mismatch(contexts: Iterable[dict]) -> bool:
    return any(is_mismatched(context) for context in contexts)
