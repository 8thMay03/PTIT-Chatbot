"""Thứ tự ưu tiên đoạn sau xếp hạng lại (QT4 + A1): văn bản chính thức là khóa phụ, đối tượng là khóa chính.

Hai bước là **sắp xếp ổn định**, không phải bộ lọc: mọi đoạn vẫn còn trong danh sách, chỉ đổi thứ
tự. Vì Python ổn định (khóa bằng nhau giữ nguyên thứ tự vào), **lần sắp xếp sau là khóa chính**, nên
thứ tự ở đây là quyết định thiết kế chứ không phải chi tiết cài đặt:

1. Văn bản chính thức trước — chỉ là mức tin cậy của nguồn.
2. Đoạn khớp/áp dụng chung trước đoạn của khóa, ngành khác — khóa chính.

Đối tượng áp dụng quyết định quy định **có hiệu lực với người hỏi hay không**, nên phải thắng "chính
thức". Nếu làm ngược, đoạn "quy định K20 chính thức" (sai khóa của sinh viên D21) sẽ đứng trên
"thông báo D21 không chính thức" (đúng khóa) — câu trả lời sai cho chính người hỏi. Văn bản không áp
dụng cho người hỏi thì càng "chính thức" càng nguy hiểm.

Module này là hàm thuần trên dữ liệu đã gắn nhãn: không đọc cấu hình, không gọi mạng.
"""

from __future__ import annotations

from collections.abc import Callable

# Mức khớp đối tượng → bậc khi sắp xếp. Chỉ đoạn của khóa/ngành khác bị đẩy xuống; đoạn khớp và
# đoạn áp dụng chung giữ nguyên thứ tự liên quan gốc (RRF/reranker/round-robin).
_AUDIENCE_RANK = {"mismatch": 1}


def official_rank(context: dict) -> int:
    """0 = chính thức (hoặc chưa biết cờ), 1 = không chính thức.

    Đoạn thiếu cờ coi như chính thức để ưu tiên là no-op với kho cũ và với fake store trong test.
    """
    return 1 if context.get("is_official") is False else 0


def audience_rank(context: dict) -> int:
    """0 = đoạn khớp/áp dụng chung (hoặc chưa gắn nhãn), 1 = đoạn của khóa, ngành khác."""
    return _AUDIENCE_RANK.get(context.get("audience_match"), 0)


def order_contexts(
    contexts: list[dict],
    *,
    official: bool,
    audience: bool,
) -> list[dict]:
    """Ưu tiên văn bản chính thức (khóa phụ) rồi đối tượng áp dụng (khóa chính).

    Hai cờ tắt được riêng để bảng 3.5.3 đo từng cải tiến một. Tắt cả hai thì trả nguyên danh sách
    (cùng object) để đường cũ không tốn một lần sắp xếp.
    """
    if not contexts or not (official or audience):
        return contexts
    ordered = contexts
    if official:
        ordered = sorted(ordered, key=official_rank)
    if audience:
        ordered = sorted(ordered, key=audience_rank)
    return ordered


def official_loader(fetch: Callable[[list[str]], dict[str, bool]]) -> Callable[[list[dict]], list[dict]]:
    """Gắn ``is_official`` lên tập đoạn bằng một lượt tra theo lô.

    Không join bảng ``documents`` vào truy vấn vector: đường nhanh cố ý không join để giữ query plan
    HNSW. Tra theo lô giữ nguyên query plan và chỉ tốn một truy vấn nhỏ cho cả lượt.
    """

    def load(contexts: list[dict]) -> list[dict]:
        document_ids = sorted({str(item["document_id"]) for item in contexts if item.get("document_id")})
        if not document_ids:
            return contexts
        flags = fetch(document_ids)
        for context in contexts:
            flag = flags.get(str(context.get("document_id")))
            if flag is not None:
                context["is_official"] = bool(flag)
        return contexts

    return load
