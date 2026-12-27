import { useEffect, useState } from "react";
import { api } from "@/api/http";

export type ServerHealth = "unknown" | "ok" | "degraded" | "down";

const CHECK_INTERVAL_MS = 60_000;
const CHECK_TIMEOUT_MS = 10_000;

/** Hỏi GET /api/health khi mở trang, mỗi 60 giây, khi có lại mạng; tạm dừng lúc tab ẩn. */
export function useServerHealth(intervalMs = CHECK_INTERVAL_MS): ServerHealth {
  const [state, setState] = useState<ServerHealth>("unknown");

  useEffect(() => {
    let controller: AbortController | null = null;
    let timer: number | null = null;

    const check = async () => {
      controller?.abort();
      const current = new AbortController();
      controller = current;
      try {
        const result = await api<{ status?: string }>("health", { signal: current.signal, timeout: CHECK_TIMEOUT_MS });
        setState(result.status === "ok" ? "ok" : "degraded");
      } catch {
        if (!current.signal.aborted) setState("down");
      }
    };

    const start = () => {
      if (timer !== null) return;
      void check();
      timer = window.setInterval(() => void check(), intervalMs);
    };
    const stop = () => {
      if (timer !== null) window.clearInterval(timer);
      timer = null;
      controller?.abort();
    };
    const onVisibility = () => (document.visibilityState === "hidden" ? stop() : start());
    const onOnline = () => void check();

    if (document.visibilityState !== "hidden") start();
    document.addEventListener("visibilitychange", onVisibility);
    window.addEventListener("online", onOnline);
    return () => {
      stop();
      document.removeEventListener("visibilitychange", onVisibility);
      window.removeEventListener("online", onOnline);
    };
  }, [intervalMs]);

  return state;
}
