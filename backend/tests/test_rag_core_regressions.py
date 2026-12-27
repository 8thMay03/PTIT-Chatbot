"""Những lỗi phát hiện khi rà lõi RAG (A1 ticket 14) — mỗi mục một test chứng minh ngược.

Mỗi test ở đây đỏ trên mã cũ và xanh sau khi sửa; chúng ghi lại *hành vi quan sát được* chứ
không phải chi tiết cài đặt, nên lần sau đổi cách làm bên trong vẫn kiểm được.
"""

from __future__ import annotations

import threading
from datetime import date

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.config import settings
from app.db.models import Base, Dataset, Document
from app.retrieval import tokenization
from app.retrieval.bm25 import BM25Search


# ==========================================
# Mục 2 — tắt BM25_SEGMENTATION_ENABLED phải về đúng RAG cơ bản
# ==========================================


def test_turning_segmentation_off_ignores_stored_tokenized_text(monkeypatch) -> None:
    """Tắt cờ: chỉ mục phải tách lại tại chỗ, không đọc cột ``tokenized_text`` đã tách từ.

    Nếu chỉ mục vẫn dựng từ cột đã tách từ trong khi câu hỏi tách theo khoảng trắng, hai bên ở
    hai không gian token khác nhau (`học_phần` so với `học`+`phần`) và số đo "tắt" ở bảng 3.5.3
    không còn là số của RAG cơ bản.
    """
    monkeypatch.setattr(settings, "bm25_segmentation_enabled", True)
    stored = tokenization.tokenized_text("Học phần bắt buộc của ngành CNTT")
    assert stored and "_" in stored  # bản đã tách từ, có từ ghép

    monkeypatch.setattr(settings, "bm25_segmentation_enabled", False)
    terms = BM25Search._accented_document_terms({"tokenized_text": stored}, "Học phần bắt buộc")

    # Đúng cách tách cũ: âm tiết rời, không có token từ ghép.
    assert terms == ["học", "phần", "bắt", "buộc"]
    assert terms == tokenization.accented_terms("Học phần bắt buộc")


def test_segmentation_on_still_uses_the_stored_column(monkeypatch) -> None:
    monkeypatch.setattr(settings, "bm25_segmentation_enabled", True)
    stored = tokenization.tokenized_text("Học phần bắt buộc")

    terms = BM25Search._accented_document_terms({"tokenized_text": stored}, "khác hoàn toàn")

    assert tokenization.COMPOUND_JOINER in " ".join(terms)


# ==========================================
# Mục 3 — ưu tiên văn bản chính thức là sắp xếp, không phải bộ lọc
# ==========================================


def _corpus_with_official_flags() -> tuple[sessionmaker, list[dict]]:
    engine = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool, future=True
    )
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, autoflush=False, autocommit=False, future=True)
    with factory() as session:
        session.add(Dataset(id="ds", name="N"))
        session.add_all(
            [
                Document(
                    id="d-unofficial",
                    dataset_id="ds",
                    source_path="a.md",
                    title="Thông báo",
                    content_hash="a",
                    is_official=False,
                    issued_date=date(2026, 1, 1),
                ),
                Document(
                    id="d-official",
                    dataset_id="ds",
                    source_path="b.md",
                    title="Quy chế",
                    content_hash="b",
                    is_official=True,
                    issued_date=date(2026, 1, 1),
                ),
            ]
        )
        session.commit()
    # Hạng 1 là đoạn **không** chính thức nhưng liên quan nhất.
    results = [
        {"chunk_id": "best-unofficial", "document_id": "d-unofficial", "chunk_index": 0, "text": "đúng nhất"},
        {"chunk_id": "official-2", "document_id": "d-official", "chunk_index": 1, "text": "quy chế"},
        {"chunk_id": "official-3", "document_id": "d-official", "chunk_index": 2, "text": "quy chế 2"},
    ]
    return factory, results


class _Store:
    collection_name = "stub"

    def __init__(self, factory, results: list[dict]) -> None:
        self.session_factory = factory
        self._results = results

    def search(self, query_embedding, top_k, dataset_ids=None, **kwargs):
        return [dict(item) for item in self._results[:top_k]]

    def reset(self) -> None:
        pass

    def add(self, chunks, embeddings) -> None:
        pass

    def delete(self, ids) -> None:
        pass


def _retriever_with(results: list[dict], factory):
    from app.retrieval.retriever import Retriever

    class _Embedding:
        def embed_query(self, texts):
            return [[0.0] for _ in texts]

        def embed(self, texts):
            return [[0.0] for _ in texts]

    return Retriever(
        embedding_model=_Embedding(),
        vector_store=_Store(factory, results),
        keyword_search=None,
        audience_loader=lambda contexts: {},
    )


def test_official_priority_keeps_the_top_relevance_chunk(monkeypatch) -> None:
    """Đoạn không chính thức hạng 1 **không** được biến mất khi bật ưu tiên chính thức.

    Trước khi sửa, ưu tiên chạy trên cả tập ứng viên rồi mới cắt ``top_k``, nên nó hoạt động
    như bộ lọc: đoạn liên quan nhất (không chính thức) bị đẩy ra ngoài top_k và mất hẳn. Spec
    (ticket 09) nói rõ đây là sắp xếp ổn định, không lọc.
    """
    factory, results = _corpus_with_official_flags()
    monkeypatch.setattr(settings, "retrieval_mode", "vector")
    monkeypatch.setattr(settings, "official_priority_enabled", True)
    retriever = _retriever_with(results, factory)

    selected = retriever.retrieve("học phí", top_k=2)

    ids = [context["chunk_id"] for context in selected]
    assert len(selected) == 2
    assert "best-unofficial" in ids, "đoạn hạng 1 không được bị lọc mất"
    # Trong hai đoạn được chọn, đoạn chính thức đứng trước (ưu tiên là sắp xếp).
    assert ids[0] == "official-2"


def test_official_priority_off_keeps_the_ranking_order(monkeypatch) -> None:
    factory, results = _corpus_with_official_flags()
    monkeypatch.setattr(settings, "retrieval_mode", "vector")
    monkeypatch.setattr(settings, "official_priority_enabled", False)
    retriever = _retriever_with(results, factory)

    assert [context["chunk_id"] for context in retriever.retrieve("học phí", top_k=2)] == [
        "best-unofficial",
        "official-2",
    ]


def test_retrieval_hit_rate_is_not_dragged_down_by_official_priority(monkeypatch) -> None:
    """Hệ quả đo được: ưu tiên không được làm mất đoạn đúng khỏi kết quả truy xuất.

    Đây là lý do lỗi này ảnh hưởng số đo chứ không chỉ thứ tự câu trả lời: ``evaluation``
    chế độ ``hybrid`` gọi thẳng ``Retriever.retrieve``.
    """
    factory, results = _corpus_with_official_flags()
    monkeypatch.setattr(settings, "retrieval_mode", "vector")
    monkeypatch.setattr(settings, "official_priority_enabled", True)
    retriever = _retriever_with(results, factory)

    for top_k in (1, 2, 3):
        assert "best-unofficial" in {c["chunk_id"] for c in retriever.retrieve("học phí", top_k=top_k)}


# ==========================================
# Mục 9 — truy vấn DB của BM25 không được giữ khóa chỉ mục
# ==========================================


def test_bm25_search_does_not_hold_the_index_lock_during_the_db_query(monkeypatch) -> None:
    """Hai lượt tìm đồng thời không xếp hàng sau truy vấn trạng thái tài liệu của nhau."""
    index = BM25Search()
    barrier = threading.Barrier(2, timeout=5)
    in_db_query = threading.Semaphore(2)

    monkeypatch.setattr(settings, "bm25_segmentation_enabled", False)
    monkeypatch.setattr(BM25Search, "_load_chunks", classmethod(lambda cls, strategy=None: [
        {"chunk_id": "c1", "document_id": "d1", "chunk_index": 0, "text": "học phí", "search_text": "học phí",
         "dataset_id": "ds", "document_status": "active", "expiry_date": None},
    ]))

    def slow_inactive_lookup(self, chunks):
        # Nếu khóa chỉ mục vẫn bị giữ, lượt thứ hai không bao giờ tới được đây cùng lúc.
        in_db_query.acquire(timeout=0.1)
        try:
            barrier.wait()
        except threading.BrokenBarrierError:
            raise AssertionError("Lượt tìm thứ hai bị chặn: truy vấn DB đang giữ khóa chỉ mục")
        finally:
            in_db_query.release()
        return set()

    monkeypatch.setattr(BM25Search, "_inactive_document_ids", slow_inactive_lookup)

    results: list[list[dict]] = []
    threads = [
        threading.Thread(target=lambda: results.append(index.search("học phí", top_k=1)))
        for _ in range(2)
    ]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=10)
        assert not thread.is_alive(), "lượt tìm không kết thúc: khóa bị giữ suốt truy vấn DB"

    assert len(results) == 2
