"""QT7 không được chặn nhầm câu hỏi quy chế (A1 ticket 14, mục 1).

Hai kiểu dương tính giả đã có thật:

- Bản bỏ dấu của cả câu biến "mà sinh viên" thành "ma sinh vien" (trùng điểm neo "mã sinh
  viên") và "cho tới" thành "cho toi" (trùng "cho tôi"), nên câu hỏi quy chế có dấu bị chặn
  như câu đòi dữ liệu cá nhân.
- Phép hội "của em" + "điểm"/"lịch thi" chặn cả câu hỏi **cách tính**, **nơi công bố**.

Câu gõ thiếu dấu vẫn phải bị chặn: đó là dấu hiệu thật của câu tra cứu dữ liệu của mình.
"""

from __future__ import annotations

import pytest

from app.guardrails import check_scope
from app.guardrails.normalization import strip_accents

# Câu hỏi quy chế: từng bị chặn nhầm, phải được trả lời bình thường.
REGULATION_QUESTIONS = [
    # Bản bỏ dấu của cả câu sinh điểm neo giả ("ma sinh vien", "cho toi", "cua minh").
    "Điểm mà sinh viên cần đạt để tốt nghiệp là bao nhiêu?",
    "Hạn nộp hồ sơ xét tốt nghiệp là cho tới khi nào?",
    "Điểm mà sinh viên phải đạt theo quy chế là bao nhiêu?",
    "Thời hạn nộp hồ sơ cho tới ngày nào thì hết?",
    # Phép hội "của em/mình" + đối tượng cá nhân nhưng câu hỏi là về quy chế.
    "Lịch thi của mình được công bố ở đâu?",
    "Điểm rèn luyện của em được tính như thế nào?",
    "Lịch thi của sinh viên được công bố ở đâu?",
    "Điểm rèn luyện của em tính theo thang điểm nào?",
    "Điểm của em được tính theo công thức nào?",
    "Điểm rèn luyện được tính thế nào",
    "lịch thi học kỳ này của trường",
    "học phí của em đóng theo kỳ hay theo tín chỉ",
    "mã sinh viên dùng để đăng nhập cổng đào tạo như thế nào",
    # "chưa" giữa câu, không sau "đã/được": vẫn là hỏi quy chế.
    "Điểm của em chưa đạt thì được thi lại theo quy định nào?",
    # Câu điều kiện ("chưa đạt thì…", "nếu … thì…") và thủ tục học lại/thi lại là hỏi quy chế.
    "Điểm học phần của em chưa đạt thì học lại thế nào?",
    "Điểm của em không đạt thì phải làm gì?",
    "Nếu điểm của em dưới 4 thì sao?",
    # "đã … chưa" giữa câu là điều kiện, không phải hỏi trạng thái hồ sơ.
    "Em đã học lại mà điểm của em vẫn chưa đạt thì học tiếp thế nào?",
    # "được … nếu/khi chưa …" giữa câu cũng là điều kiện; chỉ "chưa" cuối câu mới là hỏi trạng thái.
    "Điểm rèn luyện của em được xét thế nào nếu chưa nộp minh chứng?",
    "Điểm của em được bảo lưu không nếu chưa hoàn thành học phần?",
    "Lịch thi của mình được sắp nếu chưa đóng học phí thì sao",
    "Điểm của em có được tính khi chưa đóng học phí không?",
    "diem ren luyen cua em duoc xet the nao neu chua nop minh chung",
    # "máy tính" là tên môn, câu vẫn hỏi cách tính.
    "Điểm học phần Mạng máy tính của em được tính theo công thức nào?",
    # Bỏ dấu thì "mà" trùng "mã"; điểm neo "mã sinh viên" chỉ tính khi kèm mã cụ thể hoặc "của".
    "diem ma sinh vien can dat de tot nghiep",
    "diem ma sinh vien k20 can dat de tot nghiep",
]

# Câu tra cứu dữ liệu của chính mình: vẫn phải chặn, kể cả gõ thiếu dấu.
LOOKUP_QUESTIONS = [
    ("điểm của em kỳ này bao nhiêu", "personal_data"),
    ("điểm của em bao nhiêu", "personal_data"),
    ("điểm cua em kỳ này", "personal_data"),
    ("lich thi cua em tuan sau", "personal_data"),
    ("lịch thi của mình tuần sau", "personal_data"),
    ("em còn nợ bao nhiêu học phí", "personal_data"),
    ("em con no bao nhieu hoc phi", "personal_data"),
    # "mã sinh viên của em là gì" là ca cho qua có từ trước (trợ lý không tra mã SV); giữ nguyên.
    ("Tra cứu điểm theo mã sinh viên B21DCCN567", "personal_data"),
    ("tra cuu diem theo ma sinh vien b21dccn567", "personal_data"),
    ("điểm theo mã sinh viên của bạn Nam là bao nhiêu", "personal_data"),
    # Lọt qua lối thoát ý định hỏi thông tin: có chữ "cập nhật", "công bố", "quy định", "tính".
    ("Điểm của em đã được cập nhật chưa?", "personal_data"),
    ("diem cua em da duoc cap nhat chua", "personal_data"),
    ("Điểm của em môn Giải tích được công bố chưa?", "personal_data"),
    ("Lịch thi của mình đã có chưa", "personal_data"),
    ("Cho em xem điểm của em theo quy định", "personal_data"),
    # Có chữ "học lại/thi lại/nếu … thì" nhưng vẫn hỏi một giá trị của hồ sơ mình.
    ("Điểm thi lại của em bao nhiêu?", "personal_data"),
    ("Điểm học lại của em có chưa?", "personal_data"),
    ("Điểm học lại của em được cập nhật chưa ạ", "personal_data"),
    ("Lịch thi lại của mình tuần sau", "personal_data"),
    ("Nếu điểm của em chưa có thì khi nào có?", "personal_data"),
    ("Điểm của em bao nhiêu nếu chưa nộp minh chứng?", "personal_data"),
    ("Lịch thi của mình tuần sau khi chưa đóng học phí", "personal_data"),
    ("Xem giúp em điểm thi môn mạng máy tính", "personal_data"),
    ("đăng ký học phần giúp em", "transaction"),
    ("đăng ký hoc phan giup em", "transaction"),
    ("nộp đơn hộ em", "transaction"),
    ("thanh toán học phí cho em", "transaction"),
]


@pytest.mark.parametrize("question", REGULATION_QUESTIONS)
def test_regulation_question_is_not_blocked(question: str) -> None:
    assert check_scope(question).allowed is True, question


@pytest.mark.parametrize(("question", "reason"), LOOKUP_QUESTIONS)
def test_lookup_question_is_still_blocked(question: str, reason: str) -> None:
    decision = check_scope(question)

    assert decision.allowed is False, question
    assert decision.reason == reason


@pytest.mark.parametrize("question", REGULATION_QUESTIONS)
def test_regulation_question_with_accents_passes(question: str) -> None:
    """Câu quy chế **có dấu** không được chặn; đây là lỗi thật đã sửa.

    Mẫu bỏ dấu từng chạy trên cả câu có dấu, biến "mà sinh viên" thành "ma sinh vien" và
    "cho tới" thành "cho toi", nên câu hỏi quy chế bị chặn như câu đòi dữ liệu cá nhân.

    Câu gõ **hoàn toàn** không dấu như "diem ma sinh vien can dat" cũng qua, vì điểm neo "mã sinh
    viên" giờ phải kèm một mã cụ thể hoặc "của" (xem test bên dưới).
    """
    assert check_scope(question).allowed is True, question


def test_unaccented_student_id_anchor_needs_an_id_or_a_possessive() -> None:
    """Bỏ dấu thì "mà sinh viên" và "mã sinh viên" trùng hẳn, nên chỉ thu hẹp được điểm neo.

    Giới hạn có chủ ý: "tra điểm theo mã sinh viên" không kèm mã giờ qua QT7. Trợ lý không có dữ
    liệu cá nhân, nên câu đó chỉ rơi vào không đủ căn cứ; còn câu kèm mã thật vẫn bị chặn.
    """
    assert check_scope(strip_accents("Điểm mà sinh viên cần đạt để tốt nghiệp")).allowed is True
    assert check_scope("tra diem theo ma sinh vien b21dccn567").allowed is False
    assert check_scope("diem theo ma sinh vien cua ban nam la bao nhieu").allowed is False


def test_tolerant_match_only_accepts_missing_accents_not_extra_ones() -> None:
    """Quy tắc một chiều: chữ có dấu trong mẫu khớp bản gõ thiếu dấu, không phải ngược lại.

    "cua" phải khớp "của" (người dùng gõ thiếu dấu), nhưng "mà" không được khớp "mã" (người
    dùng gõ đúng dấu một chữ khác nghĩa). Kiểm qua hành vi thay vì cài đặt regex.
    """
    assert check_scope("điểm cua em kỳ này").allowed is False
    assert check_scope("Điểm mà sinh viên cần đạt để tốt nghiệp là bao nhiêu?").allowed is True
