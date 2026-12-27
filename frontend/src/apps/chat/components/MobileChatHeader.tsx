import { NotePencil } from "@phosphor-icons/react";
import { HistoryButton } from "@/apps/chat/components/HistoryButton";
import { ServerStatusDot } from "@/apps/chat/components/ServerStatusDot";
import type { ServerHealth } from "@/apps/chat/hooks/useServerHealth";

interface Props {
  title: string;
  subtitle: string;
  onOpenHistory: () => void;
  onNew: () => void;
  health?: ServerHealth;
}

/** Thanh trên cùng trên điện thoại: lịch sử, tiêu đề hội thoại, hội thoại mới. */
export function MobileChatHeader({ title, subtitle, onOpenHistory, onNew, health = "unknown" }: Props) {
  return (
    <header className="flex h-14 shrink-0 items-center justify-between border-b border-[var(--ui-border)] bg-[var(--background)] px-2">
      <HistoryButton onClick={onOpenHistory} label="Lịch sử hội thoại" />
      <div className="min-w-0 px-2 text-center">
        <div className="flex min-w-0 items-center justify-center gap-1.5">
          <span className="truncate text-[15px] font-semibold leading-5 tracking-[-0.01em]">{title}</span>
          <ServerStatusDot state={health} />
        </div>
        {subtitle ? (
          <div className="truncate text-xs leading-4 text-[var(--muted-foreground)]">{subtitle}</div>
        ) : null}
      </div>
      <button
        className="grid size-10 shrink-0 place-items-center rounded-[var(--v2-radius)] text-[var(--foreground)] hover:bg-[var(--muted)]"
        type="button"
        aria-label="Hội thoại mới"
        onClick={onNew}
      >
        <NotePencil className="size-5" aria-hidden="true" />
      </button>
    </header>
  );
}
