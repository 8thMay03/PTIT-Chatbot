import {
  ArrowUpRight,
  BookOpen,
  Building2,
  Calendar,
  CreditCard,
  GraduationCap,
  MessageSquareText,
} from "lucide-react";
import { motion } from "motion/react";
import type { SuggestedQuestion } from "@/api/types";
import { resolveGroupTone, useMotionPresets, type GroupTone } from "@/components/common";
import { cn } from "@/lib/utils";

const CARD_PALETTE: Record<
  GroupTone,
  { bg: string; fg: string; icon: typeof CreditCard }
> = {
  hocphi: { bg: "var(--g-hocphi)", fg: "var(--g-hocphi-fg)", icon: CreditCard },
  quyche: { bg: "var(--g-quyche)", fg: "var(--g-quyche-fg)", icon: BookOpen },
  hocvu: { bg: "var(--g-hocvu)", fg: "var(--g-hocvu-fg)", icon: GraduationCap },
  lichthi: { bg: "var(--g-lichthi)", fg: "var(--g-lichthi-fg)", icon: Calendar },
  doisong: { bg: "var(--g-doisong)", fg: "var(--g-doisong-fg)", icon: Building2 },
  faq: { bg: "var(--muted)", fg: "var(--muted-foreground)", icon: MessageSquareText },
};

interface SuggestedBentoProps {
  items: SuggestedQuestion[];
  onPick: (item: SuggestedQuestion) => void;
  disabled?: boolean;
}

/**
 * Lưới câu hỏi phổ biến đồng nhất: 1 cột trên điện thoại, 2×2 trên màn rộng (CN04).
 */
export function SuggestedBento({ items, onPick, disabled = false }: SuggestedBentoProps) {
  const presets = useMotionPresets();
  if (!items.length) return null;

  const hasOddTail = items.length % 2 === 1;

  return (
    <motion.div
      variants={presets.stagger(0.06, presets.reduced ? 0 : 0.1)}
      initial="hidden"
      animate="show"
      className="grid grid-cols-1 gap-2.5 lg:grid-cols-2 lg:gap-3"
    >
      {items.map((item, index) => {
        const groupLabel = item.group_name?.trim() || "";
        const tone = resolveGroupTone(groupLabel);
        const palette = CARD_PALETTE[tone];
        const Icon = palette.icon;
        const spanFull = hasOddTail && index === items.length - 1;

        return (
          <motion.button
            key={item.id}
            type="button"
            disabled={disabled}
            title={item.question}
            layoutId={presets.reduced ? undefined : `bento-${item.id}`}
            variants={presets.bentoItem}
            whileTap={presets.reduced || disabled ? undefined : { scale: 0.985 }}
            onClick={() => onPick(item)}
            className={cn(
              "group flex min-h-[68px] w-full cursor-pointer items-center gap-3.5 rounded-[var(--radius)] border border-[var(--ui-border)] bg-[var(--card)] px-4 py-3 text-left text-[var(--foreground)] shadow-[var(--v2-shadow-xs)] transition-[border-color,box-shadow,background-color] duration-150 focus-visible:outline-2 focus-visible:outline-[var(--ui-ring)]",
              !disabled && "hover:border-[var(--input)] hover:shadow-[var(--v2-shadow-sm)]",
              spanFull && "lg:col-span-2",
              disabled && "cursor-not-allowed opacity-60"
            )}
          >
            <span
              className="grid size-9 shrink-0 place-items-center rounded-[10px]"
              style={{ backgroundColor: palette.bg, color: palette.fg }}
            >
              <Icon className="size-[17px]" aria-hidden="true" />
            </span>

            <span className="flex min-w-0 flex-1 flex-col justify-center gap-0.5">
              {groupLabel ? (
                <span
                  className="truncate text-[11px] font-semibold uppercase leading-4 tracking-[0.04em]"
                  style={{ color: palette.fg }}
                >
                  {groupLabel}
                </span>
              ) : null}
              <span className="line-clamp-2 text-sm font-medium leading-5 tracking-[-0.005em] text-[var(--foreground)]">
                {item.question}
              </span>
            </span>

            <ArrowUpRight
              className={cn(
                "size-4 shrink-0 text-[var(--subtle-foreground)] opacity-50 transition-all duration-150",
                !disabled &&
                  "group-hover:translate-x-0.5 group-hover:-translate-y-0.5 group-hover:text-[var(--primary)] group-hover:opacity-100"
              )}
              aria-hidden="true"
            />
          </motion.button>
        );
      })}
    </motion.div>
  );
}
