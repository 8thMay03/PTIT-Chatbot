"""Thứ tự ưu tiên đoạn: văn bản chính thức là khóa phụ, đối tượng áp dụng là khóa chính."""

from __future__ import annotations

from datetime import date

import pytest

from app.core.config import settings
from app.retrieval.audience import prioritize
from app.retrieval.priority import official_loader, order_contexts


def _chunk(chunk_id: str, **extra) -> dict:
    return {"chunk_id": chunk_id, "document_id": extra.pop("document_id", f"doc-{chunk_id}"), **extra}


def ids(contexts: list[dict]) -> list[str]:
    return [item["chunk_id"] for item in contexts]


def test_official_chunks_go_before_unofficial_at_equal_relevance() -> None:
    contexts = [_chunk("a", is_official=False), _chunk("b", is_official=True)]

    assert ids(order_contexts(contexts, official=True, audience=False)) == ["b", "a"]


def test_official_sort_is_stable_within_each_group() -> None:
    contexts = [
        _chunk("u1", is_official=False),
        _chunk("o1", is_official=True),
        _chunk("u2", is_official=False),
        _chunk("o2", is_official=True),
    ]

    assert ids(order_contexts(contexts, official=True, audience=False)) == ["o1", "o2", "u1", "u2"]


def test_missing_official_flag_counts_as_official() -> None:
    """Kho cũ và fake store trong test không có cờ: ưu tiên phải là no-op."""
    contexts = [_chunk("no-flag"), _chunk("official", is_official=True)]

    assert order_contexts(contexts, official=True, audience=False) == contexts


def test_unofficial_chunks_are_never_dropped() -> None:
    contexts = [_chunk("a", is_official=False), _chunk("b", is_official=True)]

    assert set(ids(order_contexts(contexts, official=True, audience=False))) == {"a", "b"}


def test_turning_everything_off_returns_the_same_list() -> None:
    contexts = [_chunk("a", is_official=False), _chunk("b", is_official=True)]

    assert order_contexts(contexts, official=False, audience=False) is contexts


def test_audience_priority_wins_over_official_priority() -> None:
    """Đoạn chính thức nhưng sai khóa phải đứng SAU đoạn không chính thức đúng khóa.

    Đây là ràng buộc cốt lõi: đối tượng áp dụng quyết định quy định có hiệu lực với người hỏi,
    còn "chính thức" chỉ là mức tin cậy của nguồn.
    """
    contexts = [
        _chunk("official-wrong", is_official=True, audience_match="mismatch"),
        _chunk("unofficial-right", is_official=False, audience_match="match"),
    ]

    assert ids(order_contexts(contexts, official=True, audience=True)) == [
        "unofficial-right",
        "official-wrong",
    ]


def test_both_priorities_compose_without_dropping_chunks() -> None:
    contexts = [
        _chunk("unofficial-mismatch", is_official=False, audience_match="mismatch"),
        _chunk("official-mismatch", is_official=True, audience_match="mismatch"),
        _chunk("unofficial-match", is_official=False, audience_match="match"),
        _chunk("official-match", is_official=True, audience_match="match"),
    ]

    ordered = ids(order_contexts(contexts, official=True, audience=True))

    assert len(ordered) == 4
    assert ordered[:2] == ["official-match", "unofficial-match"]
    assert set(ordered[2:]) == {"official-mismatch", "unofficial-mismatch"}


def test_empty_list_is_returned_untouched() -> None:
    assert order_contexts([], official=True, audience=True) == []


def test_official_loader_attaches_flags_from_one_batch_lookup() -> None:
    calls: list[list[str]] = []

    def fetch(document_ids: list[str]) -> dict[str, bool]:
        calls.append(document_ids)
        return {"doc-a": False, "doc-b": True}

    contexts = [_chunk("a", document_id="doc-a"), _chunk("b", document_id="doc-b")]

    official_loader(fetch)(contexts)

    assert calls == [["doc-a", "doc-b"]]
    assert [item["is_official"] for item in contexts] == [False, True]


def test_official_loader_leaves_unknown_documents_unlabelled() -> None:
    contexts = [_chunk("a", document_id="doc-missing")]

    official_loader(lambda ids: {})(contexts)

    assert "is_official" not in contexts[0]


@pytest.mark.parametrize("enabled", [True, False])
def test_audience_prioritize_follows_the_official_flag(monkeypatch, enabled) -> None:
    """`audience.prioritize` là đường duy nhất rag_chain dùng: phải theo cờ cấu hình."""
    monkeypatch.setattr(settings, "official_priority_enabled", enabled)
    # Thứ tự vào cố ý để đoạn không chính thức đứng trước, nên cờ bật/tắt phải đổi kết quả.
    contexts = [
        _chunk("unofficial", is_official=False, audience_match="general"),
        _chunk("official", is_official=True, audience_match="general"),
    ]

    assert ids(prioritize(contexts)) == (["official", "unofficial"] if enabled else ["unofficial", "official"])


def test_audience_prioritize_sinks_mismatch_below_official_groups(monkeypatch) -> None:
    monkeypatch.setattr(settings, "official_priority_enabled", True)
    contexts = [
        _chunk("mismatch", is_official=True, audience_match="mismatch"),
        _chunk("unofficial-general", is_official=False, audience_match="general"),
    ]

    assert ids(prioritize(contexts)) == ["unofficial-general", "mismatch"]


class _StubStore:
    """Vector store giả: trả đúng danh sách đoạn, chỉ cần `session_factory` để gắn cờ chính thức."""

    collection_name = "stub"

    def __init__(self, session_factory, results: list[dict]) -> None:
        self.session_factory = session_factory
        self._results = results

    def search(self, query_embedding, top_k, dataset_ids=None, **kwargs):
        return [dict(item) for item in self._results]

    def reset(self) -> None:
        pass

    def add(self, chunks, embeddings) -> None:
        pass

    def delete(self, ids) -> None:
        pass


def test_retriever_attaches_official_flags_from_the_database(monkeypatch) -> None:
    """Cờ chính thức phải đến được context dict, và đổi thứ tự khi hai đoạn cùng mức liên quan."""
    from sqlalchemy import create_engine
    from sqlalchemy.orm import sessionmaker
    from sqlalchemy.pool import StaticPool

    from app.db.models import Base, Dataset, Document
    from app.retrieval.retriever import Retriever

    engine = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool, future=True
    )
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, autoflush=False, autocommit=False, future=True)
    with factory() as session:
        session.add(Dataset(id="ds", name="Nhom"))
        session.add_all(
            [
                Document(
                    id="doc-unofficial",
                    dataset_id="ds",
                    source_path="data/a.md",
                    title="Thông báo",
                    content_hash="a",
                    is_official=False,
                    issued_date=date(2026, 1, 1),
                ),
                Document(
                    id="doc-official",
                    dataset_id="ds",
                    source_path="data/b.md",
                    title="Quy chế",
                    content_hash="b",
                    is_official=True,
                    issued_date=date(2026, 1, 1),
                ),
            ]
        )
        session.commit()
    results = [
        {"chunk_id": "u", "document_id": "doc-unofficial", "chunk_index": 0, "text": "thông báo"},
        {"chunk_id": "o", "document_id": "doc-official", "chunk_index": 1, "text": "quy chế"},
    ]
    monkeypatch.setattr(settings, "retrieval_mode", "vector")
    monkeypatch.setattr(settings, "official_priority_enabled", True)
    retriever = Retriever(vector_store=_StubStore(factory, results), keyword_search=None)

    contexts = retriever.retrieve("học phí", top_k=2)

    assert [item["chunk_id"] for item in contexts] == ["o", "u"]
    assert [item["is_official"] for item in contexts] == [True, False]


def test_retriever_keeps_order_when_the_flag_is_off(monkeypatch) -> None:
    from sqlalchemy import create_engine
    from sqlalchemy.orm import sessionmaker
    from sqlalchemy.pool import StaticPool

    from app.db.models import Base, Dataset, Document
    from app.retrieval.retriever import Retriever

    engine = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool, future=True
    )
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, autoflush=False, autocommit=False, future=True)
    with factory() as session:
        session.add(Dataset(id="ds", name="Nhom"))
        session.add_all(
            [
                Document(
                    id="doc-unofficial",
                    dataset_id="ds",
                    source_path="data/a.md",
                    title="Thông báo",
                    content_hash="a",
                    is_official=False,
                    issued_date=date(2026, 1, 1),
                ),
                Document(
                    id="doc-official",
                    dataset_id="ds",
                    source_path="data/b.md",
                    title="Quy chế",
                    content_hash="b",
                    is_official=True,
                    issued_date=date(2026, 1, 1),
                ),
            ]
        )
        session.commit()
    results = [
        {"chunk_id": "u", "document_id": "doc-unofficial", "chunk_index": 0, "text": "thông báo"},
        {"chunk_id": "o", "document_id": "doc-official", "chunk_index": 1, "text": "quy chế"},
    ]
    monkeypatch.setattr(settings, "retrieval_mode", "vector")
    monkeypatch.setattr(settings, "official_priority_enabled", False)
    retriever = Retriever(vector_store=_StubStore(factory, results), keyword_search=None)

    assert [item["chunk_id"] for item in retriever.retrieve("học phí", top_k=2)] == ["u", "o"]


# ==========================================
# Ưu tiên chính thức phải sống sót qua bước xếp hạng lại (ticket 09)
# ==========================================


class _RankingReranker:
    """Reranker giả: xếp theo ``rerank_score`` đã gắn sẵn trên từng đoạn.

    Mô phỏng reranker thật (sắp giảm dần theo điểm, **không** biết gì tới văn bản chính thức),
    đúng là chỗ làm mất thứ tự ưu tiên.
    """

    def __init__(self) -> None:
        self.received: list[str] = []

    def rerank(self, query: str, contexts: list[dict], top_k: int) -> list[dict]:
        self.received = ids(contexts)
        ranked = sorted(contexts, key=lambda item: -float(item.get("rerank_score", 0.0)))
        return [dict(item) for item in ranked[:top_k]]


def _priority_chain(contexts: list[dict]) -> tuple[object, _RankingReranker]:
    from app.generation.query_rewriter import VietnameseQueryRewriter
    from app.generation.rag_chain import RagChain

    class _StaticRetriever:
        def retrieve(self, question, top_k, dataset_ids=None):
            return [dict(context) for context in contexts]

    class _FixedRewriter(VietnameseQueryRewriter):
        def rewrite(self, question, history=None, budget=None, correction=None, normalize=True):
            return question

    class _SingleQuery:
        def generate(self, query, budget=None):
            return [query]

    reranker = _RankingReranker()
    chain = RagChain(
        retriever_=_StaticRetriever(),
        query_rewriter=_FixedRewriter(),
        multi_query_generator=_SingleQuery(),
        reranker=reranker,
    )
    return chain, reranker


def test_official_priority_holds_after_reranking_without_any_audience_labels(monkeypatch) -> None:
    """Kho chưa khai báo ``audiences`` (trường hợp phổ biến): ưu tiên chính thức vẫn phải chạy.

    Reranker xếp theo điểm nên đẩy đoạn không chính thức lên; bước ưu tiên sau đó phải kéo đoạn
    chính thức về trước. Trước khi sửa, nhánh "không có đoạn sai đối tượng" trả thẳng kết quả
    rerank nên ``OFFICIAL_PRIORITY_ENABLED`` không có tác dụng gì ở cấu hình mặc định.
    """
    monkeypatch.setattr(settings, "official_priority_enabled", True)
    monkeypatch.setattr(settings, "reranker_enabled", True)
    contexts = [
        {**_chunk("official", is_official=True, vector_score=0.9, bm25_norm_score=0.9), "rerank_score": -2.0},
        {**_chunk("unofficial", is_official=False, vector_score=0.9, bm25_norm_score=0.9), "rerank_score": 3.0},
    ]
    chain, _ = _priority_chain(contexts)

    result = chain.retrieve_context("học phí một tín chỉ", top_k=2)

    assert ids(result["contexts"]) == ["official", "unofficial"]


def test_official_priority_off_keeps_the_reranker_order(monkeypatch) -> None:
    monkeypatch.setattr(settings, "official_priority_enabled", False)
    monkeypatch.setattr(settings, "reranker_enabled", True)
    contexts = [
        {**_chunk("official", is_official=True, vector_score=0.9, bm25_norm_score=0.9), "rerank_score": -2.0},
        {**_chunk("unofficial", is_official=False, vector_score=0.9, bm25_norm_score=0.9), "rerank_score": 3.0},
    ]
    chain, _ = _priority_chain(contexts)

    result = chain.retrieve_context("học phí một tín chỉ", top_k=2)

    assert ids(result["contexts"]) == ["unofficial", "official"]


def test_official_priority_holds_when_the_reranker_is_disabled(monkeypatch) -> None:
    """Nhánh không xếp hạng lại (Bảng 2.25 tắt reranker) cũng phải ưu tiên văn bản chính thức."""
    monkeypatch.setattr(settings, "official_priority_enabled", True)
    monkeypatch.setattr(settings, "reranker_enabled", False)
    # Vào danh sách theo thứ tự điểm: đoạn không chính thức đứng trước, cùng mức liên quan.
    contexts = [
        _chunk("unofficial", is_official=False, vector_score=0.9, bm25_norm_score=0.9),
        _chunk("official", is_official=True, vector_score=0.9, bm25_norm_score=0.9),
    ]
    chain, _ = _priority_chain(contexts)

    result = chain.retrieve_context("học phí một tín chỉ", top_k=2)

    assert ids(result["contexts"]) == ["official", "unofficial"]


def test_audience_priority_still_outranks_official_priority_after_reranking(monkeypatch) -> None:
    """Khóa chính vẫn là đối tượng: đoạn chính thức sai khóa đứng sau đoạn không chính thức đúng khóa."""
    monkeypatch.setattr(settings, "official_priority_enabled", True)
    monkeypatch.setattr(settings, "reranker_enabled", True)
    contexts = [
        {
            **_chunk("official-mismatch", is_official=True, audience_match="mismatch", vector_score=0.9),
            "rerank_score": 3.0,
        },
        {
            **_chunk("unofficial-match", is_official=False, audience_match="match", vector_score=0.9),
            "rerank_score": 1.0,
        },
    ]
    chain, _ = _priority_chain(contexts)

    result = chain.retrieve_context("học phí một tín chỉ", top_k=2)

    assert ids(result["contexts"]) == ["unofficial-match", "official-mismatch"]


# ==========================================
# Ưu tiên chính thức không được đổi tập đoạn khi có đoạn sai đối tượng
# ==========================================
#
# Có đoạn sai đối tượng thì các nhánh lấy trọn tập để đối tượng kéo đoạn đúng khóa vào. Nếu sắp
# cả hai khóa rồi mới cắt, đoạn không chính thức đứng trong top_k bị đoạn chính thức hạng thấp hơn
# đẩy ra. Bộ đoạn chung: "unofficial" xếp hạng 1, "official-a" hạng 2, "mismatch" hạng 3,
# "official-b" hạng 4; với top_k=2 tập đúng là {unofficial, official-a}.


def _mixed_set() -> list[dict]:
    return [
        {**_chunk("unofficial", is_official=False, audience_match="general", vector_score=0.9), "rerank_score": 4.0},
        {**_chunk("official-a", is_official=True, audience_match="general", vector_score=0.9), "rerank_score": 3.0},
        {**_chunk("mismatch", is_official=True, audience_match="mismatch", vector_score=0.9), "rerank_score": 2.0},
        {**_chunk("official-b", is_official=True, audience_match="general", vector_score=0.9), "rerank_score": 1.0},
    ]


def test_prioritized_cut_keeps_an_unofficial_chunk_inside_top_k(monkeypatch) -> None:
    from app.retrieval.audience import prioritized_cut

    monkeypatch.setattr(settings, "official_priority_enabled", True)

    assert ids(prioritized_cut(_mixed_set(), 2)) == ["official-a", "unofficial"]


def test_prioritized_cut_still_pulls_a_matching_chunk_in_from_outside_top_k(monkeypatch) -> None:
    from app.retrieval.audience import prioritized_cut

    monkeypatch.setattr(settings, "official_priority_enabled", True)
    contexts = [
        _chunk("mismatch", is_official=True, audience_match="mismatch"),
        _chunk("general", is_official=False, audience_match="general"),
    ]

    assert ids(prioritized_cut(contexts, 1)) == ["general"]


def test_retriever_keeps_an_unofficial_chunk_when_the_set_has_a_mismatch(monkeypatch) -> None:
    from app.retrieval.audience import AudienceTarget
    from app.retrieval.retriever import Retriever

    labels = {item["chunk_id"]: item for item in _mixed_set()}

    def official_annotator(contexts: list[dict]) -> list[dict]:
        for context in contexts:
            context["is_official"] = labels[context["chunk_id"]]["is_official"]
        return contexts

    def audience_loader(contexts: list[dict]) -> dict[str, list[dict]]:
        # Chỉ tài liệu của "mismatch" khai báo đối tượng, và là khóa khác người hỏi.
        return {"doc-mismatch": [{"cohort": "K20", "major": None, "chunk_id": None}]}

    results = [
        {"chunk_id": key, "document_id": f"doc-{key}", "chunk_index": index, "text": key}
        for index, key in enumerate(labels)
    ]
    monkeypatch.setattr(settings, "retrieval_mode", "vector")
    monkeypatch.setattr(settings, "official_priority_enabled", True)
    monkeypatch.setattr(settings, "audience_priority_enabled", True)
    retriever = Retriever(
        vector_store=_StubStore(None, results),
        keyword_search=None,
        audience_loader=audience_loader,
        official_annotator=official_annotator,
    )

    contexts = retriever.retrieve("học phí", top_k=2, audience=AudienceTarget(cohorts=frozenset({"D22"})))

    assert ids(contexts) == ["official-a", "unofficial"]


@pytest.mark.parametrize("reranker_enabled", [True, False])
def test_rag_chain_keeps_an_unofficial_chunk_when_the_set_has_a_mismatch(monkeypatch, reranker_enabled) -> None:
    monkeypatch.setattr(settings, "official_priority_enabled", True)
    monkeypatch.setattr(settings, "reranker_enabled", reranker_enabled)
    chain, _ = _priority_chain(_mixed_set())

    result = chain.retrieve_context("học phí một tín chỉ", top_k=2)

    assert ids(result["contexts"]) == ["official-a", "unofficial"]


def test_fused_variants_keep_an_unofficial_chunk_when_the_set_has_a_mismatch(monkeypatch) -> None:
    from app.generation.rag_chain import _fuse_prioritized

    monkeypatch.setattr(settings, "official_priority_enabled", True)

    assert ids(_fuse_prioritized([_mixed_set()], 2)) == ["official-a", "unofficial"]


def test_merged_sub_queries_keep_an_unofficial_chunk_when_the_set_has_a_mismatch(monkeypatch) -> None:
    from app.generation.rag_chain import _merge_prioritized

    monkeypatch.setattr(settings, "official_priority_enabled", True)
    first, second = _mixed_set()[:2], _mixed_set()[2:]

    # Round-robin: unofficial, mismatch, official-a, official-b → đối tượng đẩy mismatch xuống.
    assert ids(_merge_prioritized([first, second], 2)) == ["official-a", "unofficial"]


def test_sub_query_sets_are_not_reordered_by_official_before_the_round_robin(monkeypatch) -> None:
    """Ưu tiên chính thức trong từng ý trước khi trộn sẽ quyết định đoạn nào còn suất round-robin."""
    from app.generation.rag_chain import _merge_prioritized
    from app.retrieval.audience import audience_first

    monkeypatch.setattr(settings, "official_priority_enabled", True)
    first = [_chunk("first-unofficial", is_official=False), _chunk("first-official", is_official=True)]
    second = [_chunk("second-official", is_official=True), _chunk("second-other", is_official=True)]

    merged = _merge_prioritized([audience_first(first), audience_first(second)], 2)

    assert ids(merged) == ["second-official", "first-unofficial"]
