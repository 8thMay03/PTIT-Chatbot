import { History } from "lucide-react";

export function HistoryButton({ onClick, label = "Lịch sử hội thoại" }: { onClick: () => void; label?: string }) {
  return (
    <button
      className="grid size-10 shrink-0 place-items-center rounded-[var(--v2-radius)] text-[var(--foreground)] hover:bg-[var(--muted)]"
      type="button"
      aria-label={label}
      onClick={onClick}
    >
      <History className="size-5" aria-hidden="true" />
    </button>
  );
}
