import { BookOpen, Building2, Calendar, CreditCard, GraduationCap, HelpCircle } from "lucide-react";
import { motion } from "motion/react";
import type { SuggestedQuestion } from "@/api/types";
import { resolveGroupTone, useMotionPresets, type GroupTone } from "@/components/common";
import { cn } from "@/lib/utils";

const BENTO_PALETTE: Record<
  GroupTone,
  { bg: string; fg: string; icon: typeof CreditCard }
> = {
  hocphi: { bg: "var(--g-hocphi)", fg: "var(--g-hocphi-fg)", icon: CreditCard },
  quyche: { bg: "var(--g-quyche)", fg: "var(--g-quyche-fg)", icon: BookOpen },
  hocvu: { bg: "var(--g-hocvu)", fg: "var(--g-hocvu-fg)", icon: GraduationCap },
  lichthi: { bg: "var(--g-lichthi)", fg: "var(--g-lichthi-fg)", icon: Calendar },
  doisong: { bg: "var(--g-doisong)", fg: "var(--g-doisong-fg)", icon: Building2 },
  faq: { bg: "var(--muted)", fg: "var(--muted-foreground)", icon: HelpCircle },
};

// Câu chưa gắn nhóm tri thức tô màu theo vị trí ô để lưới vẫn đủ sắc như thiết kế.
const POSITION_TONES: GroupTone[] = ["hocphi", "lichthi", "quyche", "hocvu", "doisong"];

function tileTone(groupName: string | null | undefined, index: number): GroupTone {
  const tone = resolveGroupTone(groupName);
  return tone === "faq" ? POSITION_TONES[index % POSITION_TONES.length] : tone;
}

function tileLayoutClasses(index: number, total: number): {
  spanClass: string;
  horizontal: boolean;
  hasIconBox: boolean;
  leadText: boolean;
} {
  if (total >= 5) {
    if (index === 0) {
      return { spanClass: "col-span-2 order-1", horizontal: false, hasIconBox: true, leadText: true };
    }
    if (index === 1) {
      return { spanClass: "row-span-2 order-2", horizontal: false, hasIconBox: true, leadText: false };
    }
    if (index === 2) {
      return { spanClass: "order-3", horizontal: false, hasIconBox: false, leadText: false };
    }
    if (index === 3) {
      return { spanClass: "col-span-2 order-5 lg:order-4", horizontal: true, hasIconBox: true, leadText: false };
    }
    return { spanClass: "order-4 lg:order-5", horizontal: false, hasIconBox: false, leadText: false };
  }

  if (total === 4 && index === 0) {
    return { spanClass: "col-span-2", horizontal: false, hasIconBox: true, leadText: true };
  }
  if (total === 4 && index === 3) {
    return { spanClass: "col-span-2 lg:col-span-4", horizontal: true, hasIconBox: true, leadText: false };
  }
  if (index === 0 && total >= 2) {
    return { spanClass: "col-span-2", horizontal: false, hasIconBox: true, leadText: true };
  }
  return { spanClass: "", horizontal: false, hasIconBox: index === 0, leadText: false };
}

interface SuggestedBentoProps {
  items: SuggestedQuestion[];
  onPick: (item: SuggestedQuestion) => void;
  disabled?: boolean;
}

/**
 * Lưới câu hỏi phổ biến dạng bento (M2 2 cột điện thoại, W1b 4 cột web — CN04).
 */
export function SuggestedBento({ items, onPick, disabled = false }: SuggestedBentoProps) {
  const presets = useMotionPresets();
  if (!items.length) return null;

  return (
    <motion.div
      variants={presets.stagger(0.09, presets.reduced ? 0 : 0.14)}
      initial="hidden"
      animate="show"
      className="grid auto-rows-[minmax(104px,auto)] grid-cols-2 gap-2 lg:auto-rows-[minmax(116px,auto)] lg:grid-cols-4 lg:gap-2.5"
    >
      {items.map((item, index) => {
        const tone = tileTone(item.group_name, index);
        const palette = BENTO_PALETTE[tone];
        const Icon = palette.icon;
        const layout = tileLayoutClasses(index, items.length);

        return (
          <motion.button
            key={item.id}
            type="button"
            disabled={disabled}
            layoutId={presets.reduced ? undefined : `bento-${item.id}`}
            variants={presets.bentoItem}
            whileHover={
              presets.reduced || disabled
                ? undefined
                : { y: -3, boxShadow: "0 10px 24px -8px rgba(28, 27, 26, 0.14)" }
            }
            whileTap={presets.reduced || disabled ? undefined : { scale: 0.98 }}
            onClick={() => onPick(item)}
            style={{ backgroundColor: palette.bg }}
            className={cn(
              "flex cursor-pointer rounded-[16px] border border-[rgba(28,27,26,0.05)] p-3.5 text-left text-[var(--foreground)] transition-shadow focus-visible:outline-2 focus-visible:outline-[var(--ui-ring)] lg:p-[18px]",
              layout.horizontal ? "flex-row items-center gap-3 lg:gap-3.5" : "flex-col justify-between gap-3",
              layout.spanClass,
              disabled && "cursor-not-allowed opacity-60"
            )}
          >
            {layout.horizontal ? (
              <>
                <span
                  className="grid size-[30px] shrink-0 place-items-center rounded-[9px] bg-white/75 lg:size-[34px] lg:rounded-[10px]"
                  style={{ color: palette.fg }}
                >
                  <Icon className="size-4 lg:size-[17px]" aria-hidden="true" />
                </span>
                <span className="flex min-w-0 flex-1 flex-col gap-0.5">
                  {item.group_name ? (
                    <span
                      className="text-[11px] font-semibold uppercase leading-4 tracking-[0.04em]"
                      style={{ color: palette.fg }}
                    >
                      {item.group_name}
                    </span>
                  ) : null}
                  <span className="line-clamp-2 text-[15px] font-medium leading-[21px] tracking-[-0.005em] lg:text-[16px] lg:leading-[23px]">
                    {item.question}
                  </span>
                </span>
              </>
            ) : (
              <>
                <div className="flex w-full items-center justify-between gap-2">
                  {item.group_name ? (
                    <span
                      className="text-[11px] font-semibold uppercase leading-4 tracking-[0.04em]"
                      style={{ color: palette.fg }}
                    >
                      {item.group_name}
                    </span>
                  ) : (
                    <span />
                  )}
                  {layout.hasIconBox ? (
                    <span
                      className="grid size-[30px] shrink-0 place-items-center rounded-[9px] bg-white/75 lg:size-[34px] lg:rounded-[10px]"
                      style={{ color: palette.fg }}
                    >
                      <Icon className="size-4 lg:size-[17px]" aria-hidden="true" />
                    </span>
                  ) : null}
                </div>
                <span
                  className={cn(
                    "line-clamp-3 font-medium tracking-[-0.005em]",
                    layout.leadText
                      ? "text-[17px] leading-6 lg:text-[18px] lg:leading-[25px]"
                      : "text-[15px] leading-[21px] lg:text-[16px] lg:leading-[23px]"
                  )}
                >
                  {item.question}
                </span>
              </>
            )}
          </motion.button>
        );
      })}
    </motion.div>
  );
}
