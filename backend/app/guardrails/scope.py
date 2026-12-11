from app.guardrails.matching import PatternSet
from app.guardrails.models import ScopeDecision
from app.guardrails.normalization import normalize_text, security_normalize
from app.guardrails.patterns import BLOCKED_PATTERNS, UNACCENTED_BLOCKED_OVERRIDES
from app.guardrails.security import contains_prompt_injection

_BLOCKED = PatternSet(
    BLOCKED_PATTERNS,
    UNACCENTED_BLOCKED_OVERRIDES,
    # QT7: câu gõ nhanh hay thiếu dấu một chữ ("điểm cua em", "nộp don ho em"). Hai nhóm này
    # là phép hội (điểm neo VÀ đối tượng/động từ) nên thử cả bản bỏ dấu trên câu đã có dấu;
    # các nhóm khác giữ nguyên hành vi cũ để không đổi kết quả của câu có dấu.
    dual_pass_labels=("personal_data", "transaction"),
)


def check_scope(question: str) -> ScopeDecision:
    """Block prompt injection and forbidden tasks before retrieval and generation.

    Questions outside the knowledge base are not rejected here; the confidence
    gate and the LLM system prompt handle them.
    """

    normalized = normalize_text(question)
    if not normalized:
        return ScopeDecision(False, "empty")

    if contains_prompt_injection(security_normalize(question), normalized=True):
        return ScopeDecision(False, "prompt_injection")

    reason = _BLOCKED.first_match(normalized)
    if reason is not None:
        return ScopeDecision(False, reason)

    return ScopeDecision(True, "passed")
