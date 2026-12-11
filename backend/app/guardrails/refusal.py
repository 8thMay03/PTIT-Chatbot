"""Câu từ chối theo lý do chặn của guardrail (QT7).

Lý do chặn nằm ở ``messages.metadata -> retrieval_debug -> guardrail -> reason`` của tin
nhắn người dùng, nên đếm được từng loại câu bị từ chối mà không cần cột mới (Postgres):

    SELECT m.metadata #>> '{retrieval_debug,guardrail,reason}' AS reason, COUNT(*)
    FROM messages m
    WHERE m.role = 'user'
      AND m.metadata #>> '{retrieval_debug,guardrail,allowed}' = 'false'
    GROUP BY reason;

``answer_status`` của tin nhắn trợ lý giữ ``out_of_scope`` cho cả hai lý do mới nên không
phải đổi ràng buộc ``ck_messages_answer_status``.
"""

from app.guardrails.patterns import OUT_OF_SCOPE_ANSWER, PERSONAL_DATA_REFUSAL

# Lý do chặn cần câu từ chối riêng: câu đòi dữ liệu cá nhân hoặc nhờ thực hiện giao dịch.
PERSONAL_DATA_REASONS = frozenset({"personal_data", "transaction"})


def refusal_answer(reason: str | None) -> str:
    """Câu từ chối hiển thị cho một lý do chặn; lý do cũ giữ câu ngoài phạm vi."""
    return PERSONAL_DATA_REFUSAL if reason in PERSONAL_DATA_REASONS else OUT_OF_SCOPE_ANSWER
