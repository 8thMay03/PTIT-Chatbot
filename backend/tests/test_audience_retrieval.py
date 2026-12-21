"""QT4 — ưu tiên đoạn đúng khóa, ngành khi truy xuất (task 2026-12-11-qt4-audience-retrieval).

Bao gồm: chuẩn hóa khóa, nhận diện khóa trong câu hỏi, mức khớp của một đoạn, `Retriever` nhận
đích so khớp, và các nhánh cắt top_k của `RagChain` (đa truy vấn, phân rã, có/không reranker).
"""

from __future__ import annotations

import pytest

from app.core.config import settings
from app.generation.query_rewriter import VietnameseQueryRewriter
from app.generation.rag_chain import RagChain
from app.retrieval.audience import (
    AudienceTarget,
    UserContext,
    annotate,
    build_target,
    classify,
    effective_rows,
    load_audiences,
    normalize_cohort,
    prioritize,
    query_cohorts,
)
from app.retrieval.retriever import Retriever

# ==========================================
# AC-02: chuẩn hóa khóa, quy ước audiences, mức khớp
# ==========================================


@pytest.mark.parametrize(
    "value, expected",
    [
        ("D21", "D21"),
        ("d21", "D21"),
        ("K21", "D21"),
        ("k2021", "D21"),
        ("D2021", "D21"),
        ("2021", "D21"),
        ("21", "D21"),
        (" D 21 ", "D21"),
        ("KHOA21", "KHOA21"),
        (None, None),
        ("", None),
        ("   ", None),
    ],
)
def test_normalize_cohort(value, expected) -> None:
    assert normalize_cohort(value) == expected


def test_chunk_level_rows_override_document_level_rows() -> None:
    context = {"chunk_id": "c1", "document_id": "d1"}
    rows = [
        {"chunk_id": None, "cohort": "D21", "major": None},
        {"chunk_id": "c1", "cohort": "D22", "major": "AT"},
    ]
    assert effective_rows(context, rows) == [rows[1]]


def test_chunk_level_row_matched_through_matched_child_ids() -> None:
    # Bản đại diện là đoạn con tốt nhất; dòng audiences có thể gắn trên đoạn con khác.
    context = {"chunk_id": "p1::child-1", "document_id": "d1", "matched_child_ids": ["p1::child-0", "p1::child-1"]}
    rows = [
        {"chunk_id": None, "cohort": "D21", "major": None},
        {"chunk_id": "p1::child-0", "cohort": "D24", "major": None},
    ]
    assert effective_rows(context, rows) == [rows[1]]


def test_rows_of_other_chunks_do_not_apply() -> None:
    context = {"chunk_id": "c1", "document_id": "d1"}
    rows = [
        {"chunk_id": "c2", "cohort": "D24", "major": None},
        {"chunk_id": None, "cohort": None, "major": "CN"},
    ]
    assert effective_rows(context, rows) == [rows[1]]


def _row(cohort: str | None, major: str | None, chunk_id: str | None = None) -> dict:
    return {"chunk_id": chunk_id, "cohort": cohort, "major": major}


def test_classify_follows_audience_conventions() -> None:
    context = {"chunk_id": "c1", "document_id": "d1"}
    student = AudienceTarget(cohorts=frozenset({"D21"}), major="CN")

    # Không có dòng nào (tài liệu không khai báo đối tượng) → áp dụng chung.
    assert classify(context, [], student) == "general"
    # Dòng để trống cả hai trường → mọi đối tượng.
    assert classify(context, [_row(None, None)], student) == "general"
    # Khớp cả khóa và ngành.
    assert classify(context, [_row("D21", "CN")], student) == "match"
    # Khớp khóa, ngành rỗng → vẫn là khớp (có trường khác rỗng bằng nhau).
    assert classify(context, [_row("d21", None)], student) == "match"
    # Khớp ngành, khóa rỗng: ngành là trường cả hai bên cùng khác rỗng và bằng nhau → match.
    assert classify(context, [_row(None, "CN")], student) == "match"
    # Ngành khác → không áp dụng.
    assert classify(context, [_row(None, "AT")], student) == "mismatch"
    # Khóa khác nhưng ngành rỗng thì dòng vẫn chỉ áp riêng khóa đó → không áp dụng.
    assert classify(context, [_row("D22", None)], student) == "mismatch"
    # Nhiều dòng: mức tốt nhất thắng.
    assert classify(context, [_row("D22", None), _row(None, None)], student) == "general"
    assert classify(context, [_row("D22", None), _row("D21", "CN")], student) == "match"
    # Dòng chung đứng TRƯỚC dòng khớp không được che mất "match" (bậc classify khác bậc sắp xếp).
    assert classify(context, [_row(None, None), _row("D21", "CN")], student) == "match"
    assert classify(context, [_row(None, None), _row("D21", None)], student) == "match"
    assert classify(context, [_row(None, None), _row(None, "CN")], student) == "match"
    # Đích rỗng hẳn một trường: trường đó luôn qua nhưng không tạo "match".
    major_only = AudienceTarget(cohorts=frozenset(), major="CN")
    assert classify(context, [_row("D21", None)], major_only) == "general"
    assert classify(context, [_row(None, "CN")], major_only) == "match"
    assert classify(context, [_row(None, "AT")], major_only) == "mismatch"


def test_classify_match_wins_over_general_regardless_of_row_order() -> None:
    """AC-02 (match > general > mismatch) phải đúng với cả hai thứ tự dòng trong bảng."""
    context = {"chunk_id": "c1", "document_id": "d1"}
    student = AudienceTarget(cohorts=frozenset({"D21"}), major="CN")
    general_row = _row(None, None)
    matching_row = _row("D21", "CN")

    assert classify(context, [general_row, matching_row], student) == "match"
    assert classify(context, [matching_row, general_row], student) == "match"
    # Dòng qua nhờ trường rỗng ("general") rồi mới tới dòng khớp: vẫn là "match".
    cohort_only = AudienceTarget(cohorts=frozenset({"D21"}), major=None)
    general_row = _row(None, "CN")  # trường đích rỗng (ngành) nên chỉ là "general"
    assert classify(context, [general_row, _row("D21", None)], cohort_only) == "match"
    assert classify(context, [_row("D21", None), general_row], cohort_only) == "match"
    # Không có dòng khớp nào thì thứ tự không đổi kết quả.
    assert classify(context, [_row(None, None), _row("D22", None)], student) == "general"
    assert classify(context, [_row("D22", None), _row(None, None)], student) == "general"
    # Chỉ có mismatch thì vẫn là mismatch, không phụ thuộc thứ tự.
    assert classify(context, [_row("D22", None), _row("D21", "AT")], student) == "mismatch"
    assert classify(context, [_row("D21", "AT"), _row("D22", None)], student) == "mismatch"


def test_classify_uses_effective_rows_level() -> None:
    context = {"chunk_id": "c1", "document_id": "d1"}
    student = AudienceTarget(cohorts=frozenset({"D24"}), major="CN")
    # Dòng cấp tài liệu khớp nhưng dòng cấp đoạn (D22) thay thế nó → không áp dụng.
    rows = [_row("D24", "CN"), _row("D22", None, chunk_id="c1")]
    assert classify(context, rows, student) == "mismatch"


def test_annotate_adds_match_level_and_effective_rows() -> None:
    contexts = [{"chunk_id": "c1", "document_id": "d1"}, {"chunk_id": "c2", "document_id": "d2"}]
    rows = {"d1": [_row("D21", None)]}
    annotate(contexts, rows, AudienceTarget(cohorts=frozenset({"D21"}), major=None))
    assert contexts[0]["audience_match"] == "match"
    assert contexts[0]["audiences"] == [{"cohort": "D21", "major": None, "level": "document"}]
    # Tài liệu không có dòng nào.
    assert contexts[1]["audience_match"] == "general"
    assert contexts[1]["audiences"] == []


def test_prioritize_is_stable_and_keeps_match_below_equal_general() -> None:
    contexts = [
        {"chunk_id": "m1", "audience_match": "mismatch"},
        {"chunk_id": "g1", "audience_match": "general"},
        {"chunk_id": "k1", "audience_match": "match"},
        {"chunk_id": "m2", "audience_match": "mismatch"},
        {"chunk_id": "g2", "audience_match": "general"},
    ]
    assert [context["chunk_id"] for context in prioritize(contexts)] == ["g1", "k1", "g2", "m1", "m2"]
    # Tập không có mismatch (hoặc chưa gắn nhãn) là no-op.
    plain = [{"chunk_id": "a"}, {"chunk_id": "b"}]
    assert prioritize(plain) == plain


@pytest.mark.parametrize(
    "query, expected",
    [
        ("học phí k20", {"D20"}),
        ("k2021", {"D21"}),
        ("khóa d22", {"D22"}),
        ("khoa 2021", {"D21"}),
        ("khoa 21", {"D21"}),
        ("học phí K20 và K21", {"D20", "D21"}),
        ("học phí d21-d22", {"D21", "D22"}),
        # Văn bản Word hay dùng en-dash/em-dash thay gạch nối ASCII.
        ("so sánh k2021\u2013k2023", {"D21", "D22", "D23"}),
        ("so sánh k2021\u2014k2023", {"D21", "D22", "D23"}),
        ("học phí d21\u2013d22", {"D21", "D22"}),
        # Hai đầu khoảng được mở thành mọi khóa ở giữa.
        ("so sánh k2021-k2023", {"D21", "D22", "D23"}),
        # Câu không nêu khóa.
        ("mẫu d01-ts", set()),
        ("d21-ts", set()),
        ("d20-lt", set()),
        ("phòng d05", set()),
        ("khoa cntt", set()),
        ("điều 21 khoản 2", set()),
        ("học phí thế nào", set()),
    ],
)
def test_query_cohorts(query, expected) -> None:
    assert query_cohorts(query) == frozenset(expected)


def test_build_target_needs_a_student_profile() -> None:
    # Không có hồ sơ → không áp ưu tiên, kể cả khi câu hỏi nêu khóa.
    assert build_target(None, "học phí k20") is None
    assert build_target(UserContext(), "học phí k20") is None
    assert build_target(UserContext(cohort=None, major=None), "học phí k20") is None

    profile = build_target(UserContext(cohort="K21", major="cn"), "lịch thi của tôi")
    assert profile == AudienceTarget(cohorts=frozenset({"D21"}), major="CN", cohort_source="profile")

    # Q-8: khóa nêu trong câu thay khóa hồ sơ.
    from_query = build_target(UserContext(cohort="D22", major="CN"), "học phí K20")
    assert from_query == AudienceTarget(cohorts=frozenset({"D20"}), major="CN", cohort_source="query")


def test_load_audiences_groups_by_document_and_skips_missing_document_id() -> None:
    class Session:
        def __init__(self) -> None:
            self.statements: list[object] = []

        def execute(self, statement):
            self.statements.append(statement)

            class Result:
                def all(self_inner):
                    return [("d1", None, "D21", None), ("d1", "c1", "D22", "AT")]

            return Result()

    session = Session()
    grouped = load_audiences(session, [{"document_id": "d1", "chunk_id": "c1"}, {"chunk_id": "no-doc"}])
    assert grouped == {
        "d1": [
            {"chunk_id": None, "cohort": "D21", "major": None},
            {"chunk_id": "c1", "cohort": "D22", "major": "AT"},
        ]
    }

    # Không đoạn nào có document_id → không truy vấn.
    empty = Session()
    assert load_audiences(empty, [{"chunk_id": "no-doc"}]) == {}
    assert empty.statements == []


# ==========================================
# S-02/AC-03/AC-05: Retriever nhận đích so khớp
# ==========================================


class FakeEmbedding:
    def embed_query(self, texts: list[str]) -> list[list[float]]:
        return [[0.1, 0.2] for _ in texts]


class FakeVectorStore:
    def __init__(self, results: list[dict], session_factory=None) -> None:
        self.results = results
        self.session_factory = session_factory

    def search(self, embedding, top_k, dataset_ids=None, **kwargs):
        return [dict(result) for result in self.results][:top_k]


class EmptyKeyword:
    def search(self, query, top_k, dataset_ids=None):
        return []


def _chunk(chunk_id: str, document_id: str = "d1", **extra) -> dict:
    return {
        "chunk_id": chunk_id,
        "document_id": document_id,
        "chunk_index": int(chunk_id.rsplit("-", 1)[-1]) if chunk_id.rsplit("-", 1)[-1].isdigit() else 0,
        "source_name": f"{document_id}.md",
        "text": f"Nội dung {chunk_id}.",
        **extra,
    }


def _retriever(results: list[dict], loader=None, session_factory=None) -> Retriever:
    return Retriever(
        embedding_model=FakeEmbedding(),
        vector_store=FakeVectorStore(results, session_factory=session_factory),
        keyword_search=EmptyKeyword(),
        audience_loader=loader,
    )


def _rows_loader(rows_by_document: dict[str, list[dict]], calls: list | None = None):
    def loader(contexts: list[dict]) -> dict[str, list[dict]]:
        if calls is not None:
            calls.append(contexts)
        return rows_by_document

    return loader


STUDENT = AudienceTarget(cohorts=frozenset({"D21"}), major="CN")


def test_retriever_pulls_matching_chunk_into_top_k(monkeypatch) -> None:
    monkeypatch.setattr(settings, "audience_priority_enabled", True)
    results = [_chunk("c-1"), _chunk("c-2")]
    loader = _rows_loader(
        {"d1": [{"chunk_id": "c-1", "cohort": "D22", "major": None}, {"chunk_id": "c-2", "cohort": "D21", "major": None}]}
    )

    selected = _retriever(results, loader=loader).retrieve("học phí", top_k=1, audience=STUDENT)

    assert [context["chunk_id"] for context in selected] == ["c-2"]
    assert selected[0]["audience_match"] == "match"
    assert selected[0]["audiences"] == [{"cohort": "D21", "major": None, "level": "chunk"}]


def test_retriever_without_target_matches_baseline_and_never_loads_audiences(monkeypatch) -> None:
    monkeypatch.setattr(settings, "audience_priority_enabled", True)
    calls: list = []
    results = [_chunk("c-1"), _chunk("c-2", document_id="d2"), _chunk("c-3")]
    loader = _rows_loader({}, calls)

    baseline = _retriever(results).retrieve("học phí", top_k=2)
    with_empty_loader = _retriever(results, loader=loader).retrieve("học phí", top_k=2)

    assert with_empty_loader == baseline
    assert calls == []
    assert all("audience_match" not in context for context in with_empty_loader)


def test_retriever_with_target_but_no_rows_keeps_order_and_scores(monkeypatch) -> None:
    monkeypatch.setattr(settings, "audience_priority_enabled", True)
    results = [_chunk("c-1"), _chunk("c-2"), _chunk("c-3")]
    baseline = _retriever(results).retrieve("học phí", top_k=2)
    with_target = _retriever(results, loader=_rows_loader({})).retrieve("học phí", top_k=2, audience=STUDENT)

    assert [context["chunk_id"] for context in with_target] == [context["chunk_id"] for context in baseline]
    for got, expected in zip(with_target, baseline):
        assert {key: got[key] for key in expected} == expected
        assert got["audience_match"] == "general"
        assert got["audiences"] == []


def test_retriever_flag_off_ignores_target_and_loader(monkeypatch) -> None:
    monkeypatch.setattr(settings, "audience_priority_enabled", False)
    calls: list = []
    results = [_chunk("c-1"), _chunk("c-2")]
    loader = _rows_loader({"d1": [{"chunk_id": "c-1", "cohort": "D21", "major": None}]}, calls)

    baseline = _retriever(results).retrieve("học phí", top_k=1)
    with_target = _retriever(results, loader=loader).retrieve("học phí", top_k=1, audience=STUDENT)

    assert with_target == baseline
    assert calls == []


def _counting_factory(calls: list[int]):
    """Factory ghi nhận mỗi lần mở session; không ném, để lỗi không bị `except Exception` nuốt."""

    def factory():
        calls.append(1)

        class Session:
            def __enter__(self):
                return self

            def __exit__(self, *args):
                return False

            def execute(self, statement):  # pragma: no cover - không được gọi trong các test này
                raise AssertionError("Không được truy vấn khi không có document_id")

        return Session()

    return factory


def test_retriever_without_session_factory_or_loader_does_not_touch_db(monkeypatch) -> None:
    """(a) Không có session_factory lẫn audience_loader → không có bộ nạp nào để gọi."""
    monkeypatch.setattr(settings, "audience_priority_enabled", True)

    retriever = _retriever([_chunk("c-1")])

    assert retriever.audience_loader is None
    selected = retriever.retrieve("học phí", top_k=1, audience=STUDENT)
    assert [context["chunk_id"] for context in selected] == ["c-1"]
    assert selected[0]["audience_match"] == "general"
    assert selected[0]["audiences"] == []


def test_retriever_with_session_factory_but_no_document_id_does_not_open_session(monkeypatch) -> None:
    """(b) Có session_factory nhưng mọi ứng viên thiếu document_id → không mở session."""
    monkeypatch.setattr(settings, "audience_priority_enabled", True)
    calls: list[int] = []

    retriever = Retriever(
        embedding_model=FakeEmbedding(),
        vector_store=FakeVectorStore(
            [_chunk("c-1", document_id="")], session_factory=_counting_factory(calls)
        ),
        keyword_search=EmptyKeyword(),
    )

    selected = retriever.retrieve("học phí", top_k=1, audience=STUDENT)
    assert [context["chunk_id"] for context in selected] == ["c-1"]
    assert selected[0]["audience_match"] == "general"
    assert calls == [], "Không đoạn nào có document_id thì không được mượn kết nối DB"


def test_retriever_with_session_factory_and_no_candidates_does_not_open_session(monkeypatch) -> None:
    """(b') Có session_factory nhưng tập ứng viên rỗng → không mở session."""
    monkeypatch.setattr(settings, "audience_priority_enabled", True)
    calls: list[int] = []

    retriever = Retriever(
        embedding_model=FakeEmbedding(),
        vector_store=FakeVectorStore([], session_factory=_counting_factory(calls)),
        keyword_search=EmptyKeyword(),
    )

    assert retriever.retrieve("học phí", top_k=4, audience=STUDENT) == []
    assert calls == []


def test_make_audience_loader_skips_session_when_no_document_id() -> None:
    from app.retrieval.audience import make_audience_loader

    calls: list[int] = []
    loader = make_audience_loader(_counting_factory(calls))

    assert loader([]) == {}
    assert loader([{"chunk_id": "c-1"}, {"chunk_id": "c-2", "document_id": None}]) == {}
    assert calls == []


def test_retriever_with_target_and_no_candidates_never_calls_loader(monkeypatch) -> None:
    monkeypatch.setattr(settings, "audience_priority_enabled", True)
    calls: list = []
    loader = _rows_loader({}, calls)

    assert _retriever([], loader=loader).retrieve("học phí", top_k=4, audience=STUDENT) == []
    assert calls == [], "Tập ứng viên rỗng thì không cần đọc bảng audiences"


def test_retriever_default_loader_uses_vector_store_session_factory(monkeypatch) -> None:
    monkeypatch.setattr(settings, "audience_priority_enabled", True)
    opened: list[int] = []

    class Session:
        def __enter__(self):
            opened.append(1)
            return self

        def __exit__(self, *args):
            return False

        def execute(self, statement):
            class Result:
                def all(self_inner):
                    return [("d1", "c-1", "D21", "CN")]

            return Result()

    retriever = Retriever(
        embedding_model=FakeEmbedding(),
        vector_store=FakeVectorStore([_chunk("c-1")], session_factory=Session),
        keyword_search=EmptyKeyword(),
    )
    selected = retriever.retrieve("học phí", top_k=1, audience=STUDENT)

    assert opened, "Bộ nạp mặc định phải mở session của vector store"
    assert selected[0]["audience_match"] == "match"


def test_retriever_loader_failure_keeps_retrieval_working(monkeypatch) -> None:
    monkeypatch.setattr(settings, "audience_priority_enabled", True)

    def broken_loader(contexts: list[dict]) -> dict[str, list[dict]]:
        raise RuntimeError("db down")

    results = [_chunk("c-1"), _chunk("c-2")]
    selected = _retriever(results, loader=broken_loader).retrieve("học phí", top_k=2, audience=STUDENT)

    assert [context["chunk_id"] for context in selected] == ["c-1", "c-2"]
    assert all(context["audience_match"] == "general" for context in selected)


# ==========================================
# S-03: RagChain truyền đích và cắt top_k sau ưu tiên
# ==========================================


class FixedRewriter(VietnameseQueryRewriter):
    def rewrite(self, question, history=None, budget=None, correction=None) -> str:
        return "truy vấn đã viết lại"


class EchoRewriter(VietnameseQueryRewriter):
    """Viết lại = giữ nguyên câu, để đích so khớp thấy khóa trong câu hỏi gốc."""

    def rewrite(self, question, history=None, budget=None, correction=None) -> str:
        return question


class SingleQueryGenerator:
    def generate(self, query, budget=None) -> list[str]:
        return [query]


class RecordingRetriever:
    """Trả danh sách đoạn định sẵn cho mỗi truy vấn và ghi lại tham số nhận được."""

    def __init__(self, chunks_by_query: dict[str, list[dict]]) -> None:
        self.chunks_by_query = chunks_by_query
        self.calls: list[dict] = []

    def retrieve(self, question, top_k=4, dataset_ids=None, **options):
        self.calls.append({"query": question, "top_k": top_k, "audience": options.get("audience")})
        return [dict(chunk) for chunk in self.chunks_by_query.get(question, [])]


class RecordingReranker:
    def __init__(self) -> None:
        self.calls: list[tuple[str, list[str], int]] = []

    def rerank(self, query: str, contexts: list[dict], top_k: int) -> list[dict]:
        self.calls.append((query, [context["chunk_id"] for context in contexts], top_k))
        return contexts[:top_k]


class FixedDecomposer:
    def __init__(self, sub_queries: list[str]) -> None:
        self.sub_queries = sub_queries

    def decompose(self, query: str, budget=None):
        from app.generation.query_decomposer import QueryDecompositionResult

        return QueryDecompositionResult(sub_queries=self.sub_queries, decomposed=True, reason="decomposed")


def _audience_chunk(chunk_id: str, level: str) -> dict:
    return _chunk(chunk_id, audience_match=level)


def _chain(retriever, reranker=None, decomposer=None, rewriter=None) -> RagChain:
    return RagChain(
        retriever_=retriever,
        query_rewriter=rewriter or FixedRewriter(),
        multi_query_generator=SingleQueryGenerator(),
        reranker=reranker,
        query_decomposer=decomposer,
    )


def _quiet(monkeypatch) -> None:
    monkeypatch.setattr("app.generation.rag_chain.settings.guardrail_scope_enabled", False)
    monkeypatch.setattr("app.generation.rag_chain.settings.query_correction_enabled", False)
    monkeypatch.setattr("app.generation.rag_chain.settings.audience_priority_enabled", True)


def test_multi_query_passes_one_target_to_every_variant(monkeypatch) -> None:
    _quiet(monkeypatch)
    monkeypatch.setattr("app.generation.rag_chain.settings.reranker_enabled", False)
    retriever = RecordingRetriever({"học phí k20": [_audience_chunk("c1", "match")]})
    chain = _chain(retriever, rewriter=EchoRewriter())

    result = chain.retrieve_context(
        "Học phí K20?", user_context=UserContext(cohort="D22", major="CN")
    )

    # D-03 chạy trên câu đã viết lại, nên đích dùng khóa trong câu sau khi viết lại.
    assert [call["audience"] for call in retriever.calls] == [
        AudienceTarget(cohorts=frozenset({"D20"}), major="CN", cohort_source="query")
    ]
    assert result["retrieval_debug"]["audience_targets"] == [
        {"query": "Học phí K20?", "cohorts": ["D20"], "major": "CN", "cohort_source": "query"}
    ]


class FixedMultiQueryGenerator:
    """Sinh nhiều biến thể định sẵn: biến thể sau đã rơi mất "K20"."""

    def __init__(self, queries: list[str]) -> None:
        self.queries = queries

    def generate(self, query, budget=None) -> list[str]:
        return list(self.queries)


def test_multi_query_many_variants_share_one_target_and_build_debug_from_rewritten(monkeypatch) -> None:
    """≥ 2 biến thể cùng nhận MỘT đích dựng từ câu đã viết lại, không phải từ biến thể đầu."""
    _quiet(monkeypatch)
    monkeypatch.setattr("app.generation.rag_chain.settings.reranker_enabled", False)
    monkeypatch.setattr("app.generation.rag_chain.settings.query_decomposition_enabled", False)
    retriever = RecordingRetriever({})
    chain = RagChain(
        retriever_=retriever,
        query_rewriter=EchoRewriter(),
        multi_query_generator=FixedMultiQueryGenerator(["học phí K20", "học phí"]),
        reranker=None,
    )

    result = chain.retrieve_context(
        "Học phí K20?", user_context=UserContext(cohort="D22", major="CN")
    )

    expected = AudienceTarget(cohorts=frozenset({"D20"}), major="CN", cohort_source="query")
    # Biến thể thứ hai đã rơi "K20" nhưng vẫn dùng chung đích của lượt (câu đã viết lại).
    # Các biến thể truy xuất song song nên thứ tự gọi không cố định.
    assert sorted(call["query"] for call in retriever.calls) == ["học phí", "học phí K20"]
    assert [call["audience"] for call in retriever.calls] == [expected, expected]
    # AC-07: mục debug ghi câu đã viết lại (có khóa), không phải biến thể rỗng khóa.
    assert result["retrieval_debug"]["audience_targets"] == [
        {"query": "Học phí K20?", "cohorts": ["D20"], "major": "CN", "cohort_source": "query"}
    ]


def test_multi_query_empty_variant_list_keeps_audience_targets_entry(monkeypatch) -> None:
    """Không có biến thể nào thì mục debug vẫn còn (ghép với câu đã viết lại, không mất)."""
    _quiet(monkeypatch)
    monkeypatch.setattr("app.generation.rag_chain.settings.reranker_enabled", False)
    monkeypatch.setattr("app.generation.rag_chain.settings.query_decomposition_enabled", False)
    retriever = RecordingRetriever({})
    chain = RagChain(
        retriever_=retriever,
        query_rewriter=EchoRewriter(),
        multi_query_generator=FixedMultiQueryGenerator([]),
        reranker=None,
    )

    result = chain.retrieve_context(
        "Học phí K20?", user_context=UserContext(cohort="D22", major="CN")
    )

    assert retriever.calls == []
    assert result["retrieval_debug"]["audience_targets"] == [
        {"query": "Học phí K20?", "cohorts": ["D20"], "major": "CN", "cohort_source": "query"}
    ]


def test_debug_chunks_carry_audience_match(monkeypatch) -> None:
    """AC-07: ``retrieved_chunks`` và ``selected_chunks`` trong debug có ``audience_match``."""
    _quiet(monkeypatch)
    monkeypatch.setattr("app.generation.rag_chain.settings.reranker_enabled", False)
    retriever = RecordingRetriever(
        {
            "truy vấn đã viết lại": [
                _audience_chunk("g1", "general"),
                _audience_chunk("m1", "mismatch"),
                _audience_chunk("k1", "match"),
            ]
        }
    )

    result = _chain(retriever).retrieve_context(
        "Học phí?", top_k=3, user_context=UserContext("D21", "CN")
    )

    debug = result["retrieval_debug"]
    retrieved = {chunk["chunk_id"]: chunk for chunk in debug["retrieved_chunks"]}
    assert {chunk_id: chunk["audience_match"] for chunk_id, chunk in retrieved.items()} == {
        "g1": "general",
        "m1": "mismatch",
        "k1": "match",
    }
    selected = {chunk["chunk_id"]: chunk for chunk in debug["selected_chunks"]}
    # mismatch xuống cuối sau bước ưu tiên, nhưng vẫn giữ nhãn của nó trong debug.
    assert [chunk["chunk_id"] for chunk in debug["selected_chunks"]][-1] == "m1"
    assert [chunk["rank"] for chunk in debug["selected_chunks"]] == [1, 2, 3]
    assert {chunk_id: chunk["audience_match"] for chunk_id, chunk in selected.items()} == {
        "g1": "general",
        "m1": "mismatch",
        "k1": "match",
    }
    assert all("audience_match" in chunk for chunk in debug["selected_chunks"])


def test_multi_query_moves_mismatch_chunks_below_without_reranker(monkeypatch) -> None:
    _quiet(monkeypatch)
    monkeypatch.setattr("app.generation.rag_chain.settings.reranker_enabled", False)
    retriever = RecordingRetriever(
        {"truy vấn đã viết lại": [_audience_chunk("m1", "mismatch"), _audience_chunk("g1", "general")]}
    )

    result = _chain(retriever).retrieve_context("Học phí?", top_k=1, user_context=UserContext("D21", "CN"))

    assert [context["chunk_id"] for context in result["contexts"]] == ["g1"]


def test_multi_query_keeps_reranker_input_size_and_expands_top_n_only_with_mismatch(monkeypatch) -> None:
    _quiet(monkeypatch)
    monkeypatch.setattr("app.generation.rag_chain.settings.reranker_enabled", True)
    monkeypatch.setattr("app.generation.rag_chain.settings.reranker_candidate_multiplier", 2)
    chunks = [_audience_chunk("c1", "general"), _audience_chunk("c2", "general")]
    reranker = RecordingReranker()
    chain = _chain(RecordingRetriever({"truy vấn đã viết lại": chunks}), reranker=reranker)

    chain.retrieve_context("Học phí?", top_k=2, user_context=UserContext("D21", "CN"))

    # Không có đoạn sai đối tượng: reranker nhận đúng candidate_count đoạn và top_k như cũ.
    assert reranker.calls == [("truy vấn đã viết lại", ["c1", "c2"], 2)]

    reranker = RecordingReranker()
    mixed = [_audience_chunk("m1", "mismatch"), _audience_chunk("g1", "general")]
    chain = _chain(RecordingRetriever({"truy vấn đã viết lại": mixed}), reranker=reranker)
    result = chain.retrieve_context("Học phí?", top_k=1, user_context=UserContext("D21", "CN"))

    _query, sent, top_n = reranker.calls[0]
    # Số đoạn gửi đi không đổi (candidate_count); bước fuse đã đưa đoạn sai đối tượng xuống cuối.
    assert sorted(sent) == ["g1", "m1"] and len(sent) == 2
    assert top_n == 2  # mở rộng để giữ đoạn đúng đối tượng
    assert [context["chunk_id"] for context in result["contexts"]] == ["g1"]


def test_decomposed_prioritizes_each_intent_before_round_robin(monkeypatch) -> None:
    _quiet(monkeypatch)
    monkeypatch.setattr("app.generation.rag_chain.settings.query_decomposition_enabled", True)
    monkeypatch.setattr("app.generation.rag_chain.settings.reranker_enabled", False)
    retriever = RecordingRetriever(
        {
            "học phí K20": [_audience_chunk("m1", "mismatch"), _audience_chunk("m2", "mismatch"), _audience_chunk("g1", "general")],
            "lịch thi": [_audience_chunk("g2", "general"), _audience_chunk("g3", "general")],
        }
    )
    chain = _chain(retriever, decomposer=FixedDecomposer(["học phí K20", "lịch thi"]))

    result = chain.retrieve_context("câu ghép", top_k=2, user_context=UserContext("D21", "CN"))

    assert [context["chunk_id"] for context in result["contexts"]] == ["g1", "g2"]
    # Mỗi ý có đích riêng, dựng từ chính câu của ý đó.
    # Các ý truy xuất song song nên so theo câu của từng ý, không theo thứ tự gọi.
    targets_by_query = {call["query"]: call["audience"] for call in retriever.calls}
    assert len(retriever.calls) == 2
    assert {query: target.cohort_source for query, target in targets_by_query.items()} == {
        "học phí K20": "query",
        "lịch thi": "profile",
    }
    assert {query: target.cohorts for query, target in targets_by_query.items()} == {
        "học phí K20": frozenset({"D20"}),
        "lịch thi": frozenset({"D21"}),
    }
    assert [target["query"] for target in result["retrieval_debug"]["audience_targets"]] == ["học phí K20", "lịch thi"]


def test_decomposed_with_reranker_prioritizes_each_intent(monkeypatch) -> None:
    _quiet(monkeypatch)
    monkeypatch.setattr("app.generation.rag_chain.settings.query_decomposition_enabled", True)
    monkeypatch.setattr("app.generation.rag_chain.settings.reranker_enabled", True)
    monkeypatch.setattr("app.generation.rag_chain.settings.reranker_provider", "heuristic")

    class ReversingReranker:
        """Đảo thứ tự để chứng minh bước ưu tiên chạy lại SAU xếp hạng."""

        def rerank(self, query: str, contexts: list[dict], top_k: int) -> list[dict]:
            return list(reversed(contexts))[:top_k]

    retriever = RecordingRetriever(
        {
            "ý một": [_audience_chunk("g1", "general"), _audience_chunk("m1", "mismatch")],
            "ý hai": [_audience_chunk("g2", "general")],
        }
    )
    chain = _chain(retriever, reranker=ReversingReranker(), decomposer=FixedDecomposer(["ý một", "ý hai"]))

    result = chain.retrieve_context("câu ghép", top_k=2, user_context=UserContext("D21", "CN"))

    # Reranker đảo thành [m1, g1] nhưng bước ưu tiên sau rerank đưa m1 xuống cuối.
    assert [context["chunk_id"] for context in result["contexts"]] == ["g1", "g2"]


def test_mismatch_chunks_are_kept_when_no_better_chunk_exists(monkeypatch) -> None:
    _quiet(monkeypatch)
    monkeypatch.setattr("app.generation.rag_chain.settings.reranker_enabled", False)
    retriever = RecordingRetriever({"truy vấn đã viết lại": [_audience_chunk("m1", "mismatch")]})

    result = _chain(retriever).retrieve_context("Học phí?", top_k=4, user_context=UserContext("D21", "CN"))

    assert [context["chunk_id"] for context in result["contexts"]] == ["m1"]


def test_flag_off_passes_no_target_and_keeps_reranker_arguments(monkeypatch) -> None:
    _quiet(monkeypatch)
    monkeypatch.setattr("app.generation.rag_chain.settings.audience_priority_enabled", False)
    monkeypatch.setattr("app.generation.rag_chain.settings.reranker_enabled", True)
    monkeypatch.setattr("app.generation.rag_chain.settings.reranker_candidate_multiplier", 2)
    # Tập để bốc câu hỏi liên quan nới top_k của reranker; ghim 1 để chỉ xét ảnh hưởng của cờ.
    monkeypatch.setattr("app.generation.rag_chain.settings.related_pool_size", 1)
    # Cờ tắt: retriever thật không gắn nhãn, nên đoạn trả về cũng không có nhãn.
    chunks = [_chunk("m1"), _chunk("g1")]
    reranker = RecordingReranker()
    retriever = RecordingRetriever({"truy vấn đã viết lại": chunks})
    chain = _chain(retriever, reranker=reranker)

    result = chain.retrieve_context("Học phí?", top_k=1, user_context=UserContext("D21", "CN"))

    assert retriever.calls[0]["audience"] is None
    assert reranker.calls == [("truy vấn đã viết lại", ["m1", "g1"], 1)]
    assert [context["chunk_id"] for context in result["contexts"]] == ["m1"]
    assert "audience_targets" not in result["retrieval_debug"]


def test_retrieval_result_identical_when_chunks_carry_no_audience_labels(monkeypatch) -> None:
    """AC-05: có hồ sơ nhưng kho không có dòng audiences → kết quả y hệt user_context=None."""
    _quiet(monkeypatch)
    monkeypatch.setattr("app.generation.rag_chain.settings.reranker_enabled", True)
    monkeypatch.setattr("app.generation.rag_chain.settings.reranker_candidate_multiplier", 2)
    chunks_by_query = {
        "truy vấn đã viết lại": [_chunk("c1"), _chunk("c2"), _chunk("c3")],
    }

    baseline_reranker = RecordingReranker()
    baseline = _chain(RecordingRetriever(chunks_by_query), reranker=baseline_reranker).retrieve_context(
        "Học phí?", top_k=2
    )
    reranker = RecordingReranker()
    with_profile = _chain(RecordingRetriever(chunks_by_query), reranker=reranker).retrieve_context(
        "Học phí?", top_k=2, user_context=UserContext("D26", "CN")
    )

    assert with_profile["contexts"] == baseline["contexts"]
    assert reranker.calls == baseline_reranker.calls
    # Chỉ thêm thông tin tra cứu, không thêm nhãn đối tượng lên đoạn.
    assert all("audience_match" not in context for context in with_profile["contexts"])
    assert with_profile["retrieval_debug"]["user_context"] == {"cohort": "D26", "major": "CN"}
    assert "audience_targets" not in baseline["retrieval_debug"]


def test_no_profile_never_passes_audience_and_no_targets_in_debug(monkeypatch) -> None:
    _quiet(monkeypatch)
    monkeypatch.setattr("app.generation.rag_chain.settings.reranker_enabled", False)
    retriever = RecordingRetriever({"truy vấn đã viết lại": [_audience_chunk("c1", "match")]})
    result = _chain(retriever).retrieve_context("Học phí K20?", user_context=None)

    assert retriever.calls[0]["audience"] is None
    assert "audience_targets" not in result["retrieval_debug"]
    assert "user_context" not in result["retrieval_debug"]


# ==========================================
# S-05/AC-03: tích hợp trên DB thật (SQLite, pgvector fallback + BM25)
# ==========================================


@pytest.fixture
def audience_store():
    """Kho thử: 1 dataset, 2 tài liệu, mỗi tài liệu 1 đoạn, có dòng ``audiences`` CẤP ĐOẠN."""
    from sqlalchemy import create_engine
    from sqlalchemy.orm import sessionmaker
    from sqlalchemy.pool import StaticPool

    from app.db.models import Audience, Base, Dataset
    from app.db.repositories import (
        ChunkRecord,
        DocumentRecord,
        replace_document_chunks,
        save_parsed_document,
    )
    from app.embeddings.models import HashEmbeddingModel
    from app.retrieval.bm25 import invalidate_bm25_cache
    from app.vectordb.pgvector_store import PgVectorStore

    engine = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool, future=True
    )
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, autoflush=False, autocommit=False, future=True)

    documents = {
        # Tài liệu chỉ dành cho D24 (khóa khác sinh viên D21).
        "d-d24": ("Học phí khóa D24 là 30 triệu đồng mỗi năm.", [{"cohort": "D24", "major": None}]),
        # Tài liệu áp dụng chung.
        "d-all": ("Học phí toàn trường tính theo tín chỉ.", [{"cohort": None, "major": None}]),
    }
    with factory() as session:
        session.add(Dataset(id="ds-1", name="Học phí", enabled=True))
        session.commit()
        for doc_id, (text, rows) in documents.items():
            record = DocumentRecord(
                id=doc_id,
                dataset_id="ds-1",
                source_path=f"data/{doc_id}.md",
                title=doc_id,
                file_type="md",
                content_hash=f"h-{doc_id}",
                metadata={"size_bytes": len(text)},
                parsed_text=text,
            )
            stored = save_parsed_document(session, record)
            replace_document_chunks(
                session,
                stored,
                [
                    ChunkRecord(
                        id=f"{doc_id}::chunk-0",
                        document_id=doc_id,
                        chunk_index=0,
                        text=text,
                        vector_id=f"{doc_id}::chunk-0",
                        search_text=text,
                        metadata={"source_name": f"{doc_id}.md", "document_id": doc_id},
                    )
                ],
            )
            for number, row in enumerate(rows):
                session.add(
                    Audience(
                        id=f"aud-{doc_id}-{number}",
                        document_id=doc_id,
                        chunk_id=f"{doc_id}::chunk-0",
                        cohort=row["cohort"],
                        major=row["major"],
                    )
                )
        session.commit()

    store = PgVectorStore(session_factory=factory)
    embedding = HashEmbeddingModel()
    with factory() as session:
        from sqlalchemy import select

        from app.db.models import Chunk

        rows = list(session.scalars(select(Chunk)))
        payloads = [{"id": chunk.id} for chunk in rows]
    store.add(payloads, embedding.embed(["học phí"] * len(payloads)) if payloads else [])
    invalidate_bm25_cache()
    yield factory, store
    invalidate_bm25_cache()


def test_retriever_on_real_store_prioritizes_matching_audience(monkeypatch, audience_store):
    import app.retrieval.bm25 as bm25_module
    from app.embeddings.models import HashEmbeddingModel
    from app.retrieval.bm25 import BM25Search, invalidate_bm25_cache

    factory, store = audience_store
    monkeypatch.setattr(settings, "audience_priority_enabled", True)
    original = bm25_module.SessionLocal
    bm25_module.SessionLocal = factory
    try:
        retriever = Retriever(
            embedding_model=HashEmbeddingModel(), vector_store=store, keyword_search=BM25Search()
        )
        baseline = retriever.retrieve("học phí", top_k=2)
        with_target = retriever.retrieve(
            "học phí", top_k=2, audience=AudienceTarget(cohorts=frozenset({"D21"}), major=None)
        )
    finally:
        bm25_module.SessionLocal = original
        invalidate_bm25_cache()

    # Không có đích: đúng hành vi cũ, không nhãn.
    assert all("audience_match" not in context for context in baseline)
    # Có đích: đoạn dành riêng D24 xuống sau đoạn áp dụng chung.
    levels = {context["chunk_id"]: context["audience_match"] for context in with_target}
    assert levels["d-d24::chunk-0"] == "mismatch"
    assert levels["d-all::chunk-0"] == "general"
    assert with_target[-1]["chunk_id"] == "d-d24::chunk-0"
    assert with_target[-1]["audiences"] == [{"cohort": "D24", "major": None, "level": "chunk"}]


def test_retriever_on_real_store_keeps_baseline_when_flag_off(monkeypatch, audience_store):
    import app.retrieval.bm25 as bm25_module
    from app.embeddings.models import HashEmbeddingModel
    from app.retrieval.bm25 import BM25Search, invalidate_bm25_cache

    factory, store = audience_store
    monkeypatch.setattr(settings, "audience_priority_enabled", False)
    original = bm25_module.SessionLocal
    bm25_module.SessionLocal = factory
    try:
        retriever = Retriever(
            embedding_model=HashEmbeddingModel(), vector_store=store, keyword_search=BM25Search()
        )
        baseline = retriever.retrieve("học phí", top_k=2)
        with_target = retriever.retrieve(
            "học phí", top_k=2, audience=AudienceTarget(cohorts=frozenset({"D21"}), major=None)
        )
    finally:
        bm25_module.SessionLocal = original
        invalidate_bm25_cache()

    assert with_target == baseline
