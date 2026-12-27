"""Định vị đoạn `legal` trong văn bản gốc (`documents.extracted_text`).

Đoạn `legal` được chia từ ``clean_text(extracted_text)`` nên không phải chuỗi con liền
mạch của văn bản gốc: dòng heading được chép vào đầu mỗi đoạn, mảnh bảng sau lặp lại
hàng tiêu đề, chunker tự thêm ``<tbody>``, mục lục được viết lại thành "… (trang N)"
và dòng nhiễu bị bỏ. Vì vậy offset được tính sau khi chia, bằng cách so khớp theo token:

- token ``\\w+`` (kèm dấu tổ hợp để văn bản NFD không bị cắt giữa chữ) được tách trên
  chính chuỗi gốc để giữ vị trí ký tự; chỉ từng token được chuẩn hóa NFC + casefold khi
  so sánh. Thẻ HTML được che bằng khoảng trắng cùng độ dài trước khi tách;
- neo là k token liên tiếp của đoạn (k giảm dần 8 → 3) tìm trong cửa sổ cục bộ quanh
  đoạn liền trước (cho phép lùi theo độ gối giữa các parent); ngoài cửa sổ chỉ nhận neo
  dài và xuất hiện đúng một lần trong cả tài liệu;
- từ neo đầu, mở rộng ngược khi các token bị bỏ qua đứng liền trước trong văn bản gốc
  (hàng tiêu đề của mảnh bảng đầu tiên), nếu không thì đoạn bắt đầu ở neo (mảnh bảng
  sau: hàng tiêu đề nằm xa phía trước); neo cuối mở rộng xuôi tương tự;
- span có độ dài bất thường so với nội dung đoạn bị loại (NULL), và con trỏ chỉ tiến
  theo đoạn định vị được, nên một lần khớp nhầm không kéo các đoạn sau đi lệch.

Span ``[start, end)`` là đoạn nhỏ nhất của văn bản gốc phủ phần nội dung riêng của
đoạn (không gồm dòng heading chép vào đầu); span các đoạn được phép chồng nhau.
"""

from __future__ import annotations

import logging
import re
import unicodedata
from bisect import bisect_left, bisect_right
from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass

logger = logging.getLogger(__name__)

_TAG = re.compile(r"<[^<>\n]*>")
_TOKEN = re.compile(r"[\ẁ-ͯ]+")
_HEADING_LINE = re.compile(r"^\s{0,3}#{1,6}\s+\S")
# clean_text viết lại dòng mục lục "Tiêu đề ..... 3" thành "Tiêu đề (trang 3)".
_TOC_PAGE = re.compile(r"\(trang\s+(\d+)\)")
_MD_DELIMITER_ROW = re.compile(r"^\s*\|?\s*:?-+:?\s*(\|\s*:?-*:?\s*)*\|?\s*$")
_HTML_THEAD_END = re.compile(r"</thead\s*>", re.IGNORECASE)

_ANCHOR_SIZES = (8, 6, 5, 4, 3)
# Ngoài cửa sổ cục bộ chỉ nhận neo dài, xuất hiện đúng một lần trong cả tài liệu.
_GLOBAL_ANCHOR_SIZES = (8, 6)
# Số vị trí neo thử ở mỗi đầu đoạn (bỏ qua token do clean_text/chunker thêm vào).
_ANCHOR_TRIES = 40
_MIN_SPAN_RATIO = 0.5
_MAX_SPAN_RATIO = 3.0
# Số cặp đầu–cuối (lệch độ dài ít nhất) được chấm F1 token; dưới ngưỡng thì NULL.
_SCORED_PAIRS = 12
_MIN_F1 = 0.6


@dataclass(frozen=True)
class _Tokens:
    words: list[str]
    starts: list[int]
    ends: list[int]


def _tokenize(text: str) -> _Tokens:
    masked = _TAG.sub(lambda match: " " * len(match.group()), text)
    words: list[str] = []
    starts: list[int] = []
    ends: list[int] = []
    for match in _TOKEN.finditer(masked):
        words.append(unicodedata.normalize("NFC", match.group()).casefold())
        starts.append(match.start())
        ends.append(match.end())
    return _Tokens(words, starts, ends)


def chunk_match_text(chunk_text: str) -> str:
    """Phần nội dung riêng của đoạn dùng để so khớp: bỏ heading chép vào đầu, "(trang N)"."""
    lines = chunk_text.split("\n")
    if lines and _HEADING_LINE.match(lines[0]):
        lines = lines[1:]
    return _TOC_PAGE.sub(r"\1", "\n".join(lines)).strip()


def _leading_table_header(match_text: str) -> int:
    """Số token của hàng tiêu đề bảng ở đầu đoạn (mảnh bảng sau chép lại hàng này)."""
    lines = match_text.split("\n", 2)
    if len(lines) >= 2 and lines[0].lstrip().startswith("|") and _MD_DELIMITER_ROW.match(lines[1]):
        return len(_tokenize(lines[0]).words)
    if match_text.lstrip().lower().startswith("<table"):
        end = _HTML_THEAD_END.search(match_text)
        if end:
            return len(_tokenize(match_text[: end.end()]).words)
    return 0


class _Index:
    def __init__(self, raw_text: str) -> None:
        self.raw_text = raw_text
        self.tokens = _tokenize(raw_text)
        self.positions: dict[str, list[int]] = {}
        for position, word in enumerate(self.tokens.words):
            self.positions.setdefault(word, []).append(position)

    def __len__(self) -> int:
        return len(self.tokens.words)

    def occurrences(self, gram: Sequence[str], lo: int, hi: int) -> list[int]:
        """Vị trí p trong [lo, hi] mà words[p:p+k] == gram."""
        candidates = self.positions.get(gram[0], [])
        words = self.tokens.words
        k = len(gram)
        found: list[int] = []
        for index in range(bisect_left(candidates, lo), bisect_right(candidates, hi)):
            position = candidates[index]
            if words[position : position + k] == list(gram):
                found.append(position)
        return found


def locate_chunks(
    raw_text: str, chunk_texts: Sequence[str], *, lookback: int = 150
) -> list[tuple[int, int] | None]:
    """Offset ``(start, end)`` trong ``raw_text`` của từng đoạn (theo thứ tự tài liệu), None nếu không định vị được.

    ``lookback``: số ký tự tối đa một đoạn được phép bắt đầu trước đoạn liền trước
    (độ gối giữa các parent của cùng section).
    """
    index = _Index(raw_text)
    results: list[tuple[int, int] | None] = []
    cursor = 0  # vị trí ký tự bắt đầu của đoạn định vị được gần nhất
    for chunk_text in chunk_texts:
        span = _locate_one(index, chunk_match_text(chunk_text), cursor, lookback)
        results.append(span)
        if span is not None:
            cursor = span[0]
    return results


def _locate_one(index: _Index, match_text: str, cursor: int, lookback: int) -> tuple[int, int] | None:
    if not match_text or len(index) == 0:
        return None
    chunk_tokens = _tokenize(match_text)
    words = chunk_tokens.words
    if not words:
        # Đoạn không có chữ (ký hiệu, đường kẻ): tìm nguyên văn sau con trỏ.
        position = index.raw_text.find(match_text, max(0, cursor - lookback))
        return (position, position + len(match_text)) if position >= 0 else None

    tokens = index.tokens
    n = len(words)
    lo = bisect_left(tokens.starts, max(0, cursor - lookback))
    cursor_token = bisect_left(tokens.starts, cursor)
    hi = min(len(index) - 1, cursor_token + max(400, 4 * n))

    header = _leading_table_header(match_text)
    span = _best_span(index, words, lo, hi, header=header, unique=False)
    if span is None:
        span = _best_span(index, words, 0, len(index) - 1, header=header, unique=True)
    if span is None:
        return None
    start, end = tokens.starts[span[0]], tokens.ends[span[1]]
    # Mở rộng qua ký tự không phải chữ ở hai đầu đoạn ("|", "- ", dấu câu) khi khớp nguyên văn.
    raw_text = index.raw_text
    prefix = match_text[: chunk_tokens.starts[0]]
    for char in reversed(prefix):
        if start == 0 or raw_text[start - 1] != char:
            break
        start -= 1
    for char in match_text[chunk_tokens.ends[-1] :]:
        if end == len(raw_text) or raw_text[end] != char:
            break
        end += 1
    length = len(match_text)
    if end <= start or not (_MIN_SPAN_RATIO * length <= end - start <= _MAX_SPAN_RATIO * length):
        return None
    return start, end


def _anchor_sizes(n: int) -> tuple[int, ...]:
    sizes = tuple(k for k in _ANCHOR_SIZES if k <= n)
    # Đoạn rất ngắn (1–2 token) chỉ khớp được bằng toàn bộ đoạn, trong cửa sổ cục bộ.
    return sizes or (n,)


def _best_span(
    index: _Index, words: list[str], lo: int, hi: int, *, header: int, unique: bool
) -> tuple[int, int] | None:
    """Cặp (token đầu, token cuối) trong văn bản gốc khớp với đoạn nhất.

    Nội dung lặp (hàng tiêu đề bảng giống nhau giữa các năm học, "Văn phòng Khoa: …"
    ở mọi khoa) cho nhiều vị trí neo. Các cặp đầu–cuối được xếp theo độ lệch số token so
    với đoạn; vài cặp lệch ít nhất được chấm theo F1 token (span rộng hơn cần bị phạt,
    nếu không mảnh bảng sau sẽ kéo span về tận hàng tiêu đề ở đầu bảng), và cặp dưới
    ``_MIN_F1`` bị loại để một lần khớp nhầm không kéo con trỏ đi lệch.
    """
    starts = _anchor_hits(index, words, lo, hi, from_end=False, unique=unique, header=header)
    if not starts:
        return None
    ends = _anchor_hits(index, words, min(starts), hi + 3 * len(words) + 200, from_end=True, unique=unique)
    n = len(words)
    pairs = sorted(
        (abs((end - start + 1) - n), start, end)
        for start in starts
        for end in ends
        if start <= end and (end - start + 1) <= _MAX_SPAN_RATIO * n
    )
    wanted = Counter(words)
    best: tuple[int, int] | None = None
    best_score = -1.0
    for _error, start, end in pairs[:_SCORED_PAIRS]:
        inside = index.tokens.words[start : end + 1]
        score = 2 * _matched(wanted, inside) / (n + len(inside))
        if score > best_score:
            best, best_score = (start, end), score
    return best if best_score >= _MIN_F1 else None


def _matched(wanted: Counter, raw_words: list[str]) -> int:
    inside = Counter(raw_words)
    return sum(min(count, inside[word]) for word, count in wanted.items())


def _anchor_hits(
    index: _Index, words: list[str], lo: int, hi: int, *, from_end: bool, unique: bool, header: int = 0
) -> set[int]:
    """Vị trí đầu (hoặc cuối) của đoạn trong văn bản gốc suy từ các neo ở đầu (hoặc cuối) đoạn.

    Lấy mọi lần khớp của các neo dài nhất có khớp, tại mọi vị trí neo trong
    ``_ANCHOR_TRIES`` token đầu (cuối) đoạn; từ mỗi lần khớp, mở rộng ngược (xuôi) khi
    token bị bỏ qua đứng liền kề trong văn bản gốc. Neo đầu được thử qua hết hàng tiêu
    đề bảng (``header`` token) dù hàng này dài hơn ``_ANCHOR_TRIES``.
    """
    raw = index.tokens.words
    n = len(words)
    sizes = _GLOBAL_ANCHOR_SIZES if unique else _anchor_sizes(n)
    for k in sizes:
        if k > n:
            continue
        hits: set[int] = set()
        tries = _ANCHOR_TRIES if from_end else max(_ANCHOR_TRIES, header + 10)
        for skip in range(min(tries, n - k + 1)):
            first = n - skip - k if from_end else skip
            gram = words[first : first + k]
            if unique:
                found = index.occurrences(gram, 0, len(index) - 1)
                found = found if len(found) == 1 else []
            else:
                found = index.occurrences(gram, lo, hi)
            for position in found:
                if from_end:
                    end, matched = position + k, first + k
                    while matched < n and end < len(raw) and raw[end] == words[matched]:
                        end += 1
                        matched += 1
                    hits.add(end - 1)
                else:
                    matched = first
                    while matched > 0 and position > 0 and raw[position - 1] == words[matched - 1]:
                        position -= 1
                        matched -= 1
                    hits.add(position)
        if hits:
            return hits
    return set()


def span_token_coverage(raw_text: str, chunk_text: str, start: int, end: int) -> float:
    """Tỉ lệ token nội dung của đoạn (đếm theo bội) có mặt trong ``raw_text[start:end]``.

    Mảnh bảng sau chép lại hàng tiêu đề nằm ngoài span, nên tính thêm tỉ lệ khi bỏ hàng
    tiêu đề và lấy giá trị lớn hơn.
    """
    match_text = chunk_match_text(chunk_text)
    words = _tokenize(match_text).words
    if not words:
        return 0.0
    inside = _tokenize(raw_text[start:end]).words
    coverage = _matched(Counter(words), inside) / len(words)
    header = _leading_table_header(match_text)
    if 0 < header < len(words):
        body = words[header:]
        coverage = max(coverage, _matched(Counter(body), inside) / len(body))
    return coverage
