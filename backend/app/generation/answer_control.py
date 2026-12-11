"""Kiểm soát câu trả lời sau khi sinh (CN14): QT1 trích dẫn, QT2 phòng ban, QT5 khuyến cáo, câu hỏi liên quan (CN04)."""

from __future__ import annotations

import ast
import json
import logging
import re

from app.core.config import settings
from app.generation.citations import public_citations
from app.generation.rag_chain import ANSWERED, NO_CONTEXT
from app.generation.refusal import CITATION_RE, NO_CONTEXT_ANSWER, is_refusal
from app.guardrails.normalization import strip_accents
from app.llm import BaseLLMProvider, LLMBudget, describe_error, get_llm_provider

logger = logging.getLogger(__name__)

# QT5: câu khuyến cáo cố định, nối **bằng code** ở cuối câu trả lời cho chủ đề quan trọng.
# Hai dòng trống để markdown hiển thị thành đoạn riêng, không dính vào câu cuối của LLM.
ADVISORY = (
    "\n\nLưu ý: thông tin trên chỉ mang tính tham khảo và có thể thay đổi. "
    "Bạn hãy đối chiếu văn bản gốc trước khi thực hiện các thủ tục quan trọng."
)

# Chủ đề quan trọng (học phí, lệ phí, hạn nộp, thời hạn, điều kiện tốt nghiệp) cùng các cách
# viết thường gặp. So khớp trên bản **bỏ dấu**, nên "hoc phi" cũng kích hoạt như "học phí".
# Biên ``\b`` chặn khớp một phần của từ khác (ví dụ "học phần" không phải "học phí").
_ADVISORY_PATTERNS = tuple(
    re.compile(pattern)
    for pattern in (
        r"\bhoc phi\b",
        r"\ble phi\b",
        r"\bhan nop\b",
        r"\bhan dong\b",
        r"\bthoi han\b",
        r"\bdieu kien (?:xet )?tot nghiep\b",
        r"\bxet tot nghiep\b",
    )
)

RELATED_PROMPT = (
    "Bạn gợi ý câu hỏi tiếp theo cho sinh viên PTIT. Dựa trên câu hỏi và câu trả lời dưới đây, "
    "viết {count} câu hỏi ngắn bằng tiếng Việt mà sinh viên có thể hỏi tiếp, cùng chủ đề, "
    "trả lời được từ quy chế/thông báo của trường. Chỉ trả về một mảng JSON các chuỗi."
)


def no_context_answer(department: str | None = None, contact: str | None = None) -> str:
    """Câu không đủ căn cứ (QT2): nêu phòng ban phụ trách nếu nhóm tri thức đã có thông tin."""
    department = (department or "").strip()
    if not department:
        return NO_CONTEXT_ANSWER
    contact = (contact or "").strip()
    where = f"{department} ({contact})" if contact else department
    return f"{NO_CONTEXT_ANSWER} Bạn vui lòng liên hệ {where} để được hỗ trợ."


def select_group_document_id(selected_chunks: list[dict] | None, threshold: float | None) -> str | None:
    """Tài liệu quyết định nhóm cho câu không đủ căn cứ (QT2), hoặc ``None`` = nhóm mặc định.

    Hàm thuần: đọc **đoạn đứng đầu** của danh sách đã xếp hạng lại (không phải danh sách ứng
    viên thô, để đoạn bị xếp hạng lại hay ưu tiên loại bỏ xuống dưới không quyết định phòng ban).
    Đoạn đó đạt ``threshold`` (ngưỡng chọn nhóm, luôn thấp hơn ngưỡng căn cứ) thì lấy nhóm của nó;
    không có đoạn, đoạn thiếu điểm vector, hoặc dưới ngưỡng thì trả ``None`` để dùng nhóm mặc định.
    """
    if not selected_chunks:
        return None
    document_id = (selected_chunks[0] or {}).get("document_id")
    vector_score = (selected_chunks[0] or {}).get("vector_score")
    if not document_id or vector_score is None or threshold is None:
        return None
    return str(document_id) if float(vector_score) >= float(threshold) else None


def valid_citation_ids(contexts: list[dict]) -> set[int]:
    return {citation["citation_id"] for citation in public_citations(contexts)}


def build_advisory(question: str, contexts: list[dict], status: str | None) -> str | None:
    """Câu khuyến cáo QT5 cần nối vào câu trả lời, hoặc ``None``.

    Hàm thuần: chạm danh sách từ khóa quan trọng (học phí, lệ phí, hạn nộp, thời hạn, điều kiện
    tốt nghiệp) ở **câu hỏi hoặc các đoạn đã dùng**. Chỉ nối khi đã trả lời được: câu không đủ
    căn cứ, câu bị từ chối và lượt lỗi không có gì để đối chiếu. So khớp không phân biệt dấu.
    """
    if not settings.advisory_enabled or status != ANSWERED:
        return None
    if _touches_sensitive_topic(question):
        return ADVISORY
    return ADVISORY if any(_touches_sensitive_topic(_context_text(context)) for context in contexts) else None


def _context_text(context: dict) -> str:
    """Phần chữ của đoạn đã dùng để dò từ khóa (không dò id hay tên tệp)."""
    return str(context.get("text") or context.get("evidence_text") or "")


def _touches_sensitive_topic(text: str) -> bool:
    normalized = " ".join(strip_accents(str(text or "")).casefold().split())
    return any(pattern.search(normalized) for pattern in _ADVISORY_PATTERNS)


def classify_answer(answer: str, contexts: list[dict]) -> tuple[str, bool]:
    """Trả (answer_status, cần thay câu trả lời đã hiển thị).

    QT1: câu trả lời phải trỏ tới ít nhất một trong k đoạn đã đưa cho LLM; không có mã hợp lệ
    nào thì thay bằng câu không đủ căn cứ. Câu từ chối của LLM giữ nguyên, chỉ đổi trạng thái.
    """
    valid_ids = valid_citation_ids(contexts)
    if is_refusal(answer, valid_ids):
        return NO_CONTEXT, False
    cited = {int(match.group(1)) for match in CITATION_RE.finditer(answer)}
    if not cited & valid_ids:
        return NO_CONTEXT, True
    return ANSWERED, False


def generate_related_questions(
    question: str,
    answer: str,
    provider: BaseLLMProvider | None = None,
    budget: LLMBudget | None = None,
    count: int | None = None,
) -> list[str]:
    """Sinh câu hỏi liên quan; lỗi hoặc hết thời gian thì trả rỗng, không ảnh hưởng câu trả lời."""
    count = settings.related_questions_count if count is None else count
    if count <= 0:
        return []
    try:
        llm = provider or get_llm_provider()
        if not llm.is_configured():
            return []
        step_budget = budget.optional_step(llm.timeout) if budget is not None else None
        if budget is not None and step_budget is None:
            return []
        messages = [
            {"role": "system", "content": RELATED_PROMPT.format(count=count)},
            {"role": "user", "content": f"Câu hỏi: {question}\n\nCâu trả lời: {answer}"},
        ]
        raw = llm.generate(messages, temperature=0.3, budget=step_budget)
    except Exception as exc:
        logger.info("Không sinh được câu hỏi liên quan: %s", describe_error(exc))
        return []
    return parse_related_questions(raw, count)


# Dòng dạng {'khóa': 'câu hỏi'} hoặc {"khóa": "câu hỏi"} khi model in object thay vì chuỗi.
_OBJECT_LINE_RE = re.compile(r"""^\s*[-*\d.)\s]*\{\s*['"][^'"]*['"]\s*:\s*['"](.*)['"]\s*\}\s*,?\s*$""")


def _question_text(item: object) -> str:
    """Chuỗi câu hỏi từ một phần tử: object lấy giá trị chuỗi đầu tiên (L1, plan 13 lượt 2)."""
    if isinstance(item, dict):
        return next((value for value in item.values() if isinstance(value, str) and value.strip()), "")
    text = str(item)
    match = _OBJECT_LINE_RE.match(text)
    return match.group(1) if match else text


def parse_related_questions(raw: str, count: int) -> list[str]:
    text = (raw or "").strip()
    match = re.search(r"\[.*\]", text, re.DOTALL)
    items: list = []
    if match:
        try:
            items = json.loads(match.group(0))
        except ValueError:
            # Model nhỏ hay in list Python (nháy đơn) thay vì JSON.
            try:
                items = ast.literal_eval(match.group(0))
            except (ValueError, SyntaxError):
                items = []
    if not isinstance(items, list) or not items:
        # Model không trả JSON: lấy từng dòng có dấu hỏi.
        items = [line for line in text.splitlines() if "?" in line]
    questions: list[str] = []
    for item in items:
        value = re.sub(r"^[\s\-*\d.)]+", "", _question_text(item)).strip().strip('"')
        if value and value not in questions:
            questions.append(value[:300])
    return questions[:count]
