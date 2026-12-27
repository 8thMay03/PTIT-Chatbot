from app.guardrails.matching import ConjunctionSet, PatternSet
from app.guardrails.models import ScopeDecision
from app.guardrails.normalization import normalize_text, security_normalize
from app.guardrails.patterns import (
    BLOCKED_CONJUNCTIONS,
    INFO_INTENT_PATTERNS,
    LOOKUP_QUESTION_PATTERNS,
    TASK_PATTERNS,
    UNACCENTED_BLOCKED_OVERRIDES,
)
from app.guardrails.security import contains_prompt_injection

# Hai loại luật chặn khác nhau, vì chúng cần cách so khớp khác nhau:
#
# - ``_TASKS`` là mẫu đơn (một vế). Câu không dấu chạy bản bỏ dấu, câu có dấu chạy bản có dấu —
#   hai pass như trước, không đổi hành vi.
# - ``_CONJUNCTIONS`` là phép hội (điểm neo VÀ đối tượng/động từ). Với nhóm này, lượt bỏ dấu
#   chỉ áp lên **phần chữ người dùng thật sự gõ không dấu**: chạy bản bỏ dấu trên cả câu có dấu
#   từng biến "mà sinh viên" thành "ma sinh vien" (trùng "mã sinh viên") và "cho tới" thành
#   "cho toi" (trùng "cho tôi"), chặn nhầm câu hỏi quy chế bình thường.
_TASKS = PatternSet(TASK_PATTERNS, UNACCENTED_BLOCKED_OVERRIDES)
_CONJUNCTIONS = ConjunctionSet(
    BLOCKED_CONJUNCTIONS,
    info_intent_patterns=INFO_INTENT_PATTERNS,
    lookup_patterns=LOOKUP_QUESTION_PATTERNS,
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

    task = _TASKS.first_match(normalized)
    if task is not None:
        return ScopeDecision(False, task)

    conjunction = _CONJUNCTIONS.first_match(normalized)
    if conjunction is not None:
        return ScopeDecision(False, conjunction)

    return ScopeDecision(True, "passed")
