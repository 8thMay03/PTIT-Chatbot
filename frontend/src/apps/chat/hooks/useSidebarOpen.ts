import { useCallback, useState } from "react";

const STORAGE_KEY = "ptit.chat.sidebar";

function readStored(): boolean {
  try {
    return window.localStorage.getItem(STORAGE_KEY) !== "closed";
  } catch {
    return true;
  }
}

/** Trạng thái mở/thu gọn cột lịch sử trên web, nhớ giữa các lần mở trang. */
export function useSidebarOpen(): [boolean, (open: boolean) => void] {
  const [open, setOpen] = useState(readStored);
  const update = useCallback((next: boolean) => {
    setOpen(next);
    try {
      window.localStorage.setItem(STORAGE_KEY, next ? "open" : "closed");
    } catch {
      // Trình duyệt chặn localStorage: chỉ nhớ trong phiên hiện tại.
    }
  }, []);
  return [open, update];
}
