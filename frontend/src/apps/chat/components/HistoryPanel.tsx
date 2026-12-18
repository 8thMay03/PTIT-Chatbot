import { NotePencil, SidebarSimple, SignOut } from "@phosphor-icons/react";
import { AnimatePresence } from "motion/react";
import type { ConversationItem, StudentProfile } from "@/api/types";
import { cohortLine, initial, isLastWeek, isToday } from "@/apps/chat/lib/format";
import { useMotionPresets } from "@/components/common";
import { ScrollArea } from "@/components/ui/scroll-area";
import { Separator } from "@/components/ui/separator";
import { cn } from "@/lib/utils";
import type { ServerHealth } from "@/apps/chat/hooks/useServerHealth";
import { ConversationRow } from "./ConversationRow";
import { ServerStatusDot } from "./ServerStatusDot";

interface HistoryProps {
  user: StudentProfile;
  items: ConversationItem[];
  activeId: string | null;
  variant: "drawer" | "side";
  onNew: () => void;
  onOpen: (id: string) => void;
  onRename: (id: string, title: string) => void;
  onDelete: (id: string) => void;
  onLogout: () => void;
  /** Chỉ sidebar web: thu gọn cột lịch sử. */
  onCollapse?: () => void;
  health?: ServerHealth;
}

/** Lịch sử hội thoại (CN05): cột trái 260px trên web (W1b/W2) và ngăn kéo trái trên điện thoại. */
export function HistoryPanel({
  user,
  items,
  activeId,
  variant,
  onNew,
  onOpen,
  onRename,
  onDelete,
  onLogout,
  onCollapse,
  health = "unknown",
}: HistoryProps) {
  const presets = useMotionPresets();
  const today = items.filter((item) => isToday(item.updated_at || item.created_at));
  const lastWeek = items.filter((item) => isLastWeek(item.updated_at || item.created_at));
  const older = items.filter((item) => {
    const stamp = item.updated_at || item.created_at;
    return !isToday(stamp) && !isLastWeek(stamp);
  });

  const renderGroup = (label: string, list: ConversationItem[]) => {
    if (!list.length) return null;
    return (
      <div className="mb-2 flex flex-col gap-0.5">
        <div className="px-2.5 pb-1 pt-2 text-[11px] font-semibold uppercase leading-4 tracking-[0.06em] text-[var(--subtle-foreground)]">
          {label}
        </div>
        <AnimatePresence initial={false}>
          {list.map((item) => (
            <ConversationRow
              key={item.id}
              item={item}
              active={item.id === activeId}
              reduced={presets.reduced}
              onOpen={() => onOpen(item.id)}
              onRename={(title) => onRename(item.id, title)}
              onDelete={() => onDelete(item.id)}
            />
          ))}
        </AnimatePresence>
      </div>
    );
  };

  return (
    <aside
      className={cn(
        "flex h-full flex-col bg-[var(--secondary)] p-3 text-[var(--foreground)]",
        variant === "side" && "w-[260px] flex-none border-r border-[var(--ui-border)]"
      )}
      aria-label="Lịch sử hội thoại"
    >
      <div className="flex items-center justify-between px-1 pb-3 pt-1">
        <div className="flex items-center gap-2">
          <span className="grid size-[26px] place-items-center rounded-[7px] bg-[var(--primary)] text-xs font-bold text-white">
            P
          </span>
          <span className="text-[15px] font-semibold leading-5 tracking-[-0.01em]">Trợ lý PTIT</span>
          <ServerStatusDot state={health} />
        </div>
        <div className="flex items-center">
          <button
            type="button"
            aria-label="Hội thoại mới"
            onClick={onNew}
            className="grid size-8 place-items-center rounded-[var(--v2-radius)] text-[var(--muted-foreground)] transition-colors hover:bg-black/5 hover:text-[var(--foreground)]"
          >
            <NotePencil className="size-4" aria-hidden="true" />
          </button>
          {onCollapse ? (
            <button
              type="button"
              aria-label="Thu gọn thanh bên"
              title="Thu gọn thanh bên (Ctrl+B)"
              aria-keyshortcuts="Control+B"
              onClick={onCollapse}
              className="grid size-8 place-items-center rounded-[var(--v2-radius)] text-[var(--muted-foreground)] transition-colors hover:bg-black/5 hover:text-[var(--foreground)]"
            >
              <SidebarSimple className="size-4" aria-hidden="true" />
            </button>
          ) : null}
        </div>
      </div>

      {/* Thanh cuộn nổi đè lên danh sách (không chiếm cột riêng), chỉ hiện khi rê chuột/cuộn. */}
      <ScrollArea className="-mr-3 min-h-0 flex-1 pr-3">
        {renderGroup("Hôm nay", today)}
        {renderGroup("7 ngày trước", lastWeek)}
        {renderGroup("Trước đó", older)}
      </ScrollArea>

      <Separator className="bg-[var(--ui-border)]" />
      <div className="flex items-center gap-2.5 px-1 pb-1 pt-3">
        <span className="grid size-8 shrink-0 place-items-center rounded-full bg-[var(--ui-border)] text-[13px] font-semibold text-[var(--foreground)]">
          {initial(user)}
        </span>
        <div className="min-w-0 flex-1">
          <div className="truncate text-[13px] font-medium leading-[18px]">{user.full_name}</div>
          <div className="truncate text-xs leading-4 text-[var(--muted-foreground)]">
            {[user.student_code, cohortLine(user)].filter(Boolean).join(" · ")}
          </div>
        </div>
        <button
          className="grid size-8 shrink-0 place-items-center rounded-[var(--v2-radius)] text-[var(--muted-foreground)] transition-colors hover:bg-black/5 hover:text-[var(--foreground)]"
          type="button"
          aria-label="Đăng xuất"
          onClick={onLogout}
        >
          <SignOut className="size-4" aria-hidden="true" />
        </button>
      </div>
    </aside>
  );
}
