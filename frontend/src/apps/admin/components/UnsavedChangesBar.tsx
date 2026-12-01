import { Loader2 } from "lucide-react";
import { AnimatePresence, motion } from "motion/react";
import { EASE_OUT, useMotionPresets } from "@/components/common";
import { Button } from "@/components/ui/button";

interface Props {
  count: number;
  busy: boolean;
  canSave: boolean;
  onRevert: () => void;
  onSave: () => void;
}

/** Thanh nổi "N thay đổi chưa lưu" trượt lên ở đáy màn Cấu hình (A8). */
export function UnsavedChangesBar({ count, busy, canSave, onRevert, onSave }: Props) {
  const presets = useMotionPresets();
  return (
    <AnimatePresence>
      {count > 0 ? (
        <motion.div
          key="dirty-bar"
          role="region"
          aria-label="Thay đổi chưa lưu"
          initial={presets.reduced ? { opacity: 0 } : { opacity: 0, y: 20 }}
          animate={presets.reduced ? { opacity: 1 } : { opacity: 1, y: 0 }}
          exit={presets.reduced ? { opacity: 0 } : { opacity: 0, y: 20 }}
          transition={presets.reduced ? { duration: 0.08 } : { duration: 0.3, ease: EASE_OUT }}
          className="fixed inset-x-0 bottom-5 z-30 flex justify-center px-4 pointer-events-none"
        >
          <div className="pointer-events-auto flex flex-wrap items-center gap-3 rounded-xl border border-white/10 bg-[#1c1b1a] px-4 py-2.5 text-sm text-[#fafaf8] shadow-xl">
            <span className="flex items-center gap-2 font-medium tabular-nums">
              <span className="size-2 rounded-full bg-amber-400" aria-hidden="true" />
              {count} thay đổi chưa lưu
            </span>
            <div className="flex items-center gap-2">
              <Button
                type="button"
                variant="ghost"
                size="sm"
                className="h-8 text-[#fafaf8]/80 hover:bg-white/10 hover:text-white"
                onClick={onRevert}
                disabled={busy}
              >
                Hoàn tác
              </Button>
              <Button type="button" size="sm" className="h-8" onClick={onSave} disabled={busy || !canSave}>
                {busy ? <Loader2 className="size-3.5 animate-spin" aria-hidden="true" /> : null}
                Lưu cấu hình
              </Button>
            </div>
          </div>
        </motion.div>
      ) : null}
    </AnimatePresence>
  );
}
