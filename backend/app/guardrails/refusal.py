"""Câu từ chối theo lý do chặn của guardrail (QT7)."""

from app.guardrails.patterns import OUT_OF_SCOPE_ANSWER, PERSONAL_DATA_REFUSAL

# Lý do chặn cần câu từ chối riêng: câu đòi dữ liệu cá nhân hoặc nhờ thực hiện giao dịch.
PERSONAL_DATA_REASONS = frozenset({"personal_data", "transaction"})


def refusal_answer(reason: str | None) -> str:
    """Câu từ chối hiển thị cho một lý do chặn; lý do cũ giữ câu ngoài phạm vi."""
    return PERSONAL_DATA_REFUSAL if reason in PERSONAL_DATA_REASONS else OUT_OF_SCOPE_ANSWER
