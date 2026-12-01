import { cn } from "cn";
import { Badge } from "@/components/ui/badge";

export type GroupTone = "hocphi" | "lichthi" | "quyche" | "hocvu" | "doisong" | "faq";

const TONE_CLASS: Record<GroupTone, string> = {
  hocphi: "bg-[var(--g-hocphi)] text-[var(--g-hocphi-fg)]",
  lichthi: "bg-[var(--g-lichthi)] text-[var(--g-lichthi-fg)]",
  quyche: "bg-[var(--g-quyche)] text-[var(--g-quyche-fg)]",
  hocvu: "bg-[var(--g-hocvu)] text-[var(--g-hocvu-fg)]",
  doisong: "bg-[var(--g-doisong)] text-[var(--g-doisong-fg)]",
  faq: "bg-[var(--muted)] text-[var(--muted-foreground)]",
};

const PALETTE_ORDER: GroupTone[] = ["hocphi", "lichthi", "quyche", "hocvu", "doisong"];

function fold(value: string): string {
  return value
    .normalize("NFD")
    .replace(/[\u0300-\u036f]/g, "")
    .replace(/[đĐ]/g, "d")
    .toLowerCase();
}

export function resolveGroupTone(name: string | null | undefined): GroupTone {
  const text = fold(name ?? "");
  if (!text || text.includes("faq") || text.includes("mac dinh")) return "faq";
  if (text.includes("hoc phi") || text.includes("tai chinh")) return "hocphi";
  if (text.includes("lich thi") || text.includes("tuyen sinh")) return "lichthi";
  if (text.includes("quy che") || text.includes("dao tao")) return "quyche";
  if (text.includes("hoc vu") || text.includes("thu tuc")) return "hocvu";
  if (text.includes("doi song") || text.includes("ky tuc") || text.includes("hoat dong")) return "doisong";
  let hash = 0;
  for (let i = 0; i < text.length; i++) hash = (hash * 31 + text.charCodeAt(i)) >>> 0;
  return PALETTE_ORDER[hash % PALETTE_ORDER.length];
}

export function GroupBadge({ name, className }: { name: string | null | undefined; className?: string }) {
  if (!name) return null;
  const tone = resolveGroupTone(name);
  return (
    <Badge variant="outline" className={cn("h-[22px] border-transparent px-2 text-xs font-medium", TONE_CLASS[tone], className)}>
      {name}
    </Badge>
  );
}
