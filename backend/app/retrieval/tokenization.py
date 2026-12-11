"""Tách từ tiếng Việt dùng chung cho BM25 và bộ xếp hạng lại heuristic (A1, ticket 07).

Hai đường tách từ tồn tại song song và **cùng một** hàm ở đây, nên "độ phủ từ khóa" của
bộ xếp hạng lại đo đúng không gian từ của BM25 (R9 trong ghi chú khảo sát):

- ``accented_terms``: chỉ mục **có dấu**. Tách từ bằng ``underthesea`` rồi phát **cả token
  từ ghép lẫn từng âm tiết** của nó (``học phần`` → ``học_phần``, ``học``, ``phần``). Nhờ
  vậy câu nói về "học phần" được cộng điểm cho từ ghép, còn câu hỏi mà bộ tách từ tách khác
  văn bản vẫn khớp nhờ âm tiết.
- ``folded_terms``: chỉ mục **bỏ dấu**, giữ nguyên cách tách theo âm tiết như trước A1
  (``strip_accents`` rồi ``\\w+``). Câu gõ không dấu vì thế cho kết quả như cũ; bỏ dấu cũng
  không gộp được từ ghép (``học viện``/``học viên`` cùng thành ``hoc_vien``).

Cờ ``BM25_SEGMENTATION_ENABLED`` tắt thì ``accented_terms`` quay lại đúng cách tách theo
khoảng trắng của RAG cơ bản, để bảng 3.5.3 đo được từng cải tiến.

``underthesea`` là phụ thuộc tuỳ chọn lúc chạy: thiếu thư viện (hoặc nạp lỗi) thì chỉ ghi
một cảnh báo và tách theo khoảng trắng, không làm sập khởi động.
"""

from __future__ import annotations

import logging
import re
from threading import RLock

from app.core.config import settings
from app.guardrails.normalization import strip_accents

logger = logging.getLogger(__name__)

# Từ ghép miền PTIT được gộp thành một token khi tách từ. ``underthesea`` (CRF huấn luyện
# trên VLSP) không gộp "học phần" trong câu thật, nên chỉ dựa vào mô hình thì tiêu chí
# "học phần là một từ" không đạt. Danh sách này gộp **sau** khi tách, không truyền vào
# tham số ``fixed_words`` của thư viện: ``underthesea`` biên dịch lại một regex **toàn cục**
# khi ``fixed_words`` khác rỗng và không trả lại như cũ (xem
# ``underthesea.pipeline.word_tokenize.regex_tokenize.tokenize``), nên kết quả sẽ phụ thuộc
# thứ tự gọi và hai luồng tách cùng lúc sẽ tranh nhau. Gộp tường minh ở đây thì tất định.
FIXED_WORDS: tuple[str, ...] = (
    "học phần",
    "tự chọn",
    "bắt buộc",
    "tín chỉ",
    "học phí",
    "học kỳ",
    "học bổng",
    "sinh viên",
    "đăng ký",
    "chương trình đào tạo",
    "giảng viên",
    "tốt nghiệp",
    "miễn giảm",
    "ký túc xá",
    "nội trú",
    "bảo hiểm y tế",
    "giấy tờ",
    "thủ tục",
    "điểm rèn luyện",
    "cố vấn học tập",
    "đồ án tốt nghiệp",
    "khóa luận tốt nghiệp",
    "phòng đào tạo",
    "phòng công tác sinh viên",
    "học lại",
    "học cải thiện",
    "thi lại",
    "vắng thi",
    "phúc khảo",
    "công nợ",
    "lệ phí",
    "hạn nộp",
    "điều kiện tốt nghiệp",
    "chuẩn đầu ra",
    "thực tập",
    "học viện",
)
_FIXED_PHRASES: frozenset[str] = frozenset(phrase.casefold() for phrase in FIXED_WORDS)
_FIXED_PHRASE_WORDS: int = max(len(phrase.split()) for phrase in FIXED_WORDS)

# Dấu nối âm tiết trong một token từ ghép. ``_`` là ký tự ``\w`` nên không lẫn với dấu câu.
COMPOUND_JOINER = "_"

_WORD = re.compile(r"\w+", flags=re.UNICODE)
_segmenter_lock = RLock()
_segmenter: object | None = None
_segmenter_ready = False
_fallback_warned = False


def segmentation_enabled() -> bool:
    """Cờ ``BM25_SEGMENTATION_ENABLED``; đọc mỗi lần gọi nên bật/tắt không cần restart."""
    return bool(settings.bm25_segmentation_enabled)


def _legacy_terms(text: str) -> list[str]:
    """Cách tách theo khoảng trắng của RAG cơ bản (trước A1)."""
    return _WORD.findall(text.casefold())


def _whitespace_terms_with_phrases(text: str) -> list[str]:
    """Tách theo khoảng trắng rồi **vẫn gộp** cụm miền PTIT.

    Dùng khi thiếu ``underthesea``: danh sách ``FIXED_WORDS`` là hằng số tất định, không cần
    thư viện, nên mất thư viện không được kéo theo mất luôn từ ghép miền PTIT ("học phần",
    "tín chỉ"). Chỉ cờ ``BM25_SEGMENTATION_ENABLED`` tắt mới trả về cách tách cũ thuần.
    """
    return _merge_fixed_phrases(_legacy_terms(text))


def _load_segmenter():
    """Nạp ``underthesea.word_tokenize`` một lần, có hâm nóng mô hình dưới khoá.

    Trả ``None`` khi thiếu thư viện hoặc nạp lỗi: ``accented_terms`` khi đó tách theo
    khoảng trắng. Hâm nóng trong khoá để mô hình CRF đã nạp xong trước khi luồng khác gọi;
    sau đó ``predict`` chỉ đọc nên không cần khoá ở mỗi lần tách.
    """
    global _segmenter, _segmenter_ready, _fallback_warned
    if _segmenter_ready:
        return _segmenter
    with _segmenter_lock:
        if _segmenter_ready:
            return _segmenter
        try:
            from underthesea import word_tokenize

            # Hâm nóng: lần gọi đầu tiên nạp mô hình (vài giây) — làm ngay trong khoá.
            word_tokenize("học phần")
        except Exception as exc:  # ImportError, lỗi mô hình, lỗi dữ liệu của thư viện
            logger.warning(
                "Không nạp được bộ tách từ underthesea (%s): chỉ mục BM25 tách theo khoảng trắng.",
                type(exc).__name__,
            )
            _segmenter = None
            _fallback_warned = True
        else:
            _segmenter = word_tokenize
        _segmenter_ready = True
    return _segmenter


def _merge_fixed_phrases(tokens: list[str]) -> list[str]:
    """Gộp các token liền nhau thành từ ghép miền PTIT (khớp dài nhất trước).

    Không truyền ``fixed_words`` cho ``underthesea`` (xem ghi chú ở ``FIXED_WORDS``).
    """
    merged: list[str] = []
    index = 0
    count = len(tokens)
    while index < count:
        for size in range(min(_FIXED_PHRASE_WORDS, count - index), 1, -1):
            candidate = " ".join(tokens[index : index + size]).casefold()
            if candidate in _FIXED_PHRASES:
                merged.append(" ".join(tokens[index : index + size]))
                index += size
                break
        else:
            merged.append(tokens[index])
            index += 1
    return merged


def _segment(text: str) -> list[str]:
    """Danh sách token của bộ tách từ, hoặc ``[]`` khi không dùng được (đã cảnh báo)."""
    global _fallback_warned
    segmenter = _load_segmenter()
    if segmenter is None:
        return []
    try:
        return _merge_fixed_phrases(list(segmenter(text.casefold())))
    except Exception as exc:
        if not _fallback_warned:
            logger.warning(
                "Bộ tách từ underthesea lỗi khi tách (%s): chỉ mục BM25 tách theo khoảng trắng.",
                type(exc).__name__,
            )
            _fallback_warned = True
        return []


def segment_tokens(text: str) -> list[str]:
    """Token của văn bản: từ ghép nối bằng ``_``, âm tiết rời giữ nguyên.

    Tắt cờ thì trả đúng token theo khoảng trắng cũ. Thiếu ``underthesea`` hoặc tách lỗi vẫn
    **gộp cụm miền PTIT** từ ``FIXED_WORDS``: danh sách đó là hằng số tất định, nên mất thư
    viện không được kéo theo mất "học phần" / "tín chỉ".
    """
    if not text or not text.strip():
        return []
    if not segmentation_enabled():
        return _legacy_terms(text)
    raw = _segment(text)
    if not raw:
        raw = _whitespace_terms_with_phrases(text)
    tokens: list[str] = []
    for item in raw:
        parts = _WORD.findall(item)
        if not parts:
            # Dấu câu thuần (``.``, ``|``, ``-``): bỏ như ``\w+`` của cách tách cũ.
            continue
        tokens.append(COMPOUND_JOINER.join(parts) if len(parts) > 1 else parts[0])
    return tokens


def _expand(tokens: list[str]) -> list[str]:
    """Bung mỗi từ ghép thành chính nó + từng âm tiết (chỉ mục có dấu)."""
    expanded: list[str] = []
    for token in tokens:
        expanded.append(token)
        if COMPOUND_JOINER in token:
            expanded.extend(part for part in token.split(COMPOUND_JOINER) if part)
    return expanded


def accented_terms(text: str) -> list[str]:
    """Token chỉ mục **có dấu**: từ ghép + âm tiết của nó; cờ tắt thì như cách tách cũ."""
    tokens = segment_tokens(text)
    if not segmentation_enabled():
        return tokens
    return _expand(tokens)


def accented_terms_from_tokenized(tokenized_text: str) -> list[str]:
    """Token chỉ mục có dấu từ cột ``chunks.tokenized_text`` đã lưu (bỏ qua tách lại)."""
    if not tokenized_text or not tokenized_text.strip():
        return []
    return _expand(tokenized_text.split())


def folded_terms(text: str) -> list[str]:
    """Token chỉ mục **bỏ dấu**: theo âm tiết như trước A1, không gộp từ ghép."""
    return _legacy_terms(strip_accents(text))


def tokenized_text(text: str) -> str:
    """Giá trị cột ``chunks.tokenized_text``: token đã tách, từ ghép nối bằng ``_``.

    Cờ tắt thì trả chuỗi rỗng (chưa có kết quả tách từ để lưu); chỉ mục khi đó tách lại
    tại chỗ theo khoảng trắng như RAG cơ bản.
    """
    if not segmentation_enabled():
        return ""
    return " ".join(segment_tokens(text))


def reset_segmenter_cache() -> None:
    """Quên bộ tách từ đã nạp (test cần thử nhánh thiếu thư viện)."""
    global _segmenter, _segmenter_ready, _fallback_warned
    with _segmenter_lock:
        _segmenter = None
        _segmenter_ready = False
        _fallback_warned = False


def segmenter_available() -> bool:
    """``underthesea`` nạp được không; script backfill dùng để từ chối chạy khi thiếu."""
    return _load_segmenter() is not None
