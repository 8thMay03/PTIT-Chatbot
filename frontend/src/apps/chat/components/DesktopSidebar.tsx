import type { ComponentProps } from "react";
import { AnimatePresence, motion } from "motion/react";
import { EASE_OUT, useMotionPresets } from "@/components/common";
import { HistoryPanel } from "@/apps/chat/components/HistoryPanel";

type PanelProps = Omit<ComponentProps<typeof HistoryPanel>, "variant" | "onCollapse">;

interface Props {
  open: boolean;
  onCollapse: () => void;
  panel: PanelProps;
}

/** Cột lịch sử 260px trên web, thu gọn/mở bằng hiệu ứng co chiều rộng. */
export function DesktopSidebar({ open, onCollapse, panel }: Props) {
  const presets = useMotionPresets();
  return (
    <AnimatePresence initial={false}>
      {open ? (
        <motion.div
          key="history-side"
          initial={{ width: 0 }}
          animate={{ width: 260 }}
          exit={{ width: 0 }}
          transition={presets.reduced ? { duration: 0 } : { duration: 0.28, ease: EASE_OUT }}
          className="flex-none overflow-hidden"
        >
          <HistoryPanel {...panel} variant="side" onCollapse={onCollapse} />
        </motion.div>
      ) : null}
    </AnimatePresence>
  );
}
