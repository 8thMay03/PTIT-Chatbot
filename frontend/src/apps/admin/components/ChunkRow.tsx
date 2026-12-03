import { useMemo } from "react";
import { motion } from "motion/react";
import { EASE_OUT, useMotionPresets } from "@/components/common";
import { renderMarkdownHtml } from "@/lib/markdown";
import type { ChunkItem } from "@/api/types";
import { formatDay } from "@/apps/admin/lib/format";
import { cn } from "@/lib/utils";

/** `onHoverChange` báo đoạn đang được trỏ để nửa trái tô đúng vùng Markdown tương ứng. */
export function ChunkRow({
  chunk,
  index,
  onHoverChange,
  active = false,
}: {
  chunk: ChunkItem;
  index: number;
  onHoverChange?: (chunkId: string | null) => void;
  active?: boolean;
}) {
  const presets = useMotionPresets();
  const path = (chunk.section_path || "").split(/\s*[>›/]\s*/).filter(Boolean).join(" › ");
  const extra = [
    chunk.academic_year ? `năm học ${chunk.academic_year}` : "",
    chunk.expiry_date ? `hết hạn ${formatDay(chunk.expiry_date)}` : "",
  ]
    .filter(Boolean)
    .join(" · ");
  const html = useMemo(() => renderMarkdownHtml(chunk.text), [chunk.text]);

  return (
    <motion.div
      initial={presets.reduced ? { opacity: 0 } : { opacity: 0, y: 6 }}
      animate={{ opacity: 1, y: 0 }}
      transition={presets.reduced ? { duration: 0.08 } : { duration: 0.35, ease: EASE_OUT, delay: Math.min(index, 8) * 0.07 }}
      data-chunk-id={chunk.id}
      onMouseEnter={onHoverChange ? () => onHoverChange(chunk.id) : undefined}
      onMouseLeave={onHoverChange ? () => onHoverChange(null) : undefined}
      className={cn(
        "rounded-xl border bg-background p-4 transition-[border-color,box-shadow] duration-150",
        active
          ? "border-[#ecd3d1] shadow-[0_0_0_3px_var(--primary-soft)]"
          : "border-border"
      )}
    >
      <div className="mb-2 flex flex-wrap items-center justify-between gap-2">
        <div className="text-[13px] font-medium text-foreground">{path || `Đoạn ${chunk.chunk_index + 1}`}</div>
        {extra ? <span className="text-xs text-muted-foreground">{extra}</span> : null}
      </div>
      <div className="prose text-[13.5px] leading-relaxed text-foreground/90" dangerouslySetInnerHTML={{ __html: html }} />
    </motion.div>
  );
}
