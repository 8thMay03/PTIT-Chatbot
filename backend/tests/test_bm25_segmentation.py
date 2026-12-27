"""Tách từ tiếng Việt cho chỉ mục BM25 có dấu (A1, ticket 07).

Bốn tiêu chí hành vi nhìn thấy từ ngoài:

- "học phần" là **một** token: đoạn nói về học phần xếp trên đoạn chỉ tình cờ có "học" và
  "phần" rời.
- Câu mà bộ tách từ tách khác văn bản vẫn tìm được đoạn đúng nhờ khớp theo **âm tiết**.
- Câu không dấu cho kết quả như trước khi đổi (chỉ mục bỏ dấu giữ cách tách theo âm tiết).
- Tắt ``BM25_SEGMENTATION_ENABLED`` thì kết quả và cách tách y như trước khi đổi.

Cùng với đó: chỉ mục đọc ``tokenized_text`` đã lưu, chỉ tách tại chỗ khi cột trống; pipeline
ghi ``tokenized_text`` khác rỗng; thiếu ``underthesea`` chỉ cảnh báo và tách theo khoảng trắng.
"""

from __future__ import annotations

import builtins
import logging

import pytest

from app.core.config import settings
from app.retrieval import tokenization
from app.retrieval.bm25 import BM25Search, rank_bm25
from app.retrieval.reranker import heuristic_rerank
from app.retrieval.tokenization import (
    COMPOUND_JOINER,
    accented_terms,
    folded_terms,
    segmenter_available,
    tokenized_text,
)

# Kho nhỏ có hai đoạn đối chứng cho tiêu chí đầu tiên:
# - ``COMPOUND_DOC`` chứa cụm "học phần" (một từ ghép).
# - ``LOOSE_DOC`` chỉ có "học" và "phần" **rời**, và cố ý lặp chúng **nhiều hơn** đoạn kia.
#   Đây là ca khó: khớp theo âm tiết thuần thì ``LOOSE_DOC`` thắng (tf cao hơn), nên test chỉ
#   xanh khi từ ghép thật sự được cộng điểm như một token riêng.
COMPOUND_DOC = "sinh viên đăng ký học phần tự chọn theo quy định của nhà trường"
LOOSE_DOC = (
    "phần lớn sinh viên học rất nhiều môn, học buổi tối, hỏi về phần thi, "
    "phần thực hành và phần mềm quản lý học tập"
)
FILLER = [
    "thông tin thư viện mở cửa buổi sáng",
    "lịch học của sinh viên theo tuần",
    "quy định về trang phục khi đến lớp",
    "hướng dẫn đăng nhập hệ thống quản lý",
    "câu lạc bộ âm nhạc tuyển thành viên",
    "mức học phí một tín chỉ năm học mới",
    "đăng ký học phần trên cổng thông tin đào tạo",
    "giới thiệu học viện công nghệ bưu chính viễn thông",
]
CORPUS = FILLER + [COMPOUND_DOC, LOOSE_DOC]
COMPOUND_INDEX = len(FILLER)
LOOSE_INDEX = len(FILLER) + 1
# "học phí"/"tín chỉ" chỉ có ở FILLER[5].
TUITION_INDEX = 5


@pytest.fixture(autouse=True)
def _segmentation_on(monkeypatch):
    """Suite này kiểm nhánh bật cờ; test tắt cờ tự đặt lại."""
    monkeypatch.setattr(settings, "bm25_segmentation_enabled", True)
    tokenization.reset_segmenter_cache()


@pytest.fixture(autouse=True)
def _segmenter_present():
    """Thiếu underthesea thì phần lớn tiêu chí không đo được; bỏ qua kèm lý do rõ ràng."""
    if not segmenter_available():
        pytest.skip("Chưa cài underthesea: không kiểm được hành vi tách từ.")
    yield


def _search_over(monkeypatch, texts: list[str] = CORPUS) -> BM25Search:
    search = BM25Search()
    chunks = [{"chunk_id": str(index), "chunk_index": index, "text": text} for index, text in enumerate(texts)]
    monkeypatch.setattr(search, "_load_chunks", lambda: chunks)
    return search


# ==========================================
# Từ ghép xếp trên khớp âm tiết rời
# ==========================================
def test_compound_word_ranks_above_loose_syllables(monkeypatch) -> None:
    """Đoạn có cụm "học phần" xếp trên đoạn chỉ có "học" và "phần" rời.

    ``LOOSE_DOC`` lặp "học"/"phần" nhiều hơn hẳn ``COMPOUND_DOC``, nên khớp âm tiết thuần
    sẽ đưa ``LOOSE_DOC`` lên đầu. Chỉ khi "học phần" được cộng điểm như một token riêng thì
    ``COMPOUND_DOC`` mới thắng — đó chính là điều tiêu chí này đòi.
    """
    search = _search_over(monkeypatch)

    results = search.search("học phần", top_k=len(CORPUS))

    ids = [result["chunk_id"] for result in results]
    assert ids.index(str(COMPOUND_INDEX)) < ids.index(str(LOOSE_INDEX))
    compound = next(result for result in results if result["chunk_id"] == str(COMPOUND_INDEX))
    loose = next(result for result in results if result["chunk_id"] == str(LOOSE_INDEX))
    assert compound["score"] > loose["score"]
    # Đoạn rời không có từ ghép trong chỉ mục; đoạn kia có.
    assert "học_phần" in search._scorer.idf
    assert "học" in search._scorer.idf and "phần" in search._scorer.idf


def test_query_segmented_differently_still_matches_by_syllables(monkeypatch) -> None:
    target = "đồ án tốt nghiệp là học phần bắt buộc của sinh viên năm cuối"
    search = _search_over(monkeypatch, FILLER + [target])
    target_id = str(len(FILLER))

    # Văn bản tách "đồ án tốt nghiệp" thành một token; câu hỏi tách thành "tốt_nghiệp"
    # và "đồ_án" (khác hẳn), chỉ còn các âm tiết là trùng.
    query_terms = accented_terms("tốt nghiệp đồ án")
    assert "đồ_án_tốt_nghiệp" not in query_terms

    results = search.search("tốt nghiệp đồ án", top_k=3)

    assert results
    assert results[0]["chunk_id"] == target_id


# ==========================================
# Câu không dấu và cờ tắt: hành vi như trước
# ==========================================
def test_unaccented_query_keeps_folded_index_behaviour(monkeypatch) -> None:
    search = _search_over(monkeypatch)

    results = search.search("hoc phi mot tin chi", top_k=3)

    assert results[0]["chunk_id"] == str(TUITION_INDEX)
    assert results[0]["bm25_index"] == "folded"
    assert results[0]["bm25_folded_norm_score"] >= 0.25
    # Chỉ mục bỏ dấu vẫn tách theo âm tiết, không gộp "học phí" thành "hoc_phi".
    assert folded_terms("học phí") == ["hoc", "phi"]


def test_disabling_flag_restores_whitespace_tokenization(monkeypatch) -> None:
    monkeypatch.setattr(settings, "bm25_segmentation_enabled", False)

    assert accented_terms("học phần tự chọn") == ["học", "phần", "tự", "chọn"]
    # Cờ tắt: chưa có kết quả tách từ để lưu vào cột.
    assert tokenized_text("học phần tự chọn") == ""
    # Chỉ mục bỏ dấu không đổi theo cờ.
    assert folded_terms("học phần tự chọn") == ["hoc", "phan", "tu", "chon"]


def test_disabling_flag_reproduces_previous_ranking(monkeypatch) -> None:
    search = _search_over(monkeypatch)
    query = "học phần tự chọn"
    segmented = [(result["chunk_id"], result["score"]) for result in search.search(query, top_k=len(CORPUS))]

    monkeypatch.setattr(settings, "bm25_segmentation_enabled", False)
    plain = [(result["chunk_id"], result["score"]) for result in search.search(query, top_k=len(CORPUS))]

    # Tắt cờ phải dựng lại chỉ mục và cho đúng thứ hạng của cách tách theo khoảng trắng.
    expected = rank_bm25(query, CORPUS, top_k=len(CORPUS))
    assert plain == [(str(index), pytest.approx(score)) for index, score in expected]
    # Bật cờ đổi thứ hạng: đây là cải tiến mà bảng 3.5.3 đo.
    assert segmented != plain


def test_toggling_flag_rebuilds_index_without_restart(monkeypatch) -> None:
    search = _search_over(monkeypatch)

    assert search.search("học phần tự chọn", top_k=1)
    assert search._segmentation is True

    monkeypatch.setattr(settings, "bm25_segmentation_enabled", False)
    assert search.search("học phần tự chọn", top_k=1)
    # Không restart, không hủy cache: chỉ mục tự dựng lại theo cờ.
    assert search._segmentation is False

    monkeypatch.setattr(settings, "bm25_segmentation_enabled", True)
    assert search.search("học phần tự chọn", top_k=1)
    assert search._segmentation is True


# ==========================================
# Cột tokenized_text
# ==========================================
def test_index_uses_stored_tokenized_text(monkeypatch) -> None:
    search = BM25Search()
    chunks = [
        {
            "chunk_id": "stored",
            "chunk_index": 0,
            # search_text cố ý không nhắc tới "học phần": chỉ cột đã lưu mới khớp.
            "text": "quy định chung",
            "search_text": "quy định chung về đào tạo",
            "tokenized_text": "học_phần tự_chọn quy_định chung",
        }
    ]
    chunks += [{"chunk_id": f"f{index}", "chunk_index": index + 1, "text": text} for index, text in enumerate(FILLER)]
    monkeypatch.setattr(search, "_load_chunks", lambda: chunks)

    results = search.search("học phần", top_k=3)

    assert results
    assert results[0]["chunk_id"] == "stored"


def test_index_tokenizes_in_place_when_tokenized_text_is_empty(monkeypatch) -> None:
    target = "sinh viên đăng ký học phần tự chọn theo quy định"
    search = BM25Search()
    chunks = [{"chunk_id": f"f{index}", "chunk_index": index, "text": text} for index, text in enumerate(FILLER)]
    chunks.append(
        {"chunk_id": "old", "chunk_index": len(FILLER), "text": target, "search_text": target, "tokenized_text": ""}
    )
    monkeypatch.setattr(search, "_load_chunks", lambda: chunks)

    results = search.search("học phần tự chọn", top_k=3)

    assert results[0]["chunk_id"] == "old"
    # Đoạn cũ (cột trống) vẫn có từ ghép nhờ tách tại chỗ lúc dựng chỉ mục.
    assert "học_phần" in search._scorer.idf


def test_tokenized_text_holds_compound_tokens() -> None:
    stored = tokenized_text("sinh viên đăng ký học phần tự chọn")

    assert stored
    assert "học_phần" in stored.split()
    assert COMPOUND_JOINER in stored
    # Âm tiết rời không được lưu: bộ dựng chỉ mục tự bung ra.
    assert "học" not in stored.split()


# ==========================================
# Dùng chung với bộ xếp hạng lại heuristic (R9)
# ==========================================
def test_heuristic_rerank_measures_same_term_space_as_bm25(monkeypatch) -> None:
    monkeypatch.setattr(settings, "reranker_vector_weight", 0.0)
    monkeypatch.setattr(settings, "reranker_bm25_weight", 0.0)
    monkeypatch.setattr(settings, "reranker_lexical_weight", 1.0)
    contexts = [
        {"chunk_id": "loose", "text": LOOSE_DOC, "vector_score": 0.5, "bm25_score": 1.0},
        {"chunk_id": "compound", "text": COMPOUND_DOC, "vector_score": 0.5, "bm25_score": 1.0},
    ]

    results = heuristic_rerank("học phần tự chọn", contexts, top_k=2)

    # Từ ghép được cộng điểm như BM25: đoạn có cụm "học phần tự chọn" phủ đủ term của câu.
    assert results[0]["chunk_id"] == "compound"
    assert results[0]["rerank_score"] == pytest.approx(1.0)


def test_reranker_module_no_longer_duplicates_the_tokenizer() -> None:
    from app.retrieval import reranker

    assert not hasattr(reranker, "_tokenize")
    assert not hasattr(reranker, "_tokenize_folded")


# ==========================================
# Thiếu underthesea: cảnh báo và quay về tách theo khoảng trắng
# ==========================================
def test_missing_segmenter_warns_once_and_falls_back(monkeypatch, caplog) -> None:
    real_import = builtins.__import__

    def _blocked_import(name, *args, **kwargs):
        if name == "underthesea" or name.startswith("underthesea."):
            raise ImportError("underthesea không có trong môi trường này")
        return real_import(name, *args, **kwargs)

    monkeypatch.setattr(builtins, "__import__", _blocked_import)
    tokenization.reset_segmenter_cache()

    with caplog.at_level(logging.WARNING, logger="app.retrieval.tokenization"):
        # Thiếu thư viện vẫn gộp cụm miền PTIT: FIXED_WORDS là hằng số, không cần underthesea.
        # Mất "học phần" ở đây sẽ âm thầm làm hỏng đúng cải tiến mà tách từ muốn có.
        assert accented_terms("học phần tự chọn") == [
            "học_phần", "học", "phần", "tự_chọn", "tự", "chọn",
        ]
        assert accented_terms("học phần")[0] == "học_phần"

    warnings = [record for record in caplog.records if record.levelno == logging.WARNING]
    assert len(warnings) == 1
    assert "underthesea" in warnings[0].getMessage()


def test_missing_segmenter_does_not_break_bm25_search(monkeypatch) -> None:
    real_import = builtins.__import__

    def _blocked_import(name, *args, **kwargs):
        if name == "underthesea" or name.startswith("underthesea."):
            raise ImportError("underthesea không có trong môi trường này")
        return real_import(name, *args, **kwargs)

    monkeypatch.setattr(builtins, "__import__", _blocked_import)
    tokenization.reset_segmenter_cache()
    search = _search_over(monkeypatch)

    results = search.search("học phí tín chỉ", top_k=2)

    # Khởi động không sập, kết quả vẫn theo cách tách theo khoảng trắng.
    assert results[0]["chunk_id"] == str(TUITION_INDEX)
    assert not segmenter_available()


def test_segmenter_failure_at_call_time_falls_back(monkeypatch, caplog) -> None:
    def _boom(*args, **kwargs):
        raise RuntimeError("mô hình hỏng")

    tokenization.reset_segmenter_cache()
    assert segmenter_available()
    monkeypatch.setattr(tokenization, "_segmenter", _boom)

    with caplog.at_level(logging.WARNING, logger="app.retrieval.tokenization"):
        # Tách lỗi lúc gọi vẫn giữ cụm miền PTIT: chỉ mất phần gộp của thư viện.
        assert accented_terms("học phần")[0] == "học_phần"

    assert any("underthesea" in record.getMessage() for record in caplog.records)
