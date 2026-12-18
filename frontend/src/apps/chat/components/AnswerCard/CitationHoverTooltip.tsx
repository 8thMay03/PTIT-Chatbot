import { AnimatePresence, motion } from "motion/react";
import { useMotionPresets } from "@/components/common";
import type { Source } from "@/api/types";
import { sourceTitle } from "@/apps/chat/lib/format";
import { plainExcerpt } from "@/apps/chat/lib/answerHelpers";

export function CitationHoverTooltip({
  hovered,
}: {
  hovered: { source: Source; top: number; left: number } | null;
}) {
  const presets = useMotionPresets();

  return (
    <AnimatePresence>
      {hovered ? (
        <motion.div
          key={hovered.source.citation_id}
          initial={presets.reduced ? { opacity: 0 } : { opacity: 0, scale: 0.96, y: 4 }}
          animate={presets.reduced ? { opacity: 1 } : { opacity: 1, scale: 1, y: 0 }}
          exit={presets.reduced ? { opacity: 0 } : { opacity: 0, scale: 0.96 }}
          transition={{ duration: presets.reduced ? 0.08 : 0.14 }}
          style={{ top: hovered.top, left: hovered.left }}
          role="tooltip"
          className="pointer-events-none absolute z-20 flex w-[300px] flex-col gap-1.5 rounded-[12px] border border-[var(--ui-border)] bg-[var(--popover)] p-3 shadow-[var(--v2-shadow-md)]"
        >
          <div className="flex items-center gap-2">
            <span className="inline-flex h-[18px] min-w-[18px] items-center justify-center rounded-[5px] border border-[var(--ui-border)] bg-[var(--muted)] px-[5px] text-[11px] font-semibold text-[var(--muted-foreground)]">
              {hovered.source.citation_id}
            </span>
            <span className="truncate text-[13px] font-medium leading-[18px] text-[var(--foreground)]">
              {sourceTitle(hovered.source)}
            </span>
          </div>
          {hovered.source.locator || hovered.source.section_path ? (
            <div className="text-xs leading-4 text-[var(--muted-foreground)]">
              {hovered.source.locator || hovered.source.section_path}
            </div>
          ) : null}
          {hovered.source.excerpt ? (
            <p className="line-clamp-3 text-[13px] leading-[19px] text-[var(--foreground)]/85">
              {plainExcerpt(hovered.source.excerpt, [
                hovered.source.locator,
                hovered.source.section_path,
                hovered.source.article,
              ])}
            </p>
          ) : null}
        </motion.div>
      ) : null}
    </AnimatePresence>
  );
}
