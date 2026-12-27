import pytest

from app.generation.query_rewriter import ABBREVIATIONS, VietnameseQueryRewriter, rule_based_rewrite
from app.guardrails import ScopeDecision, check_scope


def test_rule_based_rewrite_removes_filler_and_expands_vietnamese_abbreviations() -> None:
    rewritten = rule_based_rewrite("Cho mình hỏi SV đăng ký ĐKHP ở đâu ạ?")

    assert rewritten == "sinh viên đăng ký học phần ở đâu"


@pytest.mark.parametrize(("abbreviation", "expansion"), sorted(ABBREVIATIONS.items()))
def test_every_dictionary_entry_is_expanded(abbreviation: str, expansion: str) -> None:
    rewritten = rule_based_rewrite(f"Cho mình hỏi {abbreviation} là gì?")

    assert expansion in rewritten
    assert not rewritten.startswith("cho mình"), "lời dẫn hội thoại phải bị bỏ trước khi mở rộng"


@pytest.mark.parametrize("abbreviation", ["hp", "tc", "đk", "kt", "dt"])
def test_ambiguous_abbreviations_are_not_expanded(abbreviation: str) -> None:
    # Viết tắt đa nghĩa bị loại khỏi từ điển: mở rộng chúng làm sai truy vấn.
    assert abbreviation not in ABBREVIATIONS
    assert rule_based_rewrite(abbreviation) == abbreviation


def test_abbreviations_expand_regardless_of_letter_case() -> None:
    assert "đồ án tốt nghiệp" in rule_based_rewrite("ĐATN")
    assert "đồ án tốt nghiệp" in rule_based_rewrite("đatn")
    assert "đồ án tốt nghiệp" in rule_based_rewrite("Đatn")


def test_abbreviation_prefix_of_a_longer_word_is_not_replaced() -> None:
    rewritten = rule_based_rewrite("xđatny và datn2024")

    assert "đồ án tốt nghiệp" not in rewritten
    assert "xđatny" in rewritten
    assert "datn2024" in rewritten


def test_codes_and_cohorts_are_left_verbatim() -> None:
    rewritten = rule_based_rewrite("Môn INT1340 khóa K2024 mở cho ĐATN khi nào?")

    assert "int1340" in rewritten
    assert "k2024" in rewritten
    assert "đồ án tốt nghiệp" in rewritten


@pytest.mark.parametrize(
    "question",
    ["ĐRL được tính thế nào?", "KTHP là gì?", "đrl tinh the nao"],
)
def test_expanded_abbreviation_does_not_trip_the_scope_guardrail(question: str) -> None:
    # "đrl" mở rộng thành "điểm rèn luyện": có đối tượng cá nhân nhưng không có điểm neo
    # ngôi thứ nhất, nên câu vẫn được trả lời (ticket 10, AC cuối).
    rewritten = rule_based_rewrite(question)

    assert check_scope(question) == ScopeDecision(True, "passed")
    assert check_scope(rewritten) == ScopeDecision(True, "passed")


def test_rewrite_keeps_the_documented_dictionary_size() -> None:
    # Danh sách đã chốt với chủ dự án (phương án "approve", 2026-12-11): 7 mục cũ + 25 mục mới,
    # không có từ đa nghĩa (hp, tc) và không có mục ngoài danh sách đã duyệt (cdtn, csvc, tchc).
    approved = {
        "đkhp", "ctsv", "bhyt", "gpa", "cpa", "sv", "gv",
        "đatn", "tttn", "ktx", "cntt", "attt", "dtvt", "qldt", "cvht", "đrl", "ncs", "kqht",
        "bctt", "gvhd", "gvcn", "kltn", "thpt", "kthp", "hk", "cnpm", "httt", "ktpm", "clc",
        "nvqs", "vp1c", "ctđt",
    }
    assert set(ABBREVIATIONS) == approved
    assert len(ABBREVIATIONS) == 32
    assert not {"hp", "tc", "cdtn", "csvc", "tchc"} & set(ABBREVIATIONS)


def test_rule_based_rewrite_preserves_codes_and_numbers() -> None:
    rewritten = rule_based_rewrite("Xin hỏi GPA môn INT123 năm 2025 là bao nhiêu?")

    assert "điểm trung bình gpa" in rewritten
    assert "int123" in rewritten
    assert "2025" in rewritten


def test_rewriter_resolves_vietnamese_follow_up_from_recent_history(monkeypatch) -> None:
    monkeypatch.setattr("app.generation.query_rewriter.settings.query_rewrite_use_llm", False)
    history = [
        {"role": "user", "content": "Điều kiện cảnh báo học tập là gì?"},
        {"role": "assistant", "content": "Thông tin trả lời trước."},
    ]

    rewritten = VietnameseQueryRewriter().rewrite("Còn trường hợp đó thì sao?", history)

    assert rewritten.startswith("điều kiện cảnh báo học tập")
    assert "còn trường hợp đó thì sao" in rewritten


def test_rewriter_with_llm_provider(monkeypatch) -> None:
    from app.llm import BaseLLMProvider

    class MockRewriterLLM(BaseLLMProvider):
        def is_configured(self) -> bool:
            return True

        def generate(self, messages, **kwargs) -> str:
            return "truy vấn viết lại từ LLM"

        def generate_stream(self, messages, **kwargs):
            yield "unused"

    monkeypatch.setattr("app.generation.query_rewriter.settings.query_rewrite_use_llm", True)
    rewriter = VietnameseQueryRewriter(llm_provider=MockRewriterLLM())
    result = rewriter.rewrite("Học phí bao nhiêu?")

    assert result == "truy vấn viết lại từ LLM"



def test_llm_rewrite_prompt_forbids_adding_names_absent_from_the_question(monkeypatch) -> None:
    # gpt-4o-mini viết "Học viện có..." thành "Học viện PTIT có..." để câu "đứng độc lập";
    # reranker Qwen3 rồi chấm gần 0 mọi đoạn không chứa đúng chữ "PTIT".
    from app.llm import BaseLLMProvider

    captured: list[list[dict]] = []

    class CapturingLLM(BaseLLMProvider):
        def is_configured(self) -> bool:
            return True

        def generate(self, messages, **kwargs) -> str:
            captured.append(messages)
            return "Học viện có đào tạo trình độ tiến sĩ không"

        def generate_stream(self, messages, **kwargs):
            yield "unused"

    monkeypatch.setattr("app.generation.query_rewriter.settings.query_rewrite_use_llm", True)
    VietnameseQueryRewriter(llm_provider=CapturingLLM()).rewrite("Học viện có đào tạo trình độ tiến sĩ hay không?")

    system_prompt = captured[0][0]["content"]
    assert "Không thêm tên trường" in system_prompt
    assert "Giữ dạng câu hỏi" in system_prompt
    # Prompt nêu tên trường nào thì LLM chèn đúng tên đó vào truy vấn (đã thấy với cả "PTIT" lẫn
    # tên đầy đủ), nên prompt không được gọi tên trường.
    assert "PTIT" not in system_prompt
    assert "Bưu chính Viễn thông" not in system_prompt
