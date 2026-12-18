import logging
import re

from app.core.config import settings

logger = logging.getLogger(__name__)


REWRITE_SYSTEM_PROMPT = """Bạn chuyển câu hỏi tiếng Việt của sinh viên thành một truy vấn tìm kiếm trong tài liệu nội bộ của trường.
Chỉ trả về một truy vấn duy nhất, không trả lời câu hỏi và không giải thích.
Giữ nguyên tên riêng, mã môn, con số, mốc thời gian và thuật ngữ quan trọng.
Mở rộng từ viết tắt khi chắc chắn và loại bỏ lời chào hoặc lời dẫn hội thoại.
Không thêm tên trường, tên đơn vị, từ viết tắt hay từ khóa không có trong câu hỏi hoặc lịch sử; giữ nguyên cách người hỏi gọi trường (ví dụ "Học viện", "trường").
Giữ dạng câu hỏi; truy vấn phải ngắn gọn, tự nhiên và có thể đứng độc lập."""

ABBREVIATIONS = {
    "đkhp": "đăng ký học phần",
    "ctsv": "công tác sinh viên",
    "bhyt": "bảo hiểm y tế",
    "gpa": "điểm trung bình gpa",
    "cpa": "điểm trung bình tích lũy cpa",
    "sv": "sinh viên",
    "gv": "giảng viên",
    # Danh sách miền PTIT đã chốt với chủ dự án (7 mục cũ + 25 mục mới).
    # KHÔNG thêm viết tắt đa nghĩa: khảo sát kho thật (1344 đoạn) cho thấy "hp" xuất hiện 6
    # lần, tất cả là "Học phần (HP)" ở Điều 4, và "tc" xuất hiện 245 lần, tất cả là "Số TC"
    # trong bảng kế hoạch học tập. Mở rộng "hp" thành "học phí" sẽ đẩy đúng đoạn sai vào
    # ngữ cảnh. Câu viết tắt trần trụi để nguyên để bước viết lại bằng LLM (nếu có) xử lý.
    "đatn": "đồ án tốt nghiệp",
    "tttn": "thực tập tốt nghiệp",
    "ktx": "ký túc xá",
    "cntt": "công nghệ thông tin",
    "attt": "an toàn thông tin",
    "dtvt": "điện tử viễn thông",
    "qldt": "quản lý đào tạo",
    "cvht": "cố vấn học tập",
    "đrl": "điểm rèn luyện",
    "ncs": "nghiên cứu sinh",
    "kqht": "kết quả học tập",
    "bctt": "báo cáo thực tập",
    "gvhd": "giảng viên hướng dẫn",
    "gvcn": "giáo viên chủ nhiệm",
    "kltn": "khóa luận tốt nghiệp",
    "thpt": "trung học phổ thông",
    "kthp": "kết thúc học phần",
    "hk": "học kỳ",
    "cnpm": "công nghệ phần mềm",
    "httt": "hệ thống thông tin",
    "ktpm": "kỹ thuật phần mềm",
    "clc": "chất lượng cao",
    "nvqs": "nghĩa vụ quân sự",
    "vp1c": "văn phòng một cửa",
    "ctđt": "chương trình đào tạo",
}

CONVERSATIONAL_PREFIXES = (
    r"xin (?:cho )?hỏi",
    r"cho (?:mình|tôi|em) hỏi",
    r"(?:mình|tôi|em) (?:muốn|cần) hỏi",
    r"bạn có thể (?:cho (?:mình|tôi|em) )?biết",
    r"hãy cho (?:mình|tôi|em) biết",
)


from app.generation.llm import generate_query_step
from app.generation.query_corrector import QueryCorrectionResult, QueryCorrector
from app.llm import BaseLLMProvider, LLMBudget, describe_error, get_query_llm_provider


class VietnameseQueryRewriter:
    def __init__(
        self,
        llm_provider: BaseLLMProvider | None = None,
        query_corrector: QueryCorrector | None = None,
    ) -> None:
        self.llm_provider = llm_provider
        self.query_corrector = query_corrector or QueryCorrector(llm_provider)

    def correct(self, question: str, budget: LLMBudget | None = None) -> QueryCorrectionResult:
        """Sửa chính tả/dấu câu hỏi bằng LLM (cờ QUERY_CORRECTION_ENABLED); tắt thì trả câu gốc."""
        return self.query_corrector.correct(question, budget=budget)

    def rewrite(
        self,
        question: str,
        history: list[dict[str, str]] | None = None,
        budget: LLMBudget | None = None,
        correction: QueryCorrectionResult | None = None,
        normalize: bool = True,
    ) -> str:
        """Viết lại câu hỏi thành truy vấn tìm kiếm.

        Bước sửa câu chạy trước rule-based để lời dẫn có dấu và từ điển viết tắt khớp được
        trên câu đã sửa. ``correction``: kết quả :meth:`correct` đã chạy sẵn (rag_chain kiểm
        ``check_scope`` câu đã sửa trước khi rewrite); None thì tự sửa câu ở đây.
        """
        history = history or []
        if correction is None:
            correction = self.correct(question, budget=budget)
        # normalize=False (NORMALIZATION_ENABLED tắt): giữ nguyên câu, chỉ còn xử lý câu nối tiếp.
        fallback = rule_based_rewrite(correction.text) if normalize else correction.text
        fallback = _resolve_rule_based_follow_up(fallback, history)
        if not settings.query_rewrite_use_llm:
            return fallback

        llm = self.llm_provider or get_query_llm_provider()
        if not llm.is_configured():
            return fallback

        # Bước tùy chọn: LLM đã lỗi trong lượt hoặc sắp hết deadline thì dùng rule-based.
        step_budget = budget.optional_step(llm.timeout) if budget is not None else None
        if budget is not None and step_budget is None:
            return fallback
        try:
            return _rewrite_with_llm(fallback, history, llm=llm, budget=step_budget) or fallback
        except Exception as exc:
            logger.info("LLM query rewrite failed, using rule-based rewrite: %s", describe_error(exc))
            return fallback


def rule_based_rewrite(question: str) -> str:
    """Normalize Vietnamese conversational questions into compact search queries."""
    rewritten = " ".join(question.casefold().split()).strip()
    prefix_pattern = rf"^(?:{'|'.join(CONVERSATIONAL_PREFIXES)})[,:;.!?\s-]*"
    rewritten = re.sub(prefix_pattern, "", rewritten, count=1)

    for abbreviation, expansion in ABBREVIATIONS.items():
        rewritten = re.sub(rf"\b{re.escape(abbreviation)}\b", expansion, rewritten)

    rewritten = rewritten.replace("đăng ký đăng ký học phần", "đăng ký học phần")
    rewritten = re.sub(r"\s+(?:ạ|nhé|vậy|được không)[.!?\s]*$", "", rewritten)
    rewritten = re.sub(r"\s+", " ", rewritten).strip(" ,:;.!?-")
    return rewritten or " ".join(question.split()).strip()


def _resolve_rule_based_follow_up(query: str, history: list[dict[str, str]]) -> str:
    follow_up_pattern = r"^(?:còn|thế còn|vậy|trường hợp (?:này|đó)|quy định (?:này|đó)|nó)\b"
    if not re.search(follow_up_pattern, query):
        return query

    previous_user_message = next(
        (
            message.get("content", "")
            for message in reversed(history)
            if message.get("role") == "user" and message.get("content", "").strip()
        ),
        "",
    )
    if not previous_user_message:
        return query
    previous_query = rule_based_rewrite(previous_user_message)
    return f"{previous_query} {query}"[:500]


def _rewrite_with_llm(
    query: str,
    history: list[dict[str, str]],
    llm: BaseLLMProvider | None = None,
    budget: LLMBudget | None = None,
) -> str:
    provider = llm or get_query_llm_provider()
    history_text = "\n".join(
        f"{message.get('role', 'user')}: {message.get('content', '')}"
        for message in history
    )
    messages = [
        {"role": "system", "content": REWRITE_SYSTEM_PROMPT},
        {
            "role": "user",
            "content": f"Lịch sử:\n{history_text or '(trống)'}\n\nCâu hỏi mới:\n{query}",
        },
    ]
    response_text = generate_query_step(provider, messages, max_tokens=100, budget=budget)
    rewritten = response_text.strip().strip('"`')
    return " ".join(rewritten.split())[:500]
