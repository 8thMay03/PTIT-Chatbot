import type { ReactNode } from "react";
import { motion } from "motion/react";
import { cn } from "@/lib/utils";
import { useMotionPresets } from "@/components/common";

/** Thẻ trạng thái: từ chối (4a), không đủ căn cứ (7a, QT2), lỗi (8a, mục 2.3.4). */
export function StatusCard({
  tone,
  icon,
  title,
  children,
}: {
  tone: "neutral" | "butter" | "error";
  icon: ReactNode;
  title: string;
  children: ReactNode;
}) {
  const presets = useMotionPresets();
  if (tone === "error") {
    return (
      <motion.article
        {...presets.riseSm}
        role="alert"
        className="flex items-start gap-3 rounded-[12px] border border-[#f5cdc8] bg-[var(--destructive-soft)] p-3.5 text-[#7a1a12]"
      >
        <span className="mt-0.5 shrink-0">{icon}</span>
        <div className="min-w-0 flex-1 space-y-2">
          <div>
            <div className="text-[13px] font-medium leading-[18px]">{title}</div>
            <div className="mt-0.5 text-[13px] leading-[19px] text-[#7a1a12]">{children}</div>
          </div>
        </div>
      </motion.article>
    );
  }
  return (
    <motion.article
      {...presets.riseSm}
      className="flex flex-col gap-3 rounded-[12px] border border-[var(--ui-border)] bg-[var(--card)] p-3.5"
    >
      <div className="flex items-start gap-3">
        <span
          className={cn(
            "grid size-8 shrink-0 place-items-center rounded-[8px]",
            tone === "neutral"
              ? "bg-[var(--muted)] text-[var(--muted-foreground)]"
              : "bg-[var(--ui-warning-soft)] text-[var(--ui-warning)]"
          )}
        >
          {icon}
        </span>
        <div className="min-w-0 flex-1 space-y-1">
          <div className="text-[13px] font-medium leading-[18px] text-[var(--foreground)]">{title}</div>
          {children}
        </div>
      </div>
    </motion.article>
  );
}
