import { AlertTriangle } from "lucide-react";
import { motion } from "motion/react";
import { useMotionPresets } from "@/components/common";
import type { SourceDetail } from "@/api/types";

const STATUS_NOTE: Partial<Record<SourceDetail["status"], string>> = {
  superseded: "đã được thay thế",
  deleted: "đã bị xóa",
};

export function ReplacedBanner({ detail }: { detail: SourceDetail | null }) {
  const presets = useMotionPresets();
  const label = detail ? STATUS_NOTE[detail.status] : undefined;
  if (!label) return null;
  return (
    <motion.div
      {...presets.riseSm}
      transition={
        presets.reduced
          ? presets.riseSm.transition
          : { ...presets.riseSm.transition, delay: 0.12 }
      }
      role="note"
      className="flex items-start gap-2.5 rounded-[10px] border border-[#f2dc9b] bg-[var(--ui-warning-soft)] px-3.5 py-3 text-[13px] leading-[19px] text-[var(--ui-warning)]"
    >
      <AlertTriangle className="mt-0.5 size-4 shrink-0" aria-hidden="true" />
      <div className="space-y-0.5">
        <div className="font-medium text-[var(--foreground)]">Văn bản này {label}</div>
        <p className="text-[var(--foreground)]/85">
          Đoạn dưới đây là nội dung đã được trích tại thời điểm trả lời và có thể khác với bản mới.
        </p>
      </div>
    </motion.div>
  );
}
