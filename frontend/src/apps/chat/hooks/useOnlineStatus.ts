import { useEffect, useState } from "react";
import { notify } from "@/lib/notify";

/** Theo dõi mất mạng; hiện/ẩn toast "Mất kết nối mạng" theo trạng thái. */
export function useOnlineStatus(): { offline: boolean; markOffline: () => void } {
  const [offline, setOffline] = useState(typeof navigator !== "undefined" && navigator.onLine === false);

  useEffect(() => {
    const on = () => setOffline(false);
    const off = () => setOffline(true);
    window.addEventListener("online", on);
    window.addEventListener("offline", off);
    return () => {
      window.removeEventListener("online", on);
      window.removeEventListener("offline", off);
    };
  }, []);

  useEffect(() => {
    if (offline) {
      notify.error("Mất kết nối mạng", "Kiểm tra mạng rồi bấm Thử lại.", { id: "chat-offline" });
    } else {
      notify.dismiss("chat-offline");
    }
  }, [offline]);

  return { offline, markOffline: () => setOffline(true) };
}
