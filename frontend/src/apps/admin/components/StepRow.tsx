import { Check, Loader2, X } from "lucide-react";
import { motion } from "motion/react";
import { cn } from "@/lib/utils";
import { useMotionPresets } from "@/components/common";
import type { StepState } from "@/apps/admin/lib/ingest";

export function StepRow({ state, title, sub }: { state: StepState; title: string; sub?: string }) {
  const presets = useMotionPresets();
  return (
    <div className={cn("flex items-start gap-3 transition-opacity", state === "todo" && "opacity-60")} data-step-state={state}>
      {state === "done" ? (
        <motion.span
          {...presets.pop}
          data-step-badge="done"
          className="mt-0.5 flex size-5 shrink-0 items-center justify-center rounded-full bg-emerald-500/15 text-emerald-700"
        >
          <Check size={12} aria-hidden="true" />
        </motion.span>
      ) : state === "running" ? (
        <span
          data-step-badge="running"
          className="mt-0.5 flex size-5 shrink-0 items-center justify-center rounded-full bg-primary/10 text-primary"
        >
          <Loader2 size={12} className="animate-spin" aria-hidden="true" />
        </span>
      ) : state === "failed" ? (
        <span
          data-step-badge="failed"
          className="mt-0.5 flex size-5 shrink-0 items-center justify-center rounded-full bg-destructive/15 text-destructive"
        >
          <X size={12} aria-hidden="true" />
        </span>
      ) : (
        <span
          data-step-badge="todo"
          className="mt-0.5 flex size-5 shrink-0 items-center justify-center rounded-full border border-border bg-muted/40"
        >
          <span className="size-1.5 rounded-full bg-muted-foreground/50" />
        </span>
      )}
      <div className="min-w-0 flex-1">
        <div className="text-[13px] font-medium leading-snug text-foreground">{title}</div>
        {sub ? <div className="mt-0.5 text-xs text-muted-foreground">{sub}</div> : null}
      </div>
    </div>
  );
}
