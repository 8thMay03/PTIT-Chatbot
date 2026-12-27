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
  /** Dòng phụ nhắc hệ quả của việc lưu (vd. xóa bộ nhớ đệm câu trả lời). */
  note?: string;
  /** Số ô đang lỗi; > 0 thì hiện liên kết "N ô lỗi" gọi `onShowErrors`. */
  errorCount?: number;
  onShowErrors?: () => void;
}

/** Thanh nổi "N thay đổi chưa lưu" trượt lên ở đáy màn Cấu hình (A8). */
export function UnsavedChangesBar({ count, busy, canSave, onRevert, onSave, note, errorCount = 0, onShowErrors }: Props) {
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
          <div className="pointer-events-auto flex flex-wrap items-center gap-x-3 gap-y-2 rounded-xl border border-white/10 bg-[#1c1b1a] px-4 py-2.5 text-sm text-[#fafaf8] shadow-xl">
            <span className="flex flex-col">
              <span className="flex items-center gap-2 font-medium tabular-nums">
                <span className="size-2 rounded-full bg-amber-400" aria-hidden="true" />
                {count} thay đổi chưa lưu
                {errorCount > 0 ? (
                  <>
                    <span className="text-[#fafaf8]/40" aria-hidden="true">
                      ·
                    </span>
                    <button
                      type="button"
                      onClick={onShowErrors}
                      className="rounded font-medium text-red-300 underline underline-offset-2 hover:text-red-200 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-red-300/60"
                    >
                      {errorCount} ô lỗi
                    </button>
                  </>
                ) : null}
              </span>
              {note ? <span className="pl-4 text-xs text-[#fafaf8]/60">{note}</span> : null}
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
