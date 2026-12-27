import { Badge } from "@/components/ui/badge";
import { cn } from "@/lib/utils";
import { resolveGroupTone, type GroupTone } from "./groupTone";

const TONE_CLASS: Record<GroupTone, string> = {
  hocphi: "bg-[var(--g-hocphi)] text-[var(--g-hocphi-fg)]",
  lichthi: "bg-[var(--g-lichthi)] text-[var(--g-lichthi-fg)]",
  quyche: "bg-[var(--g-quyche)] text-[var(--g-quyche-fg)]",
  hocvu: "bg-[var(--g-hocvu)] text-[var(--g-hocvu-fg)]",
  doisong: "bg-[var(--g-doisong)] text-[var(--g-doisong-fg)]",
  faq: "bg-[var(--muted)] text-[var(--muted-foreground)]",
};

export function GroupBadge({ name, className }: { name: string | null | undefined; className?: string }) {
  if (!name) return null;
  const tone = resolveGroupTone(name);
  return (
    <Badge variant="outline" className={cn("h-[22px] border-transparent px-2 text-xs font-medium", TONE_CLASS[tone], className)}>
      {name}
    </Badge>
  );
}
