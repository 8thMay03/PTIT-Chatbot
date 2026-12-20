import { motion } from "motion/react";
import type { SuggestedQuestion } from "@/api/types";
import { resolveGroupTone, useMotionPresets, type GroupTone } from "@/components/common";
import { cn } from "@/lib/utils";
import { BentoWatermarkIcon } from "./BentoIcons";

const BENTO_PALETTE: Record<GroupTone, { bg: string; fg: string }> = {
  hocphi: { bg: "var(--g-hocphi)", fg: "var(--g-hocphi-fg)" },
  quyche: { bg: "var(--g-quyche)", fg: "var(--g-quyche-fg)" },
  hocvu: { bg: "var(--g-hocvu)", fg: "var(--g-hocvu-fg)" },
  lichthi: { bg: "var(--g-lichthi)", fg: "var(--g-lichthi-fg)" },
  doisong: { bg: "var(--g-doisong)", fg: "var(--g-doisong-fg)" },
  faq: { bg: "var(--muted)", fg: "var(--muted-foreground)" },
};

// Câu chưa gắn nhóm tri thức tô màu theo vị trí ô để lưới vẫn đủ sắc như thiết kế.
const POSITION_TONES: GroupTone[] = ["hocphi", "lichthi", "quyche", "hocvu", "doisong"];

function tileTone(groupName: string | null | undefined, index: number): GroupTone {
  const tone = resolveGroupTone(groupName);
  return tone === "faq" ? POSITION_TONES[index % POSITION_TONES.length] : tone;
}

function bentoGridClass(total: number): string {
  if (total >= 5) {
    return "grid auto-rows-[minmax(60px,auto)] grid-cols-2 gap-2.5 lg:grid-cols-3 lg:grid-rows-[repeat(5,minmax(56px,auto))] lg:gap-3";
  }
  if (total === 4) {
    return "grid grid-cols-2 grid-rows-[repeat(5,minmax(46px,auto))] gap-2.5 lg:grid-rows-[repeat(5,minmax(44px,auto))] lg:gap-3";
  }
  if (total === 3) {
    return "grid grid-cols-2 grid-rows-2 auto-rows-[minmax(116px,auto)] gap-2.5 lg:grid-cols-5 lg:gap-3";
  }
  if (total === 2) {
    return "grid grid-cols-2 auto-rows-[minmax(132px,auto)] gap-2.5 lg:gap-3";
  }
  return "grid grid-cols-1 auto-rows-[minmax(112px,auto)] gap-2.5 lg:gap-3";
}

function tileSpanClass(index: number, total: number): string {
  if (total >= 5) {
    if (index === 0) return "col-start-1 row-start-1 row-span-3 lg:col-start-1 lg:row-start-1 lg:row-span-3";
    if (index === 1) {
      return "col-span-2 col-start-1 row-start-6 min-h-[112px] lg:col-span-1 lg:col-start-3 lg:row-start-1 lg:row-span-5 lg:min-h-0";
    }
    if (index === 2) return "col-start-2 row-start-1 row-span-2 lg:col-start-2 lg:row-start-1 lg:row-span-2";
    if (index === 3) return "col-start-2 row-start-3 row-span-3 lg:col-start-2 lg:row-start-3 lg:row-span-3";
    if (index === 4) return "col-start-1 row-start-4 row-span-2 lg:col-start-1 lg:row-start-4 lg:row-span-2";
    return "";
  }
  if (total === 4) {
    if (index === 0) return "col-start-1 row-start-1 row-span-3";
    if (index === 1) return "col-start-2 row-start-1 row-span-2";
    if (index === 2) return "col-start-1 row-start-4 row-span-2";
    if (index === 3) return "col-start-2 row-start-3 row-span-3";
    return "";
  }
  if (total === 3) {
    if (index === 0) return "col-start-1 row-start-1 row-span-2 lg:col-span-2";
    if (index === 1) return "col-start-2 row-start-1 lg:col-start-3 lg:col-span-3";
    if (index === 2) return "col-start-2 row-start-2 lg:col-start-3 lg:col-span-3";
    return "";
  }
  return "";
}

interface SuggestedBentoProps {
  items: SuggestedQuestion[];
  onPick: (item: SuggestedQuestion) => void;
  disabled?: boolean;
}

/**
 * Lưới câu hỏi phổ biến dạng bento (M2 2 cột điện thoại, W1b 3 cột web — CN04).
 */
export function SuggestedBento({ items, onPick, disabled = false }: SuggestedBentoProps) {
  const presets = useMotionPresets();
  if (!items.length) return null;

  return (
    <motion.div
      variants={presets.stagger(0.09, presets.reduced ? 0 : 0.14)}
      initial="hidden"
      animate="show"
      className={bentoGridClass(items.length)}
    >
      {items.map((item, index) => {
        const tone = tileTone(item.group_name, index);
        const palette = BENTO_PALETTE[tone];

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
              "relative flex cursor-pointer flex-col items-start justify-start overflow-hidden rounded-[18px] p-4 text-left text-[var(--foreground)] transition-shadow focus-visible:outline-2 focus-visible:outline-[var(--ui-ring)] lg:p-[18px]",
              tileSpanClass(index, items.length),
              disabled && "cursor-not-allowed opacity-60"
            )}
          >
            <BentoWatermarkIcon
              tone={tone}
              className="pointer-events-none absolute bottom-0 right-0 z-0 size-[74px] select-none lg:size-[84px]"
            />
            <span className="relative z-10 flex w-full flex-col gap-1.5">
              {item.group_name ? (
                <span
                  className="text-[16px] font-bold leading-6 tracking-[-0.01em]"
                  style={{ color: palette.fg }}
                >
                  {item.group_name}
                </span>
              ) : null}
              <span className="line-clamp-3 text-[14px] font-normal leading-[21px] text-[var(--foreground)] lg:text-[14.5px] lg:leading-[22px]">
                {item.question}
              </span>
            </span>
          </motion.button>
        );
      })}
    </motion.div>
  );
}
