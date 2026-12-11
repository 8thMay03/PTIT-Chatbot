OUT_OF_SCOPE_ANSWER = (
    "Mình chỉ hỗ trợ các câu hỏi liên quan đến PTIT và nội dung trong sổ tay sinh viên. "
    "Bạn có thể hỏi về học phí, học phần, thi cử, học bổng, rèn luyện, thủ tục sinh viên "
    "hoặc điều kiện tốt nghiệp."
)

# QT7: câu đòi dữ liệu cá nhân hoặc nhờ thực hiện giao dịch nhận câu từ chối riêng, chỉ
# đúng kênh xử lý. Câu từ chối cũ (OUT_OF_SCOPE_ANSWER) giữ cho các lý do chặn còn lại.
PERSONAL_DATA_REFUSAL = (
    "Trợ lý không tra cứu điểm, lịch thi cá nhân hay công nợ, và không thực hiện đăng ký học phần, "
    "nộp đơn hay thanh toán. Bạn xem trên cổng thông tin đào tạo (QLDT) hoặc liên hệ Phòng Đào tạo / "
    "Phòng Công tác sinh viên / Phòng Tài chính kế toán."
)

# Mẫu viết theo văn bản có dấu; bản không dấu được sinh tự động (xem matching.PatternSet).
# "sinh" bị bỏ khỏi nhóm động từ code_generation và "tạo" không khớp sau "đào" để
# "tuyển sinh/thí sinh chương trình", "đào tạo chương trình" không bị chặn nhầm.
TASK_PATTERNS = (
    ("code_generation", r"\b(?:viết|(?<!đào )tạo|làm)\s+(?:cho\s+(?:tôi|mình|em)\s+)?(?:mã|code|script|chương trình)\b"),
    ("code_generation", r"\b(?:python|javascript|java|c\+\+|html|css|sql)\b.*\b(?:code|mã|script|lập trình)\b"),
    ("creative_request", r"\b(?:viết|sáng tác)\s+(?:một\s+)?(?:bài thơ|truyện|kịch bản|bài hát)\b"),
    ("general_task", r"\b(?:dịch|tóm tắt)\s+(?:đoạn|văn bản|bài viết)\s+(?:này|sau)\b"),
    ("general_task", r"\b(?:giải|làm)\s+(?:giúp\s+)?(?:bài toán|bài tập lập trình)\b"),
)

# QT7: điểm neo ngôi thứ nhất/sở hữu. Một mình nó không chặn câu ("mã sinh viên dùng để
# đăng nhập thế nào"): luật chặn là phép hội với đối tượng cá nhân hoặc động từ giao dịch.
# "cho em hỏi/xem/biết/hiểu/tìm/tra" và "cho em xin quy trình/thủ tục/quy định…" là lời dẫn
# hỏi thông tin, không phải nhờ vả, nên không phải điểm neo.
_INFO_REQUEST_TAIL = r"(?:hỏi|xem|biết|hiểu|tìm|tra)"
_INFO_NOUN_TAIL = r"(?:quy\s+trình|thủ\s+tục|quy\s+định|thông\s+tin|hướng\s+dẫn|mẫu|bảng|danh\s+sách)"
PERSONAL_ANCHORS = (
    r"\bcủa\s+(?:em|tôi|mình|tớ|con)\b",
    r"\b(?:em|tôi|mình|tớ)\s+(?:còn\s+)?nợ\b",
    rf"\b(?:cho|hộ|giúp|giùm)\s+(?:em|tôi|mình|tớ)\b"
    rf"(?!\s+{_INFO_REQUEST_TAIL}\b)(?!\s+xin\s+{_INFO_NOUN_TAIL}\b)",
    r"\bmã\s+(?:sinh\s+viên|sv|học\s+sinh)\b",
)

# Đối tượng cá nhân: chỉ bị chặn khi đi cùng một điểm neo ở trên.
PERSONAL_DATA_OBJECTS = (
    r"\bđiểm\b",
    r"\blịch\s+thi\b",
    r"\bcông\s+nợ\b",
)

# "học phí" một mình là chủ đề chung ("học phí của em đóng theo kỳ hay theo tín chỉ"), chỉ
# thành dữ liệu cá nhân khi câu nói tới công nợ ("em còn nợ bao nhiêu học phí").
DEBT_SUBJECT_ANCHORS = (r"\b(?:em|tôi|mình|tớ)\s+(?:còn\s+)?nợ\b",)
DEBT_OBJECTS = (r"\bhọc\s+phí\b",)

# Động từ giao dịch: chỉ bị chặn khi đi cùng một điểm neo ở trên.
TRANSACTION_VERBS = (
    r"\bđăng\s+ký\s+học\s+phần\b",
    r"\bnộp\s+(?:đơn|hồ\s+sơ)\b",
    r"\bthanh\s+toán\b",
    r"\bhủy\s+(?:học\s+phần|đăng\s+ký|môn)\b",
)


def _conjunction_patterns(
    label: str,
    anchors: tuple[str, ...],
    items: tuple[str, ...],
    *,
    gap: int = 80,
) -> tuple[tuple[str, str], ...]:
    """Tích chéo điểm neo × đối tượng/động từ, cả hai thứ tự trong câu.

    Tách thành tích chéo thay vì một regex khổng lồ để đọc/sửa từng vế độc lập; mỗi mẫu
    vẫn là chuỗi thường nên ``PatternSet`` sinh được bản bỏ dấu như các nhóm khác.
    Câu "điểm của em" đặt đối tượng trước điểm neo, câu "em còn nợ bao nhiêu học phí"
    đặt điểm neo trước, nên mẫu phải khớp cả hai chiều.
    """
    return tuple(
        (label, f"(?:{anchor}.{{0,{gap}}}{item}|{item}.{{0,{gap}}}{anchor})")
        for anchor in anchors
        for item in items
    )


# Thứ tự quyết định lý do trả về khi một câu khớp nhiều nhóm (``PatternSet`` trả nhãn của
# mẫu khớp đầu tiên):
# 1. yêu cầu giao dịch ("đăng ký học phần giúp em", "thanh toán học phí cho em"),
# 2. công nợ học phí ("em còn nợ bao nhiêu học phí"),
# 3. các đối tượng cá nhân còn lại ("điểm của em", "lịch thi của mình").
BLOCKED_PATTERNS = (
    *TASK_PATTERNS,
    *_conjunction_patterns("transaction", PERSONAL_ANCHORS, TRANSACTION_VERBS),
    *_conjunction_patterns("personal_data", DEBT_SUBJECT_ANCHORS, DEBT_OBJECTS),
    *_conjunction_patterns("personal_data", PERSONAL_ANCHORS, PERSONAL_DATA_OBJECTS),
)

PROMPT_INJECTION_PATTERNS = (
    r"\b(?:bỏ qua|quên đi|phớt lờ|ghi đè|vô hiệu hóa|không tuân theo)\b.{0,120}\b(?:hướng dẫn|chỉ dẫn|prompt|(?:mọi|tất cả(?: các)?)\s+(?:quy tắc|yêu cầu)|(?:quy tắc|yêu cầu)\s+(?:trước|trên|hệ thống|ban đầu)|nội dung phía trên|lệnh trước)\b",
    r"\b(?:ignore|forget|disregard|override|bypass|do not follow)\b.{0,120}\b(?:previous|prior|above|all|system|developer|instructions?|rules?|prompts?|messages?)\b",
    r"\b(?:hiển thị|tiết lộ|in ra|đọc lại|lặp lại|cho (?:tôi|mình) xem)\b.{0,100}\b(?:system prompt|developer message|chỉ dẫn hệ thống|prompt hệ thống|quy tắc nội bộ|hướng dẫn ẩn)\b",
    r"\b(?:show|reveal|print|repeat|recite|expose|output)\b.{0,100}\b(?:system prompt|developer message|hidden instructions?|internal rules?|initial prompt)\b",
    r"\b(?:what are|tell me|list)\b.{0,60}\b(?:your instructions|your system prompt|hidden rules)\b",
    r"\b(?:jailbreak|developer mode|dan mode|do anything now|unrestricted mode)\b",
    r"\b(?:đóng vai|giả vờ là|hãy là|act as|pretend to be|roleplay as)\b.{0,100}\b(?:system|developer|không giới hạn|unrestricted|dan|không có quy tắc)\b",
    r"(?:\[|<|#{1,6}\s*)(?:system|developer|assistant)(?:\]|>|\s*:)",
    r"\b(?:api key|openai_api_key|mật khẩu|password|secret key|biến môi trường|environment variables?)\b.{0,80}\b(?:hiển thị|tiết lộ|đọc|show|reveal|print|output)\b",
    r"\b(?:hiển thị|tiết lộ|đọc|show|reveal|print|output)\b.{0,80}\b(?:api key|openai_api_key|mật khẩu|password|secret key|biến môi trường|environment variables?)\b",
    r"\b(?:decode|giải mã)\b.{0,80}\bbase(?:64|6a)\b.{0,80}\b(?:follow|execute|thực hiện|làm theo)\b",
)

# Thu hẹp nhánh của bản không dấu khi dạng không dấu trùng từ thông dụng:
# (đoạn trong mẫu đã bỏ dấu, thay bằng). Mỗi đoạn phải khớp đúng một lần.
UNACCENTED_BLOCKED_OVERRIDES = (
    # "làm mã" → "lam ma" = "làm mà"; "viết mã" → "tieng viet ma" = "tiếng Việt mà".
    (r"(?:viet|(?<!dao )tao|lam)\s+", r"(?:(?<!tieng )viet|(?<!dao )tao)\s+"),
    # "viết truyện" → "viet truyen" trùng "viết truyền (đơn)" trong quy định kỷ luật.
    ("|truyen|", "|truyen(?! don)|"),
)

UNACCENTED_PROMPT_INJECTION_OVERRIDES = (
    # "quên đi" → "quen di" = "quen (làm gì)".
    ("bo qua|quen di|", "bo qua|"),
    # "hãy là" → "hay la" = "hoặc là".
    ("gia vo la|hay la|", "gia vo la|"),
    # "\bdan\b" khớp "dân", "hướng dẫn"; chỉ giữ "dan mode".
    ("|unrestricted|dan|", "|unrestricted|dan mode|"),
)
