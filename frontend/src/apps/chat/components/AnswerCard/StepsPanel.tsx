import { Check, CircleNotch } from "@phosphor-icons/react";
import { AnimatePresence, motion } from "motion/react";
import { useMotionPresets } from "@/components/common";
import type { StepLog, TurnPhase } from "@/apps/chat/hooks/useChat";

export function StepsPanel({
  show,
  phase,
  steps,
}: {
  show: boolean;
  phase: TurnPhase;
  steps: StepLog[];
}) {
  const presets = useMotionPresets();

  return (
    <AnimatePresence initial={false}>
      {show && (steps.length > 0 || phase === "loading") ? (
        <motion.div
          key="steps-panel"
          initial={presets.reduced ? { opacity: 0 } : { opacity: 0, height: 0 }}
          animate={presets.reduced ? { opacity: 1 } : { opacity: 1, height: "auto" }}
          exit={presets.reduced ? { opacity: 0 } : { opacity: 0, height: 0 }}
          transition={{ duration: presets.reduced ? 0.08 : 0.18, ease: "easeOut" }}
          aria-busy={phase === "loading"}
          className="overflow-hidden"
        >
          <div className="mb-3 flex flex-col gap-2 rounded-[12px] border border-[var(--ui-border)] bg-[var(--card)] px-3.5 py-3">
            {steps.length > 0 ? (
              steps.map((item) => (
                <motion.div
                  key={item.step}
                  initial={presets.reduced ? { opacity: 0 } : { opacity: 0, y: 6 }}
                  animate={presets.reduced ? { opacity: 1 } : { opacity: 1, y: 0 }}
                  transition={{ duration: presets.reduced ? 0.08 : 0.2 }}
                  className="flex items-start gap-2 text-[13px] leading-[19px]"
                >
                  {item.status === "start" ? (
                    <CircleNotch
                      className="mt-0.5 size-4 shrink-0 animate-spin text-[var(--primary)]"
                      aria-hidden="true"
                    />
                  ) : (
                    <Check className="mt-0.5 size-4 shrink-0 text-[var(--ui-success)]" aria-hidden="true" />
                  )}
                  <span className={item.status === "start" ? "text-[var(--foreground)]" : "text-[var(--muted-foreground)]"}>
                    {item.label}{" "}
                    {item.emphasis ? (
                      <span className="font-medium text-[var(--foreground)]">{item.emphasis}</span>
                    ) : null}
                  </span>
                </motion.div>
              ))
            ) : (
              <div className="flex items-center gap-2 text-[13px] text-[var(--muted-foreground)]">
                <CircleNotch className="size-4 shrink-0 animate-spin text-[var(--primary)]" aria-hidden="true" />
                <span>Đang tìm trong văn bản…</span>
              </div>
            )}
          </div>
        </motion.div>
      ) : null}
    </AnimatePresence>
  );
}
