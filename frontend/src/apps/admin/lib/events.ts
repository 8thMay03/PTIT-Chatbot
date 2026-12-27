// Sự kiện trong trang quản trị cho các phần không chung cây state (ví dụ số đếm ở sidebar).
const DOCUMENTS_CHANGED = "admin:documents-changed";

/** Gọi khi số tài liệu thay đổi ngoài luồng điều hướng (ví dụ xóa cả nhóm). */
export function notifyDocumentsChanged(): void {
  window.dispatchEvent(new Event(DOCUMENTS_CHANGED));
}

/** Trả hàm hủy đăng ký, dùng thẳng làm cleanup của `useEffect`. */
export function onDocumentsChanged(listener: () => void): () => void {
  window.addEventListener(DOCUMENTS_CHANGED, listener);
  return () => window.removeEventListener(DOCUMENTS_CHANGED, listener);
}
