import type { DocumentItem } from "@/api/types";

/** Chia lô tài liệu theo cách xóa, khớp với `POST /documents/bulk-delete`. */
export function deletePlan(docs: DocumentItem[]) {
  /** Xóa mềm: giữ đoạn cho lịch sử trích dẫn. */
  const soft = docs.filter((doc) => doc.status === "active" || doc.status === "needs_review");
  /** Xóa hẳn: bản đã xóa hoặc chưa trích xuất xong. */
  const purge = docs.filter((doc) => doc.status === "deleted" || doc.status === "processing");
  /** Đã bị thay thế: giữ lại để xem lịch sử phiên bản. */
  const locked = docs.filter((doc) => doc.status === "superseded");
  return { soft, purge, locked };
}
