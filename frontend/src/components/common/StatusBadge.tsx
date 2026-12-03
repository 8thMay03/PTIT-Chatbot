import { cn } from "@/lib/utils";
import { Badge } from "@/components/ui/badge";
import type { DocumentStatus } from "@/api/types";

type DisplayStatus = DocumentStatus | "error" | "expired";

const STATUS_STYLE: Record<DisplayStatus, { label: string; tone: string }> = {
  active: { label: "Đang hiệu lực", tone: "bg-[var(--ui-success-soft)] text-[var(--ui-success)]" },
  needs_review: { label: "Chờ kiểm tra", tone: "bg-[var(--ui-warning-soft)] text-[var(--ui-warning)]" },
  processing: { label: "Chưa trích xuất", tone: "bg-[var(--ui-info-soft)] text-[var(--ui-info)]" },
  superseded: { label: "Đã bị thay thế", tone: "bg-[var(--muted)] text-[var(--muted-foreground)]" },
  deleted: { label: "Đã xóa", tone: "bg-[var(--destructive-soft)] text-[var(--destructive)]" },
  error: { label: "Lỗi", tone: "bg-[var(--destructive-soft)] text-[var(--destructive)]" },
  expired: { label: "Hết hạn", tone: "bg-[var(--ui-warning-soft)] text-[var(--ui-warning)]" },
};

export function StatusBadge({ status, className }: { status: DisplayStatus | string; className?: string }) {
  const item = STATUS_STYLE[status as DisplayStatus] ?? {
    label: status,
    tone: "bg-[var(--muted)] text-[var(--muted-foreground)]",
  };
  return (
    <Badge variant="outline" className={cn("h-[22px] gap-1.5 border-transparent px-2 text-xs font-medium", item.tone, className)}>
      <span className="size-1.5 rounded-full bg-current" aria-hidden="true" />
      {item.label}
    </Badge>
  );
}
