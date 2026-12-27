"""QT4: ngữ cảnh gửi LLM mang tên văn bản, ngày ban hành và đối tượng áp dụng của từng đoạn.

Seam 1 (luồng truy vấn): ``RagChain`` với retriever tĩnh và bộ nạp thông tin văn bản giả, rồi
``build_context_prompt`` trên đúng các context đó — kiểm hành vi nhìn thấy được trong prompt.
"""

from datetime import date

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.db.models import Audience, Base, Dataset, Document
from app.db.repositories import load_context_info
from app.generation.prompts import build_context_prompt
from app.generation.rag_chain import RagChain
from app.generation.query_rewriter import VietnameseQueryRewriter
from app.retrieval.audience import UserContext

STRONG_CONTEXT = {
    "chunk_id": "c1",
    "document_id": "d1",
    "source_name": "quy-che.md",
    "section_path": "Quy chế > Điều 12",
    "text": "Học phí thu theo số tín chỉ đăng ký.",
    "vector_score": 0.9,
    "bm25_norm_score": 0.9,
}


class StaticRetriever:
    def __init__(self, contexts: list[dict]) -> None:
        self.contexts = contexts

    def retrieve(self, question: str, top_k: int = 4, dataset_ids=None, **options) -> list[dict]:
        return [dict(context) for context in self.contexts]


class FixedRewriter(VietnameseQueryRewriter):
    def rewrite(self, question, history=None, budget=None, correction=None, **kwargs) -> str:
        return "học phí"


class SingleQuery:
    def generate(self, query: str, budget=None) -> list[str]:
        return [query]


def _chain(contexts: list[dict], loader) -> RagChain:
    return RagChain(
        retriever_=StaticRetriever(contexts),
        query_rewriter=FixedRewriter(),
        multi_query_generator=SingleQuery(),
        context_info_loader=loader,
    )


def _quiet(monkeypatch) -> None:
    monkeypatch.setattr("app.generation.rag_chain.settings.guardrail_scope_enabled", False)
    monkeypatch.setattr("app.generation.rag_chain.settings.query_correction_enabled", False)
    monkeypatch.setattr("app.generation.rag_chain.settings.reranker_enabled", False)


@pytest.fixture
def context_store():
    """SQLite tạm: 1 nhóm, 1 tài liệu có tiêu đề + ngày ban hành, audiences cả hai cấp."""
    engine = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool, future=True
    )
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, autoflush=False, autocommit=False, future=True)
    with factory() as session:
        session.add(Dataset(id="ds-1", name="Học phí", enabled=True))
        session.add(
            Document(
                id="d1",
                dataset_id="ds-1",
                source_path="data/quy-che.md",
                title="Quy chế đào tạo",
                issued_date=date(2024, 9, 1),
                content_hash="h1",
                status="active",
            )
        )
        session.commit()
        session.add_all(
            [
                # Dòng cấp tài liệu: mọi khóa, ngành CN.
                Audience(id="a-doc", document_id="d1", chunk_id=None, cohort=None, major="CN"),
                # Dòng cấp đoạn: chỉ khóa D24 — phải thắng dòng cấp tài liệu.
                Audience(id="a-chunk", document_id="d1", chunk_id="c1", cohort="D24", major="CN"),
            ]
        )
        session.commit()
    yield factory
    engine.dispose()


def test_load_context_info_reads_title_date_and_every_audience_row(context_store) -> None:
    with context_store() as session:
        info = load_context_info(session, [STRONG_CONTEXT])

    assert info["d1"]["document_title"] == "Quy chế đào tạo"
    assert info["d1"]["issued_date"] == "2024-09-01"
    assert info["d1"]["audiences"] == [
        {"chunk_id": None, "cohort": None, "major": "CN"},
        {"chunk_id": "c1", "cohort": "D24", "major": "CN"},
    ]


def test_load_context_info_skips_query_when_no_document_id(context_store) -> None:
    with context_store() as session:
        assert load_context_info(session, [{"chunk_id": "x", "text": "Không rõ tài liệu"}]) == {}
        assert load_context_info(session, []) == {}


def test_chain_annotates_contexts_with_document_info_and_effective_rows(monkeypatch) -> None:
    _quiet(monkeypatch)
    loader = lambda contexts: {  # noqa: E731 - bộ nạp giả, một truy vấn cho cả lượt
        "d1": {
            "document_title": "Quy chế đào tạo",
            "issued_date": "2024-09-01",
            "audiences": [
                {"chunk_id": None, "cohort": None, "major": "CN"},
                {"chunk_id": "c1", "cohort": "D24", "major": "CN"},
            ],
        }
    }

    result = _chain([STRONG_CONTEXT], loader).retrieve_context("Học phí?")

    context = result["contexts"][0]
    assert context["document_title"] == "Quy chế đào tạo"
    assert context["issued_date"] == "2024-09-01"
    # Dòng cấp đoạn thay dòng cấp tài liệu.
    assert context["audiences"] == [{"cohort": "D24", "major": "CN", "level": "chunk"}]


def test_chain_prompt_keeps_working_when_document_info_read_fails(monkeypatch) -> None:
    _quiet(monkeypatch)
    calls: list[list[dict]] = []

    def failing_loader(contexts):
        calls.append(list(contexts))
        raise RuntimeError("bảng audiences hỏng")

    result = _chain([STRONG_CONTEXT], failing_loader).retrieve_context("Học phí?")

    prompt = build_context_prompt("Học phí?", result["contexts"])
    # Lỗi đọc bị nuốt có chủ ý, nhưng bộ nạp **phải được gọi**: nếu `_annotate_context_info`
    # biến mất thì test cũ vẫn xanh vì nó chỉ khẳng định dòng đối tượng không có.
    assert calls and calls[0][0]["chunk_id"] == STRONG_CONTEXT["chunk_id"]
    # Không có dòng đối tượng áp dụng (không đọc được), nhưng prompt vẫn dựng được.
    assert "Nội dung: Học phí thu theo số tín chỉ đăng ký." in prompt
    assert "Đối tượng áp dụng" not in prompt
    assert "audiences" not in result["contexts"][0]
    assert result["strong_context"] is True


def test_audience_line_is_stated_even_when_priority_flag_is_off(monkeypatch) -> None:
    """AC: tắt cờ ưu tiên đối tượng không làm mất dòng đối tượng áp dụng của đoạn."""
    _quiet(monkeypatch)
    monkeypatch.setattr("app.generation.rag_chain.settings.audience_priority_enabled", False)
    loader = lambda contexts: {  # noqa: E731
        "d1": {
            "document_title": "Quy chế đào tạo",
            "issued_date": "2024-09-01",
            "audiences": [{"chunk_id": "c1", "cohort": "D21", "major": "CN"}],
        }
    }

    result = _chain([STRONG_CONTEXT], loader).retrieve_context(
        "Học phí?", user_context=UserContext(cohort="D21", major="CN")
    )

    prompt = build_context_prompt("Học phí?", result["contexts"])
    assert "Đối tượng áp dụng: D21 · CN" in prompt
    # Cờ tắt: bộ truy xuất không gắn nhãn mức khớp.
    assert "audience_match" not in result["contexts"][0]


def test_prompt_states_document_name_issued_date_and_audience() -> None:
    contexts = [
        {
            **STRONG_CONTEXT,
            "document_title": "Quy chế đào tạo",
            "issued_date": "2024-09-01",
            "audiences": [{"cohort": "D21", "major": "CN", "level": "chunk"}],
        }
    ]

    prompt = build_context_prompt("Học phí thế nào?", contexts)

    assert "Văn bản: Quy chế đào tạo" in prompt
    assert "Ngày ban hành: 2024-09-01" in prompt
    assert "Đối tượng áp dụng: D21 · CN" in prompt


def test_prompt_says_all_cohorts_and_majors_when_no_audience_rows() -> None:
    contexts = [{**STRONG_CONTEXT, "document_title": "Quy chế đào tạo", "issued_date": "2024-09-01", "audiences": []}]

    prompt = build_context_prompt("Học phí thế nào?", contexts)

    assert "Đối tượng áp dụng: Mọi khóa, ngành" in prompt


def test_prompt_states_multiple_audience_rows() -> None:
    contexts = [
        {
            **STRONG_CONTEXT,
            "document_title": "Quy chế đào tạo",
            "issued_date": "2024-09-01",
            "audiences": [
                {"cohort": "D21", "major": None, "level": "chunk"},
                {"cohort": "D22", "major": "AT", "level": "chunk"},
            ],
        }
    ]

    prompt = build_context_prompt("Học phí thế nào?", contexts)

    assert "Đối tượng áp dụng: D21; D22 · AT" in prompt


def test_prompt_falls_back_to_source_name_when_document_title_missing() -> None:
    prompt = build_context_prompt("Học phí thế nào?", [STRONG_CONTEXT])

    assert "Văn bản: quy-che.md" in prompt
    assert "Ngày ban hành: Không rõ" in prompt
    # Chưa nạp được dòng audiences: bỏ hẳn dòng này thay vì nói sai "Mọi khóa, ngành".
    assert "Đối tượng áp dụng" not in prompt


def test_prompt_states_student_profile_outside_document_context() -> None:
    contexts = [
        {
            **STRONG_CONTEXT,
            "document_title": "Quy chế đào tạo",
            "issued_date": "2024-09-01",
            "audiences": [],
        }
    ]

    prompt = build_context_prompt(
        "Học phí thế nào?", contexts, user_context=UserContext(cohort="D21", major="CN")
    )

    assert "HỒ SƠ SINH VIÊN: khóa D21, ngành CN" in prompt
    # Hồ sơ nằm ở phần yêu cầu trả lời, không nằm trong khối ngữ cảnh tài liệu.
    context_section = prompt.split("NGỮ CẢNH TÀI LIỆU ĐƯỢC PHÉP SỬ DỤNG:")[1].split("CÂU HỎI:")[0]
    assert "HỒ SƠ SINH VIÊN" not in context_section
    assert prompt.index("HỒ SƠ SINH VIÊN") > prompt.index("YÊU CẦU TRẢ LỜI:")


def test_prompt_requires_stating_audience_and_splitting_cases() -> None:
    prompt = build_context_prompt("Học phí thế nào?", [STRONG_CONTEXT])

    assert "Nêu rõ đối tượng áp dụng" in prompt
    assert "trình bày theo từng trường hợp" in prompt


def test_prompt_omits_student_profile_without_profile() -> None:
    prompt = build_context_prompt("Học phí thế nào?", [STRONG_CONTEXT])

    assert "HỒ SƠ SINH VIÊN" not in prompt


def test_prompt_omits_student_profile_when_profile_has_single_field() -> None:
    prompt = build_context_prompt(
        "Học phí thế nào?", [STRONG_CONTEXT], user_context=UserContext(cohort=None, major=None)
    )

    assert "HỒ SƠ SINH VIÊN" not in prompt


def test_chain_carries_student_profile_into_the_generation_prompt(monkeypatch) -> None:
    """Đường một lần: prompt LLM thực nhận có hồ sơ, truyền tường minh qua tham số."""
    import app.generation.rag_chain as rag_chain_module

    _quiet(monkeypatch)
    prompts: list[str] = []
    seen_profiles: list[object] = []

    def fake_answer_with_llm(
        question, contexts, history=None, provider=None, budget=None, reasoning_effort=None, user_context=None
    ):
        seen_profiles.append(user_context)
        prompts.append(build_context_prompt(question, contexts, history, user_context=user_context))
        return "Học phí thu theo tín chỉ [1]."

    monkeypatch.setattr(rag_chain_module, "answer_with_llm", fake_answer_with_llm)

    profile = UserContext(cohort="D21", major="CN")
    result = _chain([STRONG_CONTEXT], loader=None).answer("Học phí thế nào?", user_context=profile)

    assert result["answer_status"] == "answered"
    assert seen_profiles == [profile]
    assert "HỒ SƠ SINH VIÊN: khóa D21, ngành CN" in prompts[0]
    # Nhãn hồ sơ không nằm trong khối ngữ cảnh tài liệu.
    context_section = prompts[0].split("NGỮ CẢNH TÀI LIỆU ĐƯỢC PHÉP SỬ DỤNG:")[1].split("CÂU HỎI:")[0]
    assert "HỒ SƠ SINH VIÊN" not in context_section


def test_chain_omits_student_profile_line_for_anonymous_turn(monkeypatch) -> None:
    import app.generation.rag_chain as rag_chain_module

    _quiet(monkeypatch)
    prompts: list[str] = []

    def fake_answer_with_llm(
        question, contexts, history=None, provider=None, budget=None, reasoning_effort=None, user_context=None
    ):
        prompts.append(build_context_prompt(question, contexts, history, user_context=user_context))
        return "Học phí thu theo tín chỉ [1]."

    monkeypatch.setattr(rag_chain_module, "answer_with_llm", fake_answer_with_llm)

    _chain([STRONG_CONTEXT], loader=None).answer("Học phí thế nào?")

    assert "HỒ SƠ SINH VIÊN" not in prompts[0]


def test_student_profile_survives_slicing_and_copying_the_context_list() -> None:
    """Hồ sơ là tham số, không phải thuộc tính trên danh sách: cắt/sao chép không làm mất.

    Trước đây ``rag_chain`` gắn ``student_profile`` lên một lớp con của ``list``, nên
    ``contexts[:top_k]`` trong chính prompt là đủ để dòng hồ sơ biến mất mà không báo lỗi.
    """
    contexts = [dict(STRONG_CONTEXT), {**STRONG_CONTEXT, "chunk_id": "c-2"}]
    profile = UserContext(cohort="D21", major="CN")

    for given in (contexts, list(contexts), contexts[:1]):
        prompt = build_context_prompt("Học phí thế nào?", given, user_context=profile)
        assert "HỒ SƠ SINH VIÊN: khóa D21, ngành CN" in prompt


def test_retrieval_result_stays_a_plain_list_of_the_same_contexts(monkeypatch) -> None:
    """Hợp đồng kết quả truy xuất không đổi: như lượt không hồ sơ, và list so sánh được."""
    _quiet(monkeypatch)
    chain = _chain([STRONG_CONTEXT], loader=None)

    with_profile = chain.retrieve_context("Học phí?", user_context=UserContext(cohort="D21", major="CN"))
    anonymous = chain.retrieve_context("Học phí?")

    assert with_profile["contexts"] == anonymous["contexts"]
    assert len(with_profile["contexts"]) == 1
    assert isinstance(with_profile["contexts"], list)
    # Không có khoá lạ nào lọt vào đoạn (debug chunk chỉ chép `DEBUG_CHUNK_FIELDS`).
    assert "student_profile" not in with_profile["contexts"][0]
    assert "audiences" not in with_profile["contexts"][0]
