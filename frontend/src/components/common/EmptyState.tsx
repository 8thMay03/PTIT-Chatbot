import type { ReactNode } from "react";
import { motion } from "motion/react";
import { cn } from "@/lib/utils";
import { useMotionPresets } from "./motion";

interface EmptyStateProps {
  icon?: ReactNode;
  title: string;
  description?: string;
  action?: ReactNode;
  className?: string;
}

export function EmptyState({ icon, title, description, action, className }: EmptyStateProps) {
  const { riseSm } = useMotionPresets();
  return (
    <motion.div
      {...riseSm}
      className={cn(
        "flex flex-col items-center justify-center gap-2 rounded-xl border border-dashed border-[var(--ui-border)] bg-[var(--card)] px-6 py-10 text-center",
        className
      )}
    >
      {icon ? (
        <div className="flex size-10 items-center justify-center rounded-lg bg-[var(--muted)] text-[var(--muted-foreground)]">
          {icon}
        </div>
      ) : null}
      <div className="text-[15px] font-semibold text-[var(--foreground)]">{title}</div>
      {description ? <p className="max-w-md text-[13px] leading-relaxed text-[var(--muted-foreground)]">{description}</p> : null}
      {action ? <div className="mt-2">{action}</div> : null}
    </motion.div>
  );
}
