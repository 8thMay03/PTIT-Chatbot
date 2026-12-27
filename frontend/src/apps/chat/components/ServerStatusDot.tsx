import { cn } from "@/lib/utils";
import type { ServerHealth } from "@/apps/chat/hooks/useServerHealth";

const LABEL: Record<Exclude<ServerHealth, "unknown">, string> = {
  ok: "Máy chủ sẵn sàng",
  degraded: "Máy chủ đang suy giảm",
  down: "Mất kết nối máy chủ",
};

const COLOR: Record<Exclude<ServerHealth, "unknown">, string> = {
  ok: "bg-[var(--ui-success)]",
  degraded: "bg-[var(--ui-warning)]",
  down: "bg-[var(--destructive)]",
};

/** Chấm 8 px báo trạng thái máy chủ; chưa có kết quả đầu tiên thì không hiện. */
export function ServerStatusDot({ state, className }: { state: ServerHealth; className?: string }) {
  if (state === "unknown") return null;
  return (
    <span
      role="img"
      aria-label={LABEL[state]}
      title={LABEL[state]}
      data-state={state}
      className={cn("inline-block size-2 shrink-0 rounded-full", COLOR[state], className)}
    />
  );
}
