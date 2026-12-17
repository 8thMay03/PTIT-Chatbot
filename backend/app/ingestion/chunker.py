from dataclasses import dataclass
import re

from app.ingestion.cleaner import clean_text
from app.ingestion.legal_units import LegalUnits, extract_legal_units

_HR_ONLY = re.compile(r"^(\*\s*){3,}$|^(-\s*){3,}$|^(_\s*){3,}$")
_HTML_TABLE_START = re.compile(r"<table\b", re.IGNORECASE)
_HTML_TABLE_END = re.compile(r"</table\s*>", re.IGNORECASE)
_HTML_THEAD = re.compile(r"<thead\b[^>]*>.*?</thead\s*>", re.IGNORECASE | re.DOTALL)
_HTML_TFOOT = re.compile(r"<tfoot\b[^>]*>.*?</tfoot\s*>", re.IGNORECASE | re.DOTALL)
_HTML_CAPTION = re.compile(r"<caption\b[^>]*>.*?</caption\s*>", re.IGNORECASE | re.DOTALL)
_HTML_TR = re.compile(r"<tr\b[^>]*>.*?</tr\s*>", re.IGNORECASE | re.DOTALL)
_HTML_TBODY = re.compile(r"<tbody\b[^>]*>.*?</tbody\s*>", re.IGNORECASE | re.DOTALL)
_HTML_TR_OPEN = re.compile(r"<tr\b[^>]*>", re.IGNORECASE)

# Dấu kết câu trên cùng một dòng; chỉ là ranh giới khi không nằm trong ngoặc/liên kết.
_TERMINATORS = frozenset(".!?;")
_PARAGRAPH_SPLIT = re.compile(r"\n{2,}")
_OPEN_BRACKETS = {"(": ")", "[": "]"}
_CLOSE_BRACKETS = {")": "(", "]": "["}
# Từ viết tắt không kết thúc câu: học hàm/học vị, chức danh, địa danh, cơ quan, tham
# chiếu thông dụng trong kho tài liệu trường (so khớp không phân biệt hoa thường).
# ``hcm`` không nằm ở đây: ``TP.HCM`` được nhận nhờ ``TP`` đứng trước, nên dấu chấm
# cuối ``TP.HCM.`` vẫn kết thúc câu.
_ABBREVIATIONS = frozenset(
    {
        "gs", "pgs", "ts", "ths", "bs", "ks", "cn", "ds", "dr", "mr", "ms", "prof",
        "tp", "tt", "qđ", "nđ", "ttg", "hv", "đh", "bgdđt", "btc", "ubnd", "hđnd",
        "xhcn", "ktx", "clb", "bm", "stt", "no", "fig", "tr", "vd", "v",
    }
)
# Nhãn số thứ tự / số La Mã ở đầu dòng hoặc đầu mục (``1.``, ``2.1.``, ``II.``).
_NUMBER_LABEL = re.compile(r"^\d{1,3}(?:\.\d{1,3})*$")
# Mã chuẩn đầu ra (``LO1.``, ``PI1.1.``, ``CLO1.``, ``PLO1.``): chữ + số, không kết
# thúc câu ở bất kỳ đâu trên dòng.
_CODE_LABEL = re.compile(r"^[A-Za-z]{2,5}\d{1,3}(?:\.\d{1,3})*$")
_UPPER_ROMAN = re.compile(r"^[IVXLC]{1,6}$")
_LOWER_ROMAN = re.compile(r"^(?:i|ii|iii|iv|v|vi|vii|viii|ix|x)$")
# Nhãn Điểm/mục con hợp lệ: "a) ", "a. ", "đ) ", "i – ", "+) " (công cụ kiểm định dùng lại).
POINT_LABEL = re.compile(
    r"^(?:[a-zđ][).]|(?:i|ii|iii|iv|v|vi|vii|viii|ix|x)\s*[).–—-]|[+*-]\))\s"
)
# Thứ tự ưu tiên khi phải hạ cấp cắt một câu/dòng vượt ngân sách.
_CLAUSE_BREAKS = ("; ", ": ", ", ")
# Ký tự Markdown nhấn mạnh quanh một từ (``**PGS.``, ``_TS._``).
_EMPHASIS = "*_"
# Cụm dấu chấm dẫn của biểu mẫu ("Tên em là:……"); dòng có nhiều cụm là ô trống.
_LEADER_RUNS = re.compile(r"(?:\.{4,}|…{2,})")
# Đoạn dài hơn ngưỡng này được tách tiếp thành câu/dòng khi cần mượn phần tử.
_ELEMENT_PARAGRAPH_LIMIT = 240

# Children/parents shorter than this merge into their neighbour inside the same
# section whenever the size budget allows (RAG-06 default, configurable).
DEFAULT_MIN_CHILD_CHARS = 120


@dataclass(frozen=True)
class Chunk:
    text: str
    index: int
    heading: str = ""
    heading_level: int | None = None
    section_path: str = ""
    # Điều/Khoản/Điểm theo cấu trúc (RAG-22); Khoản/Điểm rỗng khi không thuộc Điều.
    legal_article: str | None = None
    legal_clauses: tuple[str, ...] = ()
    legal_points: tuple[str, ...] = ()


@dataclass(frozen=True)
class Section:
    text: str
    heading: str = ""
    heading_level: int | None = None
    section_path: str = ""


@dataclass(frozen=True)
class ParentChildChunk:
    """A small searchable child paired with its larger generation parent."""

    text: str
    index: int
    parent_text: str
    parent_index: int
    child_index: int
    heading: str = ""
    heading_level: int | None = None
    section_path: str = ""
    legal_article: str | None = None
    legal_clauses: tuple[str, ...] = ()
    legal_points: tuple[str, ...] = ()


@dataclass(frozen=True)
class FixedChunk:
    """A fixed-size window of the raw text; ``text == raw[start:end]`` exactly."""

    text: str
    index: int
    start: int
    end: int


def split_fixed(text: str, chunk_size: int, chunk_overlap: int) -> list[FixedChunk]:
    """Cut raw text into fixed-size character windows, ignoring document structure.

    Baseline strategy (``chunk_strategy = fixed``): windows of at most ``chunk_size``
    characters ending at the last whitespace inside the window (hard cut when there is
    none), consecutive windows overlapping by at most ``chunk_overlap`` characters.
    Leading/trailing whitespace is dropped by moving the bounds, never by stripping,
    so every chunk is an exact slice of ``text``.
    """
    size = max(1, chunk_size)
    # Overlap beyond half a window would barely advance; the cap also guarantees progress.
    overlap = max(0, min(chunk_overlap, size // 2))
    length = len(text)
    chunks: list[FixedChunk] = []
    start = 0
    while start < length:
        while start < length and text[start].isspace():
            start += 1
        if start >= length:
            break
        end = min(start + size, length)
        if end < length and not text[end].isspace():
            cut = max(text.rfind(" ", start, end), text.rfind("\n", start, end), text.rfind("\t", start, end))
            if cut > start:
                end = cut
        stop = end
        while stop > start and text[stop - 1].isspace():
            stop -= 1
        chunks.append(FixedChunk(text=text[start:stop], index=len(chunks), start=start, end=stop))
        if end >= length:
            break
        next_start = max(end - overlap, start + 1)
        if next_start < end and not text[next_start - 1].isspace():
            # Start the overlap at a word boundary when one exists inside it.
            boundary = next((i + 1 for i in range(next_start, end) if text[i].isspace()), None)
            if boundary is not None:
                next_start = boundary
        start = next_start
    return chunks


def compose_search_text(document_title: str, section_path: str, text: str) -> str:
    """Build the searchable text: context header (title > section path) + body.

    Embedding and BM25 run on this field so every chunk carries its document and
    section context (e.g. "BHYT" for an insurance clause that never spells it out);
    the plain ``text`` stays what users see and what feeds the prompt. The
    pipeline passes ``table_search_body(chunk.text, …)`` as body so table rows
    are searchable as "Column: value" lines.
    """
    header = " > ".join(part for part in (document_title.strip(), section_path.strip()) if part)
    if not header:
        return text
    return f"{header}\n{text}"


def split_text(
    text: str,
    chunk_size: int,
    chunk_overlap: int,
    min_chunk_len: int = 0,
) -> list[Chunk]:
    """Split raw text into sized chunks while preserving markdown section structure."""
    cleaned = clean_text(text)
    if not cleaned:
        return []

    chunks: list[Chunk] = []
    for section in _split_markdown_sections(cleaned):
        chunks.extend(
            _split_section(
                section,
                chunk_size,
                chunk_overlap,
                start_index=len(chunks),
                min_chunk_len=min_chunk_len,
            )
        )

    return chunks


def split_parent_child(
    text: str,
    parent_size: int,
    parent_overlap: int,
    child_size: int,
    child_overlap: int,
    min_child_size: int | None = None,
) -> list[ParentChildChunk]:
    """Create searchable child chunks while retaining larger parent context.

    Parents never cross a heading boundary: one parent = one Điều/mục section, and
    an oversized section becomes several parents, each grouping consecutive
    Khoản/paragraphs (RAG-06). Children split within their parent at clause/
    paragraph boundaries; undersized pieces merge into their neighbour.
    """
    min_child = DEFAULT_MIN_CHILD_CHARS if min_child_size is None else min_child_size
    min_child = max(0, min(min_child, child_size))

    cleaned = clean_text(text)
    if not cleaned:
        return []

    output: list[ParentChildChunk] = []
    parent_counter = 0
    for section in _split_markdown_sections(cleaned):
        heading_line, body = _separate_heading(section)
        if not body:
            continue

        heading_context = f"{heading_line}\n\n" if heading_line else ""
        parent_budget = parent_size - len(heading_context)
        if parent_budget <= 0:
            heading_context = ""
            parent_budget = parent_size

        parent_min = min(min_child, parent_budget)
        parent_bodies = _split_body_pieces(body, parent_budget, parent_overlap, min_len=parent_min)
        # Khoản đang mở chạy qua mọi child của section, kể cả khi section có nhiều parent.
        open_clause: str | None = None
        for parent_body in parent_bodies:
            parent_text = f"{heading_context}{parent_body}"
            child_budget = child_size - len(heading_context)
            child_context = heading_context if child_budget > 0 else ""
            if child_budget <= 0:
                child_budget = child_size

            child_bodies = _split_body_pieces(parent_body, child_budget, child_overlap, min_len=min_child)
            if not child_bodies:
                child_bodies = [parent_body]

            for child_index, child_body in enumerate(child_bodies):
                child_text = f"{child_context}{child_body}"
                units = extract_legal_units(section.heading, section.section_path, child_text, open_clause)
                open_clause = units.last_clause
                output.append(
                    ParentChildChunk(
                        text=child_text,
                        index=len(output),
                        parent_text=parent_text,
                        parent_index=parent_counter,
                        child_index=child_index,
                        heading=section.heading,
                        heading_level=section.heading_level,
                        section_path=section.section_path,
                        legal_article=units.article,
                        legal_clauses=tuple(units.clauses),
                        legal_points=tuple(units.points),
                    )
                )
            parent_counter += 1

    return output


def _split_markdown_sections(text: str) -> list[Section]:
    """Split markdown text into sections at heading boundaries and track heading hierarchy."""
    sections: list[Section] = []
    current_lines: list[str] = []
    current_heading = ""
    current_level: int | None = None
    current_path = ""
    heading_stack: list[tuple[int, str]] = []

    for line in text.splitlines():
        heading = _parse_heading(line)
        if heading:
            if current_lines:
                sections.append(
                    Section(
                        text=_trim_block("\n".join(current_lines)),
                        heading=current_heading,
                        heading_level=current_level,
                        section_path=current_path,
                    )
                )

            level, title = heading
            heading_stack = [(item_level, item_title) for item_level, item_title in heading_stack if item_level < level]
            heading_stack.append((level, title))
            current_heading = title
            current_level = level
            current_path = " > ".join(item_title for _, item_title in heading_stack)
            current_lines = [line]
            continue

        current_lines.append(line)

    if current_lines:
        sections.append(
            Section(
                text=_trim_block("\n".join(current_lines)),
                heading=current_heading,
                heading_level=current_level,
                section_path=current_path,
            )
        )

    return [section for section in sections if section.text]


def _split_body_pieces(
    body: str,
    chunk_size: int,
    chunk_overlap: int,
    min_len: int = 0,
) -> list[str]:
    """Split a heading-less body into size-bounded pieces at block boundaries.

    Cân bằng mảnh ngắn chạy trước, gối đầu chạy sau cùng: mảnh đuôi đã được gộp lại
    sẽ không còn mang phần gối đầu trùng lặp với mảnh trước.
    """
    if not body.strip():
        return []

    blocks = _split_blocks(body)
    if not blocks:
        return []

    compact = "\n\n".join(blocks)
    if len(compact) <= chunk_size:
        return [compact]

    pieces: list[str] = []
    owners: list[int] = []
    current = ""
    current_owner = -1
    intro_threshold = min(200, max(1, chunk_size // 3))

    for block_index, block in enumerate(blocks):
        if _is_markdown_table(block) or _is_html_table(block):
            table_budget = chunk_size
            prefix = ""
            prefix_owner = current_owner
            if current and not _is_markdown_table(current) and not _is_html_table(current):
                if len(current) <= intro_threshold:
                    prefix = current
                    table_budget = chunk_size - len(prefix) - (2 if prefix else 0)
                    current = ""
                else:
                    pieces.append(current)
                    owners.append(current_owner)
                    current = ""

            if table_budget <= 0:
                table_budget = chunk_size
                if prefix:
                    pieces.append(prefix)
                    owners.append(prefix_owner)
                    prefix = ""

            if len(block) > table_budget:
                table_pieces = _split_oversized_table_block(block, table_budget, chunk_overlap)
                if prefix and table_pieces:
                    table_pieces[0] = f"{prefix}\n\n{table_pieces[0]}".strip()
                elif prefix:
                    pieces.append(prefix)
                    owners.append(prefix_owner)
                pieces.extend(table_pieces)
                owners.extend([block_index] * len(table_pieces))
            else:
                merged = f"{prefix}\n\n{block}".strip() if prefix else block
                if len(merged) <= chunk_size:
                    pieces.append(merged)
                    owners.append(prefix_owner if prefix else block_index)
                else:
                    if prefix:
                        pieces.append(prefix)
                        owners.append(prefix_owner)
                    pieces.append(block)
                    owners.append(block_index)
            continue

        if len(block) > chunk_size:
            if current:
                pieces.append(current)
                owners.append(current_owner)
                current = ""
            block_pieces = _split_long_block(block, chunk_size, chunk_overlap)
            pieces.extend(block_pieces)
            owners.extend([block_index] * len(block_pieces))
            continue

        candidate = f"{current}\n\n{block}".strip() if current else block
        if len(candidate) <= chunk_size:
            current = candidate
            if current_owner < 0:
                current_owner = block_index
            continue

        if current:
            pieces.append(current)
            owners.append(current_owner)
        current = block
        current_owner = block_index
    if current:
        pieces.append(current)
        owners.append(current_owner)

    kept = [(piece, owner) for piece, owner in zip(pieces, owners) if piece.strip()]
    pieces = [piece for piece, _owner in kept]
    owners = [owner for _piece, owner in kept]
    if min_len > 0:
        pieces, owners = _merge_short_pieces(pieces, chunk_size, min_len, body, owners)
    return _apply_text_overlap(pieces, chunk_size, chunk_overlap, body, owners)


def _merge_short_pieces(
    pieces: list[str],
    limit: int,
    min_len: int,
    source: str = "",
    owners: list[int] | None = None,
) -> tuple[list[str], list[int]]:
    """Fold pieces shorter than ``min_len`` into their neighbour, same section.

    A leading fragment (e.g. a heading line the extractor left unmarked) first tries
    to pull the head of the next piece into itself; a trailing fragment tries to join
    the previous piece outright, else trailing blocks/sentences migrate backwards
    until the tail reaches ``min_len``. Pieces therefore stay within ``limit`` and a
    piece ends up under ``min_len`` only when the whole body was that short.

    Mọi chỗ ghép đều dùng dấu nối **gốc** trong ``source`` (``" "`` giữa hai câu cùng
    dòng, ``\\n`` giữa hai dòng, ``\\n\\n`` qua dòng trống) để không làm phẳng danh sách.
    ``owners`` cho biết mỗi mảnh đến từ khối nào (chỉ số block trong thân) để bước gối
    đầu sau đó không vượt ranh giới khối.
    """
    if owners is None:
        owners = [-1] * len(pieces)
    if min_len <= 0 or len(pieces) <= 1:
        return pieces, owners

    pieces, owners = _balance_leading_short(pieces, limit, min_len, source, owners)
    joiners = _piece_joiners(source, pieces)
    # Mỗi mục giữ dấu nối gốc của mảnh đầu tiên trong nó, để vòng gộp đuôi dùng lại.
    merged: list[tuple[str, str, int]] = [(pieces[0], "", owners[0])]
    for index in range(1, len(pieces)):
        piece, joiner, owner = pieces[index], joiners[index], owners[index]
        prev = merged[-1][0]
        if len(prev) >= min_len:
            merged.append((piece, joiner, owner))
        elif len(prev) + len(joiner) + len(piece) <= limit:
            merged[-1] = (f"{prev}{joiner}{piece}", merged[-1][1], merged[-1][2])
        elif _is_markdown_table(piece) or _is_html_table(piece):
            # Tables legitimately exceed the soft budget; their leading note
            # (e.g. "Chi tiết xem tại …") folds into the first table piece.
            merged[-1] = (f"{prev}{joiner}{piece}", merged[-1][1], merged[-1][2])
        else:
            moved = _steal_leading_units(prev, piece, limit, min_len, joiner)
            if moved is None:
                merged.append((piece, joiner, owner))
            else:
                merged[-1] = (moved[0], merged[-1][1], merged[-1][2])
                merged.append((moved[1], joiner, owner))

    guard = 0
    while len(merged) >= 2 and len(merged[-1][0]) < min_len and guard < 100:
        guard += 1
        prev, last = merged[-2][0], merged[-1][0]
        joiner = merged[-1][1]
        if len(prev) + len(joiner) + len(last) <= limit:
            merged[-2:] = [(f"{prev}{joiner}{last}", merged[-2][1], merged[-2][2])]
            break
        if _is_short_table_tail(last):
            # Mảnh bảng cuối ít hơn 3 hàng dữ liệu: gộp vào mảnh trước khi vừa
            # hard limit (AC-04), thay vì để lại child cụt.
            _, hard_limit = _table_split_limits(limit)
            if len(prev) + len(joiner) + len(last) <= hard_limit:
                merged[-2:] = [(f"{prev}{joiner}{last}", merged[-2][1], merged[-2][2])]
                break
        if (_is_markdown_table(prev) or _is_html_table(prev)) and not (
            _is_markdown_table(last) or _is_html_table(last)
        ):
            # Keep a short trailing note attached to its table instead of
            # emitting a near-empty chunk.
            merged[-2:] = [(f"{prev}{joiner}{last}", merged[-2][1], merged[-2][2])]
            break
        moved = _steal_trailing_unit(prev, last, limit, min_len, joiner)
        if moved is None:
            break
        merged[-2:] = [
            (moved[0], merged[-2][1], merged[-2][2]),
            (moved[1], merged[-1][1], merged[-1][2]),
        ]

    kept = [(piece, owner) for piece, _joiner, owner in merged if piece.strip()]
    return [piece for piece, _owner in kept], [owner for _piece, owner in kept]


def _piece_joiners(source: str, pieces: list[str]) -> list[str]:
    """Dấu nối gốc đứng ngay trước mỗi mảnh trong ``source`` (phần tử đầu là ``""``)."""
    joiners: list[str] = []
    cursor = 0
    for index, piece in enumerate(pieces):
        position = _locate_piece(source, piece, cursor)
        joiners.append("" if index == 0 else _joiner_before(source, position))
        if position >= 0:
            cursor = position + max(1, len(piece.split("\n", 1)[0]))
    return joiners


def _balance_leading_short(
    pieces: list[str],
    limit: int,
    min_len: int,
    source: str = "",
    owners: list[int] | None = None,
) -> tuple[list[str], list[int]]:
    """Kéo phần đầu mảnh kế tiếp vào mảnh đầu tiên khi nó ngắn hơn ``min_len``.

    Mảnh đầu thường là dòng tiêu đề mà bản trích xuất để quên dấu ``#``; nếu không
    gộp, nó đứng riêng thành một đoạn cụt dưới ngưỡng tối thiểu.
    """
    if owners is None:
        owners = [-1] * len(pieces)
    if len(pieces) < 2 or len(pieces[0]) >= min_len:
        return pieces, owners
    joiner = _piece_joiners(source, pieces[:2])[1]
    moved = _steal_leading_units(pieces[0], pieces[1], limit, min_len, joiner)
    if moved is None:
        return pieces, owners
    head, rest = moved
    if rest.strip():
        return [head, rest, *pieces[2:]], [owners[0], owners[1], *owners[2:]]
    return [head, *pieces[2:]], [owners[0], *owners[2:]]


def _is_short_table_tail(text: str) -> bool:
    """Mảnh bảng cuối có ít hơn 3 hàng dữ liệu (kể cả chỉ còn header)."""
    if _is_markdown_table(text):
        lines = [line for line in text.splitlines() if line.strip()]
        return len(lines[2:]) < 3
    if _is_html_table(text):
        return len(_split_html_table_parts(text).body_rows) < 3
    return False


def _steal_trailing_unit(
    prev: str, last: str, limit: int, min_len: int, joiner: str = "\n\n"
) -> tuple[str, str] | None:
    """Move the last block/sentence of ``prev`` to the front of ``last``.

    Refuses to shrink ``prev`` below ``min_len`` — rebalancing must not push the
    shortness problem onto the previous piece. ``joiner`` is the original separator
    between the two pieces in the source.
    """
    units, _default_joiner = _piece_elements(prev)
    if len(units) < 2:
        return None

    unit = units.pop()
    new_prev = _trim_tail(_render(units))
    new_last = f"{unit.text}{joiner}{last}"
    if not new_prev.strip() or len(new_prev) < min_len or len(new_last) > limit:
        return None
    return new_prev, new_last


def _steal_leading_units(
    prev: str, piece: str, limit: int, min_len: int, joiner: str = "\n\n"
) -> tuple[str, str] | None:
    """Move leading blocks/sentences of ``piece`` back into ``prev`` until it reaches ``min_len``.

    ``joiner`` is the original separator between ``prev`` and ``piece`` in the source.
    """
    if _is_markdown_table(piece) or _is_html_table(piece):
        return None
    units, _default_joiner = _piece_elements(piece)
    if len(units) < 2:
        return None

    new_prev = prev
    moved = 0
    while len(new_prev) < min_len and moved < len(units) - 1:
        element = units[moved]
        # Phần tử đầu nối với ``prev`` bằng dấu nối gốc giữa hai mảnh; các phần tử
        # sau nối theo dấu nối gốc của chính chúng trong ``piece``.
        gap = joiner if moved == 0 else (element.joiner or "\n")
        candidate = f"{new_prev}{gap}{element.text}"
        if len(candidate) > limit:
            break
        new_prev = candidate
        moved += 1

    if not moved:
        return None
    return new_prev, _trim_tail(_render(units[moved:]))


def _trim_tail(text: str) -> str:
    """Bỏ khoảng trắng/dòng trống ở cuối, giữ nguyên thụt lề đầu dòng."""
    return text.rstrip()


@dataclass(frozen=True)
class _Element:
    """Một phần tử chia đoạn: dòng hoặc câu cùng dòng, kèm dấu nối gốc.

    ``joiner`` là dấu nối đứng trước phần tử khi ghép với phần tử liền trước trong
    cùng khối: ``"\\n"`` giữa hai dòng, ``" "`` giữa hai câu của cùng một dòng.
    ``cut`` đánh dấu mảnh cắt dở của một câu/dòng siêu dài (không dùng làm gối đầu).
    """

    text: str
    joiner: str = ""
    cut: bool = False


def _render(elements: list[_Element]) -> str:
    """Ghép phần tử thành văn bản, dùng đúng dấu nối gốc giữa các phần tử."""
    parts: list[str] = []
    for position, element in enumerate(elements):
        if position:
            parts.append(element.joiner or "\n")
        parts.append(element.text)
    return "".join(parts)


def _line_elements(text: str) -> list[_Element]:
    """Phần tử theo dòng: giữ thụt lề đầu dòng, chỉ bỏ khoảng trắng thừa ở cuối dòng."""
    elements: list[_Element] = []
    for line in text.split("\n"):
        if not line.strip():
            continue
        elements.append(_Element(text=line.rstrip(), joiner="\n" if elements else ""))
    return elements


def _is_form_line(line: str) -> bool:
    """Dòng ô trống biểu mẫu: từ hai cụm dấu chấm dẫn trở lên (``Tên:…… Sinh ngày:……``).

    Hàng bảng không tính: bảng có luật chia riêng và không được kéo dài quá ngân sách.
    """
    if line.lstrip().startswith("|"):
        return False
    return len(_LEADER_RUNS.findall(line)) > 1


def _sentence_elements(line: str, joiner: str) -> list[_Element]:
    """Tách một dòng thành các câu hoàn chỉnh; các câu cùng dòng nối bằng dấu cách."""
    if _is_form_line(line):
        return [_Element(text=line.rstrip(), joiner=joiner)]
    sentences = _split_sentences_on_line(line)
    if len(sentences) <= 1:
        return [_Element(text=line.rstrip(), joiner=joiner)]
    indent = line[: len(line) - len(line.lstrip())]
    return [
        _Element(
            text=f"{indent}{sentence}" if index == 0 else sentence,
            joiner=joiner if index == 0 else " ",
        )
        for index, sentence in enumerate(sentences)
    ]


def _block_elements(text: str, limit: int) -> list[_Element]:
    """Phần tử của một khối: mỗi dòng một phần tử; chỉ dòng vượt ngân sách mới tách câu."""
    elements: list[_Element] = []
    for element in _line_elements(text):
        if len(element.text) > limit and not _is_form_line(element.text):
            elements.extend(_sentence_elements(element.text, element.joiner))
        else:
            elements.append(element)
    return elements


def _piece_elements(text: str) -> tuple[list[_Element], str]:
    """Phần tử có thể mượn của một mảnh, kèm dấu nối mặc định giữa hai mảnh.

    Mảnh tách theo đoạn (dòng trống) thì dấu nối mặc định là ``\\n\\n``, theo dòng là
    ``\\n``, theo câu cùng dòng là dấu cách. Mảnh chứa bảng chỉ di chuyển nguyên khối:
    cân bằng độ dài không được xé hàng bảng.
    """
    if _is_markdown_table(text) or _is_html_table(text):
        return [_Element(text=text)], "\n\n"
    blocks = [block.strip() for block in _PARAGRAPH_SPLIT.split(text) if block.strip()]
    if any(_is_markdown_table(block) or _is_html_table(block) for block in blocks):
        return [_Element(text=text)], "\n\n"
    if len(blocks) > 1:
        # Đoạn cách dòng trống: giữ nguyên thụt lề đầu mỗi đoạn (chỉ bỏ dòng trống).
        # Đoạn nào tự nó vẫn quá dài thì tách tiếp thành câu/dòng để mảnh ngắn còn mượn được.
        elements: list[_Element] = []
        for index, block in enumerate(_paragraph_texts(text)):
            joiner = "\n\n" if index else ""
            if len(block) <= _ELEMENT_PARAGRAPH_LIMIT:
                elements.append(_Element(text=block, joiner=joiner))
                continue
            nested = _sentence_lines(block, joiner)
            elements.extend(nested)
        return elements, "\n\n"
    return _sentence_lines(text, ""), "\n"


def _sentence_lines(text: str, first_joiner: str) -> list[_Element]:
    """Phần tử câu/dòng của một khối, dấu nối của phần tử đầu là ``first_joiner``."""
    elements: list[_Element] = []
    for element in _line_elements(text):
        elements.extend(_sentence_elements(element.text, element.joiner))
    if elements and first_joiner:
        elements[0] = _Element(text=elements[0].text, joiner=first_joiner)
    return elements


def _paragraph_texts(text: str) -> list[str]:
    """Các đoạn cách nhau bằng dòng trống, giữ nguyên thụt lề và bỏ dòng trống hai đầu."""
    return [_trim_block(block) for block in _PARAGRAPH_SPLIT.split(text) if block.strip()]


def _pack_elements(
    elements: list[_Element], limit: int, reserve: int = 0
) -> list[list[_Element]]:
    """Đóng gói phần tử vào các mảnh <= ``limit``, cộng đúng dấu nối giữa chúng.

    ``reserve`` chừa chỗ cho phần gối đầu sẽ ghép vào đầu mỗi mảnh (trừ mảnh đầu),
    nên mảnh sau khi có gối đầu vẫn không vượt ``limit``. Phần tử tự nó dài hơn
    ``limit`` mới bị cắt nhỏ; phần tử chỉ vượt ngân sách còn lại thì đứng riêng một
    mảnh (vẫn <= ``limit``) thay vì bị xé thành câu.
    """
    pieces: list[list[_Element]] = []
    current: list[_Element] = []
    current_len = 0
    budget = max(1, limit)
    for element in elements:
        if len(element.text) > limit:
            # Phần tử siêu dài: chỉ ghép phần đứng trước vào mảnh đầu khi còn đủ chỗ
            # cho một mảnh tử tế; nếu không thì tách phần tử với ngân sách đầy đủ để
            # mảnh đầu không bị cụt dưới ngưỡng tối thiểu.
            joiner = element.joiner or "\n"
            room = limit - current_len - (len(joiner) if current else 0)
            carried = bool(current) and room >= limit // 2
            if current and not carried:
                pieces.append(current)
                current, current_len = [], 0
                room = limit
            fragments = _split_oversized_text(element.text, max(1, room))
            if carried and fragments:
                first = fragments.pop(0)
                current.append(_Element(text=first, joiner=joiner))
                pieces.append(current)
                current, current_len = [], 0
            for fragment in fragments:
                pieces.append([_Element(text=fragment, cut=True)])
            budget = max(1, limit - reserve)
            continue

        addition = len(element.text) + (len(element.joiner or "\n") if current else 0)
        if current and current_len + addition > budget:
            pieces.append(current)
            current = [element]
            current_len = len(element.text)
            budget = max(1, limit - reserve)
        else:
            current.append(element)
            current_len += addition
    if current:
        pieces.append(current)
    return pieces


def _split_oversized_text(text: str, limit: int) -> list[str]:
    """Cắt một câu/dòng dài hơn ngân sách, không cắt ngang từ khi còn lựa chọn."""
    fragments: list[str] = []
    rest = text.strip()
    while len(rest) > limit:
        cut = _clause_cut(rest, limit)
        fragment = rest[:cut].strip()
        if fragment:
            fragments.append(fragment)
        rest = rest[cut:].lstrip()
    rest = rest.strip()
    if rest:
        fragments.append(rest)
    return fragments


def _clause_cut(text: str, limit: int) -> int:
    """Vị trí cắt gần giới hạn nhất khi một câu/dòng vượt ngân sách.

    Ưu tiên điểm ngắt mệnh đề **gần giới hạn nhất** (``;``, ``:``, ``,``) nằm ngoài
    ngoặc/liên kết Markdown; thứ tự ``;`` > ``:`` > ``,`` chỉ dùng để phân xử khi các
    ứng viên nằm sát nhau trong đoạn cuối của ngân sách. Không có điểm ngắt mệnh đề
    thì lùi về khoảng trắng (ngoài ngoặc trước, rồi bất kỳ), cuối cùng mới cắt cứng.
    """
    window = text[:limit]
    depth = _bracket_depth(window)
    position = _best_clause_break(window, depth, limit)
    if position > 0:
        return position
    position = _rfind_outside(window, " ", depth)
    if position > 0:
        return position
    position = window.rfind(" ", 1)
    if position > 0:
        return position
    return limit


def _best_clause_break(text: str, depth: list[int], limit: int) -> int:
    """Điểm ngắt mệnh đề gần cuối cửa sổ nhất, ưu tiên ``;`` rồi ``:`` rồi ``,`` khi sát nhau."""
    # Ngưỡng "sát nhau": 25% cuối của ngân sách. Trong khoảng này thứ tự ưu tiên quyết
    # định; ngoài khoảng, điểm nào gần giới hạn hơn thì thắng.
    near = max(1, limit // 4)
    best = -1
    for marker in _CLAUSE_BREAKS:
        position = _rfind_outside(text, marker, depth)
        if position <= 0:
            continue
        if best < 0 or position + len(marker) > best + len(_marker_at(text, best)):
            best = position
    if best < 0:
        return -1
    best_end = best + len(_marker_at(text, best))
    # Trong đoạn cuối của ngân sách, thứ tự ưu tiên ``;`` > ``:`` > ``,`` thắng.
    for marker in _CLAUSE_BREAKS:
        position = _rfind_outside(text, marker, depth)
        if position <= 0:
            continue
        if position + len(marker) >= limit - near and position + len(marker) >= best_end - near:
            return position + len(marker)
    return best_end


def _marker_at(text: str, position: int) -> str:
    """Dấu ngắt mệnh đề (kèm khoảng trắng) bắt đầu tại ``position``, hoặc ``""``."""
    for marker in _CLAUSE_BREAKS:
        if text.startswith(marker, position):
            return marker
    return ""


def _rfind_outside(text: str, marker: str, depth: list[int]) -> int:
    """Vị trí cuối cùng của ``marker`` trong ``text`` mà không nằm trong ngoặc đang mở."""
    position = text.rfind(marker, 1)
    while position > 0 and depth[position]:
        position = text.rfind(marker, 1, position)
    return position


def _apply_text_overlap(
    pieces: list[str],
    limit: int,
    overlap: int,
    source: str = "",
    owners: list[int] | None = None,
) -> list[str]:
    """Ghép phần gối đầu nguyên dòng/câu của mảnh trước vào đầu mảnh sau.

    Gối đầu chỉ áp giữa hai mảnh liên tiếp **trong cùng một khối dài** (``owners``
    bằng nhau): không vượt ranh giới đoạn, Khoản hay parent. Mảnh bảng không nhận
    gối đầu vì hàng bảng chỉ đi cùng header của chính nó.

    Dấu nối giữa phần gối đầu và mảnh hiện tại là dấu nối **gốc** trong ``source``:
    ``" "`` khi hai câu cùng một dòng, ``"\\n"``/``"\\n\\n"`` khi qua dòng/đoạn mới.
    """
    if owners is None:
        owners = list(range(len(pieces)))
    if overlap <= 0 or len(pieces) < 2:
        return pieces

    output = [pieces[0]]
    cursor = 0
    for index in range(1, len(pieces)):
        piece, prev = pieces[index], pieces[index - 1]
        position = _locate_piece(source, piece, cursor)
        joiner = _joiner_before(source, position)
        if position >= 0:
            cursor = position + 1
        if (
            owners[index] != owners[index - 1]
            or _is_markdown_table(piece)
            or _is_html_table(piece)
        ):
            output.append(piece)
            continue
        tail = _overlap_tail(prev, piece, limit, overlap, joiner)
        output.append(f"{tail}{joiner}{piece}" if tail else piece)
    return output


def _locate_piece(source: str, piece: str, cursor: int) -> int:
    """Vị trí dòng đầu của ``piece`` trong ``source``, tìm từ ``cursor``; -1 nếu không thấy."""
    if not source or not piece.strip():
        return -1
    first_line = piece.split("\n", 1)[0]
    for candidate in (first_line, first_line.strip()):
        if candidate:
            position = source.find(candidate, cursor)
            if position >= 0:
                return position
    return -1


def _joiner_before(source: str, position: int) -> str:
    """Dấu nối gốc đứng ngay trước vị trí ``position`` trong ``source``."""
    if position <= 0:
        return "\n"
    if source[position - 1] != "\n":
        return " "
    return "\n\n" if position >= 2 and source[position - 2] == "\n" else "\n"


def _overlap_tail(prev: str, piece: str, limit: int, overlap: int, joiner: str) -> str:
    """Đuôi nguyên dòng/câu của ``prev`` vừa ngân sách gối đầu và vừa chỗ trống trong ``piece``.

    Ngân sách kích thước tính cả ``joiner`` sẽ đứng giữa phần gối đầu và ``piece``.
    """
    elements, _default_joiner = _piece_elements(prev)
    if not elements or elements[-1].cut:
        return ""
    tail: list[_Element] = []
    for element in reversed(elements):
        if element.cut:
            break
        candidate = [element, *tail]
        rendered = _render(candidate)
        if len(rendered) > overlap:
            break
        if len(f"{rendered}{joiner}{piece}") > limit:
            break
        if _starts_with_element(piece, rendered):
            # Đuôi đã mở đầu mảnh hiện tại: ghép nữa sẽ lặp trong cùng một đoạn.
            break
        tail = candidate
    # ``_render`` dùng dấu nối gốc giữa các phần tử trong đuôi (dấu cách giữa hai câu
    # cùng dòng, xuống dòng giữa hai dòng); dấu nối tới ``piece`` do ``joiner`` lo.
    return _render(tail) if tail else ""


def _starts_with_element(piece: str, tail: str) -> bool:
    """True khi ``piece`` bắt đầu bằng ``tail`` (bỏ qua khác biệt thụt lề đầu mỗi dòng)."""
    lines = piece.split("\n")
    tail_lines = tail.split("\n")
    if len(tail_lines) > len(lines):
        return False
    return all(
        lines[index].lstrip().startswith(tail_lines[index].lstrip())
        for index in range(len(tail_lines))
    )


def _split_sentences_on_line(line: str) -> list[str]:
    """Tách một dòng thành các câu, giữ dấu kết câu.

    Dấu ``.``/``;``/``!``/``?`` theo sau khoảng trắng chỉ là ranh giới câu khi không
    nằm trong ngoặc/liên kết Markdown đang mở và không phải dấu của từ viết tắt,
    nhãn số thứ tự hay mã chuẩn đầu ra. ``;`` luôn là ranh giới hợp lệ (mệnh đề sau
    dấu chấm phẩy là một câu mới, kể cả khi bản trích xuất viết thường chữ đầu).
    """
    sentences: list[str] = []
    start = 0
    for index in _sentence_breaks(line):
        sentence = line[start : index + 1].strip()
        if sentence:
            sentences.append(sentence)
        start = index + 1

    tail = line[start:].strip()
    if tail:
        sentences.append(tail)
    return _merge_lowercase_continuations(sentences)


def _sentence_breaks(line: str) -> list[int]:
    """Vị trí các dấu kết câu thật sự trên dòng, theo thứ tự."""
    breaks: list[int] = []
    depth = _bracket_depth(line)
    for index, char in enumerate(line):
        if char not in _TERMINATORS or depth[index]:
            continue
        if index + 1 >= len(line) or not line[index + 1].isspace():
            continue
        if char == "." and not _dot_ends_sentence(line, index):
            continue
        breaks.append(index)
    return breaks


def _bracket_depth(text: str) -> list[int]:
    """Độ sâu ngoặc/liên kết Markdown tại từng vị trí (0 = ngoài mọi cặp đang mở)."""
    depth: list[int] = []
    stack: list[str] = []
    for char in text:
        depth.append(len(stack))
        if char in _OPEN_BRACKETS:
            stack.append(char)
        elif char in _CLOSE_BRACKETS and stack and stack[-1] == _CLOSE_BRACKETS[char]:
            stack.pop()
    return depth


def _merge_lowercase_continuations(sentences: list[str]) -> list[str]:
    """Gộp mảnh mở đầu bằng chữ thường vào câu trước khi ranh giới trước là ``.``/``!``/``?``.

    Câu tiếng Việt mở đầu bằng chữ hoa, nên chữ thường ngay sau dấu chấm thường là
    một từ viết tắt bị bỏ sót. Ranh giới sau ``;`` không bị gộp: dấu chấm phẩy tách
    mệnh đề thật, kể cả khi bản trích xuất viết thường chữ đầu mệnh đề sau.
    """
    merged: list[str] = []
    for sentence in sentences:
        if merged and _starts_lowercase_continuation(merged[-1], sentence):
            merged[-1] = f"{merged[-1]} {sentence}"
        else:
            merged.append(sentence)
    return merged


def _starts_lowercase_continuation(previous: str, sentence: str) -> bool:
    """Mảnh là phần tiếp của câu trước, không phải một câu/mục mới."""
    if not sentence or not sentence[0].islower():
        return False
    if POINT_LABEL.match(sentence):
        return False
    # ``previous`` đã được strip nên ký tự cuối là dấu kết câu vừa tách.
    return previous[-1:] in ".!?"


def _dot_ends_sentence(line: str, index: int) -> bool:
    """Dấu chấm tại ``index`` có kết thúc câu không (không phải viết tắt/nhãn số)."""
    word_start = index
    while word_start > 0 and not line[word_start - 1].isspace():
        word_start -= 1
    word = line[word_start:index].strip("\"'“”‘’()[]{}")
    # Bỏ nhấn mạnh Markdown quanh từ để nhận ``**PGS.``, ``**1.``, ``_TS._``.
    word = word.strip(_EMPHASIS)
    if not word:
        return True

    lowered = word.casefold()
    if lowered in _ABBREVIATIONS:
        return False
    parts = [part for part in lowered.split(".") if part]
    if len(parts) > 1 and all(
        part in _ABBREVIATIONS or (len(part) == 1 and part.isalpha()) for part in parts
    ):
        return False
    if len(word) == 1 and word.isalpha() and word.isupper():
        return False
    if _CODE_LABEL.match(word):
        # Mã chuẩn đầu ra không kết thúc câu ở bất kỳ đâu trên dòng.
        return False
    return not (_is_ordinal_label(word) and _at_segment_start(line, word_start))


def _is_ordinal_label(word: str) -> bool:
    """Nhãn số thứ tự, số La Mã hoặc số thập phân (``1.``, ``2.1.``, ``II.``)."""
    return bool(
        _NUMBER_LABEL.match(word)
        or _UPPER_ROMAN.match(word)
        or _LOWER_ROMAN.match(word)
    )


def _at_segment_start(line: str, word_start: int) -> bool:
    """Từ bắt đầu một dòng/mục/câu (đứng sau đầu dòng, gạch đầu dòng hoặc dấu kết câu).

    Nhấn mạnh Markdown quanh nhãn (``**1.``, ``_II._``) được bỏ qua để nhãn vẫn
    được nhận là nhãn ở đầu mục.
    """
    position = word_start
    while position > 0 and (line[position - 1].isspace() or line[position - 1] in _EMPHASIS):
        position -= 1
    if position == 0:
        return True
    previous = line[position - 1]
    if previous in ".!?;:":
        return True
    return previous in "-*+" and (position == 1 or line[position - 2].isspace())


def _split_section(
    section: Section,
    chunk_size: int,
    chunk_overlap: int,
    start_index: int,
    min_chunk_len: int = 0,
) -> list[Chunk]:
    """Split one section into chunks that respect paragraph boundaries and size limits."""
    heading_line, body = _separate_heading(section)
    if not body:
        return []

    heading_context = f"{heading_line}\n\n" if heading_line else ""
    body_chunk_size = chunk_size - len(heading_context)
    if body_chunk_size <= 0:
        heading_context = ""
        body_chunk_size = chunk_size

    pieces = _split_body_pieces(body, body_chunk_size, chunk_overlap, min_len=min_chunk_len)
    chunks: list[Chunk] = []
    open_clause: str | None = None
    for offset, piece in enumerate(pieces):
        if not piece.strip():
            continue
        text = f"{heading_context}{piece}"
        units = extract_legal_units(section.heading, section.section_path, text, open_clause)
        open_clause = units.last_clause
        chunks.append(_build_chunk(text, section, start_index + offset, units))
    return chunks


def _separate_heading(section: Section) -> tuple[str, str]:
    """Return the leading markdown heading and substantive section body separately."""
    lines = section.text.splitlines()
    if lines and _parse_heading(lines[0]):
        return lines[0].strip(), _trim_block("\n".join(lines[1:]))
    return "", _trim_block(section.text)


def _trim_block(text: str) -> str:
    """Bỏ dòng trống đầu/cuối và khoảng trắng thừa cuối dòng, giữ thụt lề đầu dòng.

    Thụt lề của dòng đầu khối mang nghĩa cấu trúc danh sách con, nên chỉ khoảng trắng
    thừa ở cuối dòng bị bỏ; dòng trống hai đầu bị cắt để nối khối bằng ``\\n\\n``.
    """
    lines = [line.rstrip() for line in text.split("\n")]
    while lines and not lines[0].strip():
        lines.pop(0)
    while lines and not lines[-1].strip():
        lines.pop()
    return "\n".join(lines)


def _split_blocks(text: str) -> list[str]:
    """Split paragraphs and keep each Markdown/HTML table as a distinct block."""
    lines = text.splitlines()
    blocks: list[str] = []
    current: list[str] = []
    index = 0

    def flush_current() -> None:
        block = _trim_block("\n".join(current))
        if block.strip() and not _is_horizontal_rule(block):
            blocks.append(block)
        current.clear()

    while index < len(lines):
        html_table = _extract_html_table(lines, index)
        if html_table is not None:
            flush_current()
            table_text, next_index = html_table
            blocks.append(table_text)
            index = next_index
            continue

        if _starts_markdown_table(lines, index):
            flush_current()
            table_lines = [lines[index].strip(), lines[index + 1].strip()]
            index += 2
            while index < len(lines):
                line = lines[index]
                if _parse_heading(line) or _HTML_TABLE_START.search(line):
                    break

                stripped = line.strip()
                last = table_lines[-1]
                last_incomplete = last.startswith("|") and not last.endswith("|")

                if last_incomplete:
                    # Absorb blank lines and text until the open row closes with "|".
                    if stripped:
                        table_lines[-1] = f"{last} {stripped}"
                    index += 1
                    continue

                if _looks_like_table_row(line):
                    table_lines.append(stripped)
                    index += 1
                    continue

                if stripped.startswith("|") and not stripped.endswith("|"):
                    table_lines.append(stripped)
                    index += 1
                    continue

                if not stripped:
                    break

                # Soft wrap inside an otherwise closed row.
                table_lines[-1] = f"{last} {stripped}"
                index += 1
            blocks.append("\n".join(table_lines))
            continue

        if not lines[index].strip():
            flush_current()
        else:
            current.append(lines[index])
        index += 1

    flush_current()
    return _merge_page_break_tables(blocks)


def _normalize_table_header(line: str) -> str:
    """Chuẩn hóa dòng header để so sánh bảng ngắt trang: gộp khoảng trắng/``<br/>``."""
    no_break = re.sub(r"<br\s*/?>", " ", line, flags=re.IGNORECASE)
    return re.sub(r"\s+", " ", no_break).strip()


def _group_continuation_rows(lines: list[str]) -> list[str] | None:
    """Gộp các dòng ``|…|`` kế tiếp thành hàng logic (chịu hàng ngắt dòng giữa chừng).

    Trả về None khi gặp dòng không thuộc cấu trúc hàng bảng.
    """
    rows: list[str] = []
    for line in lines:
        stripped = line.strip()
        if not stripped or _parse_heading(line) or _HTML_TABLE_START.search(line):
            return None
        if stripped.startswith("|"):
            rows.append(stripped)
        elif rows and not rows[-1].endswith("|"):
            rows[-1] = f"{rows[-1]} {stripped}"
        else:
            return None
    if not rows or not rows[-1].endswith("|"):
        return None
    return rows


def _merge_page_break_tables(blocks: list[str]) -> list[str]:
    """Ghép các khối bảng liền nhau bị ngắt trang thành một bảng logic.

    LlamaParse nối các trang nên một bảng dài thành nhiều khối liền nhau: lặp
    lại header, hoặc trang sau chỉ còn các dòng ``|…|`` không có dòng phân
    cách. Chỉ gộp hai khối kề nhau trong danh sách blocks (giữa chúng không có
    khối văn bản thật — dòng trống bị bỏ khi tách; dòng ``---`` có dòng trống
    quanh nó cũng bị bỏ nên hai bảng quanh ``---`` vẫn gộp khi cùng header).
    """
    if len(blocks) < 2:
        return blocks

    merged: list[str] = [blocks[0]]
    for block in blocks[1:]:
        prev = merged[-1]
        combined = _try_merge_tables(prev, block)
        if combined is None:
            merged.append(block)
        else:
            merged[-1] = combined
    return merged


def _try_merge_tables(prev: str, block: str) -> str | None:
    """Trả về khối bảng đã gộp, hoặc None khi không đủ điều kiện gộp."""
    if not _is_markdown_table(prev):
        return None
    prev_lines = [line.strip() for line in prev.splitlines() if line.strip()]
    prev_header, prev_rows = prev_lines[0], prev_lines[2:]
    column_count = len(_table_cells_safe(prev_header))

    if _is_markdown_table(block):
        lines = [line.strip() for line in block.splitlines() if line.strip()]
        if _normalize_table_header(lines[0]) != _normalize_table_header(prev_header):
            return None
        return "\n".join([*prev_lines, *lines[2:]])

    if _is_html_table(block):
        return None
    continuation = _group_continuation_rows(block.splitlines())
    if not continuation:
        return None
    if any(len(_table_cells_safe(row)) != column_count for row in continuation):
        return None
    return "\n".join([*prev_lines, *continuation])


def _is_horizontal_rule(text: str) -> bool:
    return bool(_HR_ONLY.match(text.strip()))


def _extract_html_table(lines: list[str], index: int) -> tuple[str, int] | None:
    """Return an HTML table block starting at index, or None."""
    line = lines[index]
    if not _HTML_TABLE_START.search(line):
        return None

    collected = [line]
    if _HTML_TABLE_END.search(line):
        return "\n".join(collected).strip(), index + 1

    next_index = index + 1
    while next_index < len(lines):
        collected.append(lines[next_index])
        if _HTML_TABLE_END.search(lines[next_index]):
            return "\n".join(collected).strip(), next_index + 1
        next_index += 1

    return "\n".join(collected).strip(), next_index


def _starts_markdown_table(lines: list[str], index: int) -> bool:
    """Return whether two lines form a Markdown table header and delimiter."""
    if index + 1 >= len(lines) or not _looks_like_table_row(lines[index]):
        return False
    cells = _table_cells_safe(lines[index + 1])
    return bool(cells) and all(re.fullmatch(r":?-+:?", cell.strip()) for cell in cells)


def _looks_like_table_row(line: str) -> bool:
    stripped = line.strip()
    return stripped.startswith("|") and stripped.endswith("|") and stripped.count("|") >= 2


def _table_cells(line: str) -> list[str]:
    stripped = line.strip().strip("|")
    return stripped.split("|") if stripped else []


def _table_cells_safe(line: str) -> list[str]:
    """Split a table row into cells while ignoring escaped and fenced pipes."""
    stripped = line.strip()
    if stripped.startswith("|"):
        stripped = stripped[1:]
    if stripped.endswith("|") and not stripped.endswith("\\|"):
        stripped = stripped[:-1]

    cells: list[str] = []
    current: list[str] = []
    in_backticks = False
    in_math = False
    index = 0
    while index < len(stripped):
        char = stripped[index]
        if char == "\\" and index + 1 < len(stripped):
            current.append(stripped[index : index + 2])
            index += 2
            continue
        if char == "`":
            in_backticks = not in_backticks
            current.append(char)
            index += 1
            continue
        if char == "$" and not in_backticks:
            in_math = not in_math
            current.append(char)
            index += 1
            continue
        if char == "|" and not in_backticks and not in_math:
            cells.append("".join(current))
            current = []
            index += 1
            continue
        current.append(char)
        index += 1

    cells.append("".join(current))
    return cells


def _is_markdown_table(text: str) -> bool:
    return _starts_markdown_table(text.splitlines(), 0)


def _is_html_table(text: str) -> bool:
    return bool(_HTML_TABLE_START.match(text.lstrip()))


def _split_oversized_table_block(text: str, chunk_size: int, chunk_overlap: int) -> list[str]:
    if _is_markdown_table(text):
        return _split_long_table(text, chunk_size)
    if _is_html_table(text):
        return _split_long_html_table(text, chunk_size)
    return _split_long_block(text, chunk_size, chunk_overlap)


def _table_split_limits(chunk_size: int) -> tuple[int, int]:
    """Return (soft_limit, hard_limit) for packing table rows.

    Repeated headers are useful context but should not force one-row chunks when
    child_size is only modestly larger than the header itself.
    """
    soft = max(1, chunk_size)
    hard = max(soft * 2, soft + 200)
    return soft, hard


def _should_flush_table_rows(
    current_rows: list[str],
    candidate_len: int,
    soft_limit: int,
    hard_limit: int,
    *,
    min_rows: int = 3,
) -> bool:
    """Flush when over budget, but keep packing until min_rows unless hard-capped."""
    if not current_rows:
        return False
    if candidate_len <= soft_limit:
        return False
    if len(current_rows) >= min_rows:
        return True
    return candidate_len > hard_limit


def _split_long_table(text: str, chunk_size: int) -> list[str]:
    """Split a table between rows and repeat its header in every resulting piece."""
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    if len(lines) < 2:
        return [text]

    header = lines[:2]
    rows = lines[2:]
    header_text = "\n".join(header)
    if not rows:
        return [header_text]

    soft_limit, hard_limit = _table_split_limits(chunk_size)
    pieces: list[str] = []
    current_rows: list[str] = []
    for row in rows:
        candidate = "\n".join([*header, *current_rows, row])
        if _should_flush_table_rows(current_rows, len(candidate), soft_limit, hard_limit):
            pieces.append("\n".join([*header, *current_rows]))
            current_rows = [row]
        else:
            current_rows.append(row)

    if current_rows:
        pieces.append("\n".join([*header, *current_rows]))
    return _merge_short_table_tail(pieces, header, hard_limit)


def _merge_short_table_tail(
    pieces: list[str],
    header: list[str],
    hard_limit: int,
    *,
    min_rows: int = 3,
) -> list[str]:
    """Fold a trailing undersized table fragment into the previous piece when possible."""
    if len(pieces) < 2:
        return pieces

    header_len = len(header)
    def data_rows(piece: str) -> list[str]:
        lines = [line for line in piece.splitlines() if line.strip()]
        return lines[header_len:]

    last_rows = data_rows(pieces[-1])
    if len(last_rows) >= min_rows:
        return pieces

    prev_rows = data_rows(pieces[-2])
    merged = "\n".join([*header, *prev_rows, *last_rows])
    if len(merged) > hard_limit:
        return pieces

    return [*pieces[:-2], merged]


def _split_long_html_table(text: str, chunk_size: int) -> list[str]:
    """Split an HTML table between body rows and repeat thead in every piece.

    Hỗ trợ bảng Docling/DOCX: hàng từ mọi ``<tbody>``, ``<tr>`` thiếu thẻ
    đóng, giữ ``<caption>`` trong mọi mảnh và ``<tfoot>`` ở mảnh cuối. Nếu
    không tách được hàng nào thì giữ nguyên bảng.
    """
    parts = _split_html_table_parts(text)
    rows = parts.body_rows
    if not rows:
        return [text]

    def render(body_rows: list[str]) -> str:
        rendered = [parts.open_tag]
        if parts.caption:
            rendered.append(parts.caption)
        if parts.thead:
            rendered.append(parts.thead)
        rendered.append("<tbody>")
        rendered.extend(body_rows)
        rendered.append("</tbody>")
        rendered.append("</table>")
        return "\n".join(rendered)

    soft_limit, hard_limit = _table_split_limits(chunk_size)
    pieces: list[str] = []
    piece_rows: list[list[str]] = []
    current_rows: list[str] = []
    for row in rows:
        candidate_rows = [*current_rows, row]
        if _should_flush_table_rows(
            current_rows,
            len(render(candidate_rows)),
            soft_limit,
            hard_limit,
        ):
            pieces.append(render(current_rows))
            piece_rows.append(list(current_rows))
            current_rows = [row]
        else:
            current_rows.append(row)

    if current_rows:
        pieces.append(render(current_rows))
        piece_rows.append(list(current_rows))
    if not pieces:
        return [text]

    if len(pieces) >= 2 and 0 < len(piece_rows[-1]) < 3:
        merged_rows = [*piece_rows[-2], *piece_rows[-1]]
        if len(render(merged_rows)) <= hard_limit:
            pieces[-2:] = [render(merged_rows)]
            piece_rows[-2:] = [merged_rows]

    if parts.tfoot:
        pieces[-1] = f"{pieces[-1][: -len('</table>')]}{parts.tfoot}\n</table>"
    return pieces


def count_recognized_tables(cleaned_text: str) -> int:
    """Số khối bảng Markdown/HTML mà chunker nhận diện được trong văn bản đã cleaner."""
    return sum(
        1
        for block in _split_blocks(cleaned_text)
        if _is_markdown_table(block) or _is_html_table(block)
    )


def _table_cell_text(cell: str) -> str:
    """Chuẩn hóa một ô bảng cho tìm kiếm: ``<br/>`` thành khoảng trắng, gộp khoảng trắng."""
    return re.sub(r"\s+", " ", re.sub(r"<br\s*/?>", " ", cell, flags=re.IGNORECASE)).strip()


def serialize_table_row(
    header_cells: list[str], row_cells: list[str], prev_filled: list[str]
) -> tuple[str, list[str]]:
    """Tuần tự hóa một hàng bảng thành ``"Cột A: giá trị; Cột B: giá trị"`` cho tìm kiếm.

    Các ô trống đầu hàng (gộp ô dọc, vd. ``||||ULO1.3: …``) lấy giá trị cùng cột
    của hàng ngay trên đã điền (``prev_filled``). Ô trống sau ô có giá trị đầu
    tiên được giữ trống vì thường mang nghĩa "không áp dụng" (vd. cột hình thức
    kỷ luật bỏ trống) — điền từ hàng trên sẽ gán sai dữ liệu. Ô vẫn trống thì bỏ
    cặp đó; cột không có tên chỉ ghi giá trị. Trả về dòng tuần tự hóa và các ô
    đã điền để truyền cho hàng kế tiếp trong cùng bảng; hàng toàn ô trống trả về
    ``""`` và giữ nguyên ``prev_filled``.
    """
    names = [_table_cell_text(cell) for cell in header_cells]
    values = [_table_cell_text(cell) for cell in row_cells]
    if not any(values):
        return "", list(prev_filled)

    leading_empty = next(index for index, value in enumerate(values) if value)
    filled: list[str] = []
    pairs: list[str] = []
    for column in range(max(len(names), len(values))):
        value = values[column] if column < len(values) else ""
        if not value and column < leading_empty and column < len(prev_filled):
            value = prev_filled[column]
        filled.append(value)
        if not value:
            continue
        name = names[column] if column < len(names) else ""
        pairs.append(f"{name}: {value}" if name else value)
    return "; ".join(pairs), filled


def _markdown_table_header_rows(block: str) -> tuple[str, list[str]]:
    lines = [line.strip() for line in block.splitlines() if line.strip()]
    return lines[0], lines[2:]


def table_row_search_index(cleaned_text: str) -> dict[tuple[str, str], str]:
    """Dòng tuần tự hóa của mọi hàng bảng Markdown trong tài liệu.

    Khóa là (header đã chuẩn hóa, dòng hàng). Ô trống được điền từ hàng trên
    trong cùng bảng logic của cả tài liệu (sau khi ghép bảng ngắt trang), nên
    hàng đầu của một child vẫn nhận giá trị từ hàng nằm ở child trước. Bảng
    HTML không được tuần tự hóa (ô gộp là ``rowspan``/``colspan`` chứ không phải
    ô trống).
    """
    index: dict[tuple[str, str], str] = {}
    for block in _split_blocks(cleaned_text):
        if not _is_markdown_table(block):
            continue
        header, rows = _markdown_table_header_rows(block)
        header_key = _normalize_table_header(header)
        header_cells = _table_cells_safe(header)
        filled: list[str] = []
        for row in rows:
            line, filled = serialize_table_row(header_cells, _table_cells_safe(row), filled)
            index.setdefault((header_key, row), line)
    return index


def table_search_body(
    chunk_text: str, row_index: dict[tuple[str, str], str] | None = None
) -> str:
    """Thân ``search_text`` của một chunk: mỗi bảng Markdown thay bằng dòng tuần tự hóa.

    Mỗi hàng thành một dòng ``Cột: giá trị; …`` (lấy từ ``row_index`` của
    ``table_row_search_index`` khi có, nếu không thì tuần tự hóa ngay trong
    chunk); dòng header/phân cách và hàng thô bị bỏ vì tên cột và giá trị đã có
    trong dòng tuần tự hóa — giữ cả hai sẽ nhân đôi độ dài và BM25 phạt chunk
    bảng. Bảng không sinh dòng nào (chỉ có header) giữ các ô header. Văn xuôi
    và bảng HTML giữ nguyên. Chunk không có bảng Markdown trả về nguyên văn.
    """
    blocks = _split_blocks(chunk_text)
    if not any(_is_markdown_table(block) for block in blocks):
        return chunk_text

    parts: list[str] = []
    for block in blocks:
        if not _is_markdown_table(block):
            parts.append(block)
            continue
        header, rows = _markdown_table_header_rows(block)
        header_key = _normalize_table_header(header)
        header_cells = _table_cells_safe(header)
        filled: list[str] = []
        lines: list[str] = []
        for row in rows:
            local, filled = serialize_table_row(header_cells, _table_cells_safe(row), filled)
            line = row_index.get((header_key, row), local) if row_index else local
            if line:
                lines.append(line)
        if not lines:
            # Bảng chỉ có header (LlamaParse hay coi hàng dữ liệu duy nhất là
            # header, vd. một dòng liên hệ) — giữ nội dung header.
            lines = ["; ".join(cell for cell in map(_table_cell_text, header_cells) if cell)]
        parts.append("\n".join(line for line in lines if line))
    return "\n\n".join(part for part in parts if part)


@dataclass(frozen=True)
class TableCoverageIssue:
    """Một hàng bảng bị mất/cắt dở hoặc một child thiếu header (S-02).

    ``kind`` là ``missing`` (hàng không nguyên vẹn trong child nào),
    ``broken`` (child chứa dòng bảng bị cắt/ghép dở) hoặc ``missing_header``
    (child có hàng dữ liệu nhưng thiếu header của bảng đó).
    ``child_index`` là ``-1`` khi hàng vắng mặt trong mọi child.
    """

    kind: str
    child_index: int
    excerpt: str


def find_table_coverage_issues(
    cleaned_text: str, chunks: list[str]
) -> list[TableCoverageIssue]:
    """Kiểm tra bất biến bảo toàn hàng bảng trên các chunk cho sẵn.

    ``cleaned_text`` là văn bản đã qua ``clean_text`` (cùng đầu vào của
    chunker); ``chunks`` là nội dung text của các child đã chia. Mọi hàng
    bảng (Markdown và HTML) còn lại sau cleaner phải xuất hiện nguyên vẹn
    trong ít nhất một child, không child nào chứa hàng bị cắt dở, và mọi
    child chứa hàng dữ liệu đều phải chứa header của bảng đó.
    """
    blocks = _split_blocks(cleaned_text)
    md_tables = [block for block in blocks if _is_markdown_table(block)]

    expected_md_lines: set[str] = set()
    header_of_table: list[tuple[str, str]] = []
    headers_of_row: dict[str, set[int]] = {}
    for table_index, block in enumerate(md_tables):
        lines = [line.strip() for line in block.splitlines() if line.strip()]
        header, delim, rows = lines[0], lines[1], lines[2:]
        expected_md_lines.update(lines)
        header_of_table.append((header, delim))
        for row in rows:
            headers_of_row.setdefault(row, set()).add(table_index)

    prose_pipe_lines: set[str] = set()
    for block in blocks:
        if _is_markdown_table(block) or _is_html_table(block):
            continue
        for line in block.splitlines():
            stripped = line.strip()
            if stripped.startswith("|"):
                prose_pipe_lines.add(stripped)

    expected_html_rows: set[str] = set()
    allowed_html_rows: set[str] = set()
    html_row_theads: dict[str, set[str]] = {}
    for block in blocks:
        if _is_html_table(block):
            expected_html_rows.update(_html_table_rows(block))
            parts = _split_html_table_parts(block)
            if parts.caption:
                expected_html_rows.add(parts.caption)
            allowed_html_rows.update(parts.body_rows)
            allowed_html_rows.update(_html_table_rows(block))
            if parts.thead:
                allowed_html_rows.update(_split_html_rows(parts.thead))
                for row in parts.body_rows:
                    html_row_theads.setdefault(row, set()).add(parts.thead)
                for row in _split_html_rows(parts.tfoot):
                    html_row_theads.setdefault(row, set()).add(parts.thead)
            if parts.caption:
                allowed_html_rows.add(parts.caption)

    issues: list[TableCoverageIssue] = []
    blob = "\n".join(chunks)
    for row in headers_of_row:
        if row not in blob:
            issues.append(TableCoverageIssue("missing", -1, _short_excerpt(row)))
    for row in expected_html_rows:
        if row not in blob:
            issues.append(TableCoverageIssue("missing", -1, _short_excerpt(row)))

    for index, chunk in enumerate(chunks):
        chunk_low = chunk.lower()
        for line in chunk.splitlines():
            stripped = line.strip()
            if stripped.startswith("|") and stripped not in expected_md_lines:
                if stripped not in prose_pipe_lines:
                    issues.append(
                        TableCoverageIssue("broken", index, _short_excerpt(stripped))
                    )
                    break
        if "<table" in chunk_low:
            if not _HTML_TABLE_END.search(chunk):
                issues.append(
                    TableCoverageIssue("broken", index, _short_excerpt(chunk))
                )
            else:
                for row in _chunk_html_rows(chunk):
                    if row not in allowed_html_rows:
                        issues.append(
                            TableCoverageIssue("broken", index, _short_excerpt(row))
                        )
                        break

        md_rows = [
            line.strip() for line in chunk.splitlines() if line.strip() in headers_of_row
        ]
        if md_rows:
            owners = set()
            for row in md_rows:
                owners.update(headers_of_row[row])
            if not any(
                header_of_table[i][0] in chunk and header_of_table[i][1] in chunk
                for i in owners
            ):
                issues.append(
                    TableCoverageIssue("missing_header", index, _short_excerpt(md_rows[0]))
                )
        if "<td" in chunk_low:
            html_rows = [
                row for row in _chunk_html_rows(chunk) if row in html_row_theads
            ]
            theads_needed = {
                thead for row in html_rows for thead in html_row_theads[row]
            }
            if theads_needed and not any(thead in chunk for thead in theads_needed):
                issues.append(
                    TableCoverageIssue("missing_header", index, _short_excerpt(html_rows[0]))
                )

    return issues


def _short_excerpt(text: str, limit: int = 120) -> str:
    """Đoạn hàng rút gọn một dòng, tối đa ``limit`` ký tự."""
    collapsed = re.sub(r"\s+", " ", text).strip()
    return collapsed if len(collapsed) <= limit else collapsed[:limit]


@dataclass(frozen=True)
class _HtmlTableParts:
    """Các thành phần của một bảng HTML: hàng thân tách theo ``<tr>`` mở."""

    open_tag: str
    caption: str
    thead: str
    tfoot: str
    body_rows: list[str]


def _split_html_table_parts(table_text: str) -> _HtmlTableParts:
    """Tách bảng HTML thành caption/thead/tfoot và các hàng thân.

    Hàng thân lấy từ mọi ``<tbody>`` (kể cả hàng nằm trực tiếp dưới
    ``<table>``); mỗi hàng bắt đầu tại một thẻ ``<tr>`` mở nên ``<tr>``
    thiếu thẻ đóng vẫn được giữ nguyên vẹn.
    """
    thead_match = _HTML_THEAD.search(table_text)
    thead = thead_match.group(0) if thead_match else ""
    tfoot_match = _HTML_TFOOT.search(table_text)
    tfoot = tfoot_match.group(0) if tfoot_match else ""
    caption_match = _HTML_CAPTION.search(table_text)
    caption = caption_match.group(0) if caption_match else ""

    body_source = table_text
    for block in (thead, tfoot, caption):
        if block:
            body_source = body_source.replace(block, "", 1)

    open_tag_match = re.search(r"<table\b[^>]*>", table_text, flags=re.IGNORECASE)
    open_tag = open_tag_match.group(0) if open_tag_match else "<table>"
    return _HtmlTableParts(
        open_tag=open_tag,
        caption=caption,
        thead=thead,
        tfoot=tfoot,
        body_rows=_split_html_rows(body_source),
    )


def _html_table_rows(table_text: str) -> list[str]:
    """Các hàng phải còn nguyên vẹn sau khi chia: hàng thân và hàng ``<tfoot>``."""
    parts = _split_html_table_parts(table_text)
    rows = list(parts.body_rows)
    if parts.tfoot:
        rows.extend(_split_html_rows(parts.tfoot))
    return rows


def _chunk_html_rows(chunk: str) -> list[str]:
    """Các hàng ``<tr>`` trong một child, tách riêng từng vùng thead/tbody/tfoot."""
    rows: list[str] = []
    for region in (
        _HTML_THEAD.findall(chunk)
        + _HTML_TBODY.findall(chunk)
        + _HTML_TFOOT.findall(chunk)
    ):
        rows.extend(_split_html_rows(region))
    return rows


def _split_html_rows(source: str) -> list[str]:
    """Cắt vùng thân bảng thành các hàng, mỗi hàng bắt đầu tại ``<tr>`` mở.

    Hàng kết thúc trước ``<tr>`` kế tiếp hoặc trước thẻ đóng khối
    (``</tbody>``/``</tfoot>``/``</table>``); thẻ ``</tr>`` (nếu có) được giữ
    lại trong hàng.
    """
    opens = list(_HTML_TR_OPEN.finditer(source))
    if not opens:
        return []
    bounds = re.compile(r"<tr\b|</tbody\s*>|</tfoot\s*>|</table\s*>", re.IGNORECASE)
    rows: list[str] = []
    for match in opens:
        bound = bounds.search(source, match.end())
        row = source[match.start() : bound.start() if bound else len(source)].strip()
        if row:
            rows.append(row)
    return rows


def _split_long_block(text: str, chunk_size: int, chunk_overlap: int) -> list[str]:
    """Chia một khối văn xuôi vượt ngân sách theo dòng/câu, không cắt ngang từ.

    Mảnh được đóng gói trên dãy phần tử (giữ dấu nối gốc) và chừa chỗ cho phần gối
    đầu; gộp mảnh ngắn và gối đầu do ``_split_body_pieces`` làm sau khi đã có đủ mọi
    mảnh của thân, nên không có dòng nào bị lặp hai lần trong cùng một đoạn.
    """
    elements = _block_elements(text, chunk_size)
    if not elements:
        return []

    pieces = [
        _render(piece)
        for piece in _pack_elements(elements, chunk_size, reserve=max(0, chunk_overlap))
    ]
    return [piece for piece in pieces if piece.strip()]


def _build_chunk(text: str, section: Section, index: int, units: LegalUnits) -> Chunk:
    """Create a Chunk with text content, inherited section metadata and legal units."""
    return Chunk(
        text=text,
        index=index,
        heading=section.heading,
        heading_level=section.heading_level,
        section_path=section.section_path,
        legal_article=units.article,
        legal_clauses=tuple(units.clauses),
        legal_points=tuple(units.points),
    )


def _parse_heading(line: str) -> tuple[int, str] | None:
    """Parse a markdown heading line and return its level and title, or None if not a heading."""
    match = re.match(r"^\s{0,3}(#{1,6})\s+(.+?)\s*$", line)
    if not match:
        return None

    title = _normalize_heading(match.group(2))
    if not title:
        return None

    return len(match.group(1)), title


def _normalize_heading(value: str) -> str:
    """Strip inline markdown and HTML from a heading title for consistent metadata."""
    value = re.sub(r"<[^>]+>", " ", value)
    value = re.sub(r"[*_`]+", "", value)
    value = re.sub(r"\s+", " ", value)
    return value.strip(" #")
