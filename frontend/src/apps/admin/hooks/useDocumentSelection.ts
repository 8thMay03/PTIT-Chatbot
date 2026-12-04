import { useCallback, useEffect, useMemo, useState } from "react";

/** Tập id đang tích chọn, dùng cho thanh thao tác hàng loạt của bảng tài liệu. */
export interface DocumentSelection {
  /** Id đang chọn, theo thứ tự được tích (ổn định khi hàng đổi vị trí). */
  selected: string[];
  selectedSet: Set<string>;
  count: number;
  /** `all`: mọi hàng đang hiển thị đã chọn; `some`: chọn một phần. */
  headerState: "none" | "some" | "all";
  /** Còn hàng nào để chọn tất cả không (ô header vô hiệu khi bảng rỗng). */
  canSelectAll: boolean;
  toggle: (id: string) => void;
  toggleAll: () => void;
  clear: () => void;
  isSelected: (id: string) => boolean;
}

/**
 * Chọn hàng loạt theo các hàng đang hiển thị.
 *
 * Ô chọn tất cả chỉ tác động lên `visibleIds` (hàng của bộ lọc hiện tại) và `headerState`
 * cũng tính trên đúng tập đó, nên tài liệu bị ẩn bởi bộ lọc không bao giờ bị xóa nhầm.
 * `resetKey` đổi (đổi tab lọc, đổi nhóm, tải lại danh sách) thì bỏ toàn bộ lựa chọn.
 */
export function useDocumentSelection(visibleIds: string[], resetKey: string): DocumentSelection {
  const [selected, setSelected] = useState<string[]>([]);

  useEffect(() => {
    setSelected([]);
  }, [resetKey]);

  const visibleSet = useMemo(() => new Set(visibleIds), [visibleIds]);
  // Hàng biến mất khỏi bộ lọc (đổi trạng thái sau khi lưu) thì bỏ khỏi lựa chọn.
  const live = useMemo(() => selected.filter((id) => visibleSet.has(id)), [selected, visibleSet]);
  const selectedSet = useMemo(() => new Set(live), [live]);

  const toggle = useCallback((id: string) => {
    setSelected((prev) => (prev.includes(id) ? prev.filter((item) => item !== id) : [...prev, id]));
  }, []);

  const toggleAll = useCallback(() => {
    setSelected((prev) => {
      const kept = prev.filter((id) => visibleSet.has(id));
      return kept.length === visibleSet.size ? [] : [...visibleSet];
    });
  }, [visibleSet]);

  const clear = useCallback(() => setSelected([]), []);

  const headerState: DocumentSelection["headerState"] =
    visibleSet.size === 0 || live.length === 0 ? "none" : live.length === visibleSet.size ? "all" : "some";

  return {
    selected: live,
    selectedSet,
    count: live.length,
    headerState,
    /** Không có hàng nào để chọn: ô chọn tất cả phải vô hiệu. */
    canSelectAll: visibleSet.size > 0,
    toggle,
    toggleAll,
    clear,
    isSelected: (id: string) => selectedSet.has(id),
  };
}
