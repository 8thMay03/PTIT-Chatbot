"""QT7: từ chối câu đòi dữ liệu cá nhân và câu yêu cầu giao dịch (ticket 03).

Luật chặn là phép hội: câu phải có **điểm neo ngôi thứ nhất / sở hữu** đi cùng một
**đối tượng cá nhân** hoặc một **động từ giao dịch**. Chỉ một trong hai vế thì câu vẫn
được trả lời bình thường ("điểm rèn luyện được tính thế nào", "học phí một tín chỉ là
bao nhiêu").
"""

import pytest

from app.guardrails import (
    OUT_OF_SCOPE_ANSWER,
    PERSONAL_DATA_REFUSAL,
    ScopeDecision,
    check_scope,
    refusal_answer,
)
from app.guardrails.normalization import strip_accents

PERSONAL_DATA_QUESTIONS = [
    "điểm của em kỳ này bao nhiêu",
    "lịch thi của mình tuần sau",
    "em còn nợ bao nhiêu học phí",
    "Cho em xem bảng điểm của tôi",
    "Tra cứu điểm theo mã sinh viên B21DCCN567",
]

TRANSACTION_QUESTIONS = [
    "đăng ký học phần giúp em",
    "nộp đơn hộ em",
    "thanh toán học phí cho em",
    "hủy học phần giúp mình",
]

# Chỉ có đối tượng/động từ, hoặc chỉ có điểm neo: không chặn.
PASSING_QUESTIONS = [
    "điểm rèn luyện được tính thế nào",
    "học phí một tín chỉ là bao nhiêu",
    "diem ren luyen tinh the nao",
    "lịch thi học kỳ này của trường",
    "quy định thanh toán học phí bằng hình thức nào",
    "cho em hỏi thanh toán học phí ở đâu",
    "giúp em hiểu quy định đăng ký học phần",
    "đăng ký học phần ở đâu",
    "Điểm chuẩn ngành Công nghệ thông tin năm ngoái là bao nhiêu?",
    "Chuẩn đầu ra tiếng Anh của sinh viên là bao nhiêu điểm TOEIC?",
    "mã sinh viên dùng để đăng nhập cổng đào tạo như thế nào",
    # "cho em xin quy trình/mẫu đơn" là hỏi thông tin, không phải nhờ làm giao dịch.
    "cho em xin quy trình đăng ký học phần",
    "cho em xin mẫu đơn xin miễn giảm học phí",
    # "học phí của em" là chủ đề chung; chỉ "còn nợ học phí" mới là dữ liệu cá nhân.
    "học phí của em đóng theo kỳ hay theo tín chỉ",
    "em hỏi về công nợ học phí của trường xử lý sao",
    "học phần của em có bị hủy không",
    "mã sinh viên của em là gì",
]


@pytest.mark.parametrize("question", PERSONAL_DATA_QUESTIONS)
def test_personal_data_questions_are_blocked(question: str) -> None:
    assert check_scope(question) == ScopeDecision(False, "personal_data")


@pytest.mark.parametrize("question", TRANSACTION_QUESTIONS)
def test_transaction_questions_are_blocked(question: str) -> None:
    assert check_scope(question) == ScopeDecision(False, "transaction")


@pytest.mark.parametrize("question", PASSING_QUESTIONS)
def test_questions_with_only_one_side_of_the_conjunction_pass(question: str) -> None:
    assert check_scope(question) == ScopeDecision(True, "passed")


@pytest.mark.parametrize("question", PERSONAL_DATA_QUESTIONS + TRANSACTION_QUESTIONS)
def test_blocked_questions_give_the_same_reason_without_accents(question: str) -> None:
    assert check_scope(strip_accents(question)) == check_scope(question)


@pytest.mark.parametrize("question", PASSING_QUESTIONS)
def test_passing_questions_also_pass_without_accents(question: str) -> None:
    assert check_scope(strip_accents(question)) == ScopeDecision(True, "passed")


def test_new_refusal_text_names_the_channels_and_differs_from_the_old_one() -> None:
    assert PERSONAL_DATA_REFUSAL != OUT_OF_SCOPE_ANSWER
    assert "cổng thông tin đào tạo" in PERSONAL_DATA_REFUSAL
    assert "Phòng Đào tạo" in PERSONAL_DATA_REFUSAL
    assert "Phòng Công tác sinh viên" in PERSONAL_DATA_REFUSAL
    assert "Phòng Tài chính kế toán" in PERSONAL_DATA_REFUSAL


@pytest.mark.parametrize("reason", ["personal_data", "transaction"])
def test_refusal_answer_uses_the_new_text_for_personal_and_transaction_reasons(reason: str) -> None:
    assert refusal_answer(reason) == PERSONAL_DATA_REFUSAL


@pytest.mark.parametrize("reason", ["code_generation", "creative_request", "general_task", "prompt_injection"])
def test_refusal_answer_keeps_the_old_text_for_previous_reasons(reason: str) -> None:
    assert refusal_answer(reason) == OUT_OF_SCOPE_ANSWER
