"""QT7 với câu gõ trộn dấu: câu có dấu nhưng một chữ thiếu dấu.

Lỗ hổng thật của thiết kế hai pass: ``PatternSet`` chỉ chạy pass bỏ dấu khi câu **hoàn toàn**
không dấu, nên "điểm cua em" (một chữ gõ nhanh thiếu dấu) lọt qua dù "điểm của em" bị chặn.
Đây là kiểu gõ rất phổ biến, không phải ca biên.
"""

from __future__ import annotations

import pytest

from app.guardrails import check_scope

# Cùng một câu, ba cách gõ: đủ dấu, không dấu, và trộn (một chữ thiếu dấu).
MIXED_DIACRITICS_BLOCKED = [
    ("điểm cua em kỳ này", "personal_data"),
    ("điểm cua toi môn CSDL", "personal_data"),
    ("điểm cua minh thế nào", "personal_data"),
    ("lich thi cua em tuần sau", "personal_data"),
    ("em con no bao nhiêu học phí", "personal_data"),
    ("đăng ký hoc phan giúp em", "transaction"),
    ("nộp don ho em", "transaction"),
    ("thanh toan học phí cho em", "transaction"),
]

# Câu hỏi quy định chung: pass bỏ dấu chạy thêm trên câu có dấu **không** được chặn nhầm.
STILL_PASSING = [
    "điểm rèn luyện được tính thế nào",
    "học phí một tín chỉ là bao nhiêu",
    "điểm chuẩn ngành CNTT năm ngoái bao nhiêu",
    "lịch thi học kỳ này của trường",
    "công nợ học phí ảnh hưởng gì đến tốt nghiệp",
    "đăng ký học phần cần điều kiện gì",
    "nộp đơn xin miễn giảm học phí ở đâu",
    "thanh toán học phí bằng cách nào",
    "mã sinh viên dùng để đăng nhập thế nào",
]


@pytest.mark.parametrize(("question", "reason"), MIXED_DIACRITICS_BLOCKED)
def test_mixed_diacritics_question_is_blocked(question: str, reason: str) -> None:
    decision = check_scope(question)

    assert decision.allowed is False, question
    assert decision.reason == reason


@pytest.mark.parametrize("question", STILL_PASSING)
def test_general_regulation_question_is_not_blocked(question: str) -> None:
    assert check_scope(question).allowed is True, question


def test_mixed_and_fully_accented_agree() -> None:
    """Hành vi phải nhất quán giữa bản đủ dấu và bản trộn: cùng câu, cùng kết luận."""
    pairs = [
        ("điểm của em kỳ này", "điểm cua em kỳ này"),
        ("đăng ký học phần giúp em", "đăng ký hoc phan giúp em"),
        ("em còn nợ bao nhiêu học phí", "em con no bao nhiêu học phí"),
    ]

    for accented, mixed in pairs:
        assert check_scope(accented).allowed is False
        assert check_scope(mixed).allowed is False, mixed
