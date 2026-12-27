import type { DocumentItem } from "@/api/types";

/**
 * Chia tài liệu được chọn theo cách `POST /documents/bulk-delete` xử lý.
 * Xóa là xóa hẳn, nên chỉ còn hai nhóm: xóa được và giữ lại để xem lịch sử phiên bản.
 */
export function deletePlan(docs: DocumentItem[]) {
  /** Đã bị thay thế: giữ lại để xem lịch sử phiên bản. */
  const locked = docs.filter((doc) => doc.status === "superseded");
  const removable = docs.filter((doc) => doc.status !== "superseded");
  return { removable, locked };
}
