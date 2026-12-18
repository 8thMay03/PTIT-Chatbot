import { NotePencil, SidebarSimple } from "@phosphor-icons/react";

interface Props {
  onExpand: () => void;
  onNew: () => void;
}

const BUTTON =
  "grid size-8 place-items-center rounded-[var(--v2-radius)] text-[var(--muted-foreground)] transition-colors hover:bg-[var(--muted)] hover:text-[var(--foreground)]";

/** Nút mở lại thanh bên + hội thoại mới, hiện ở góc trên trái khi cột lịch sử đã thu gọn. */
export function SidebarRail({ onExpand, onNew }: Props) {
  return (
    <div className="absolute left-3 top-2.5 z-20 flex items-center gap-0.5">
      <button
        type="button"
        aria-label="Mở thanh bên"
        title="Mở thanh bên (Ctrl+B)"
        aria-keyshortcuts="Control+B"
        onClick={onExpand}
        className={BUTTON}
      >
        <SidebarSimple className="size-4" aria-hidden="true" />
      </button>
      <button type="button" aria-label="Hội thoại mới" onClick={onNew} className={BUTTON}>
        <NotePencil className="size-4" aria-hidden="true" />
      </button>
    </div>
  );
}
