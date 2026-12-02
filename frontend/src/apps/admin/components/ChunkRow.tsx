import { useMemo } from "react";
import { motion } from "motion/react";
import { EASE_OUT, useMotionPresets } from "@/components/common";
import { renderMarkdownHtml } from "@/lib/markdown";
import type { ChunkItem } from "@/api/types";
import { formatDay } from "@/apps/admin/lib/format";

export function ChunkRow({ chunk, index }: { chunk: ChunkItem; index: number }) {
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
      className="rounded-xl border bg-background p-4"
    >
      <div className="mb-2 flex flex-wrap items-center justify-between gap-2">
        <div className="text-[13px] font-medium text-foreground">{path || `Đoạn ${chunk.chunk_index + 1}`}</div>
        {extra ? <span className="text-xs text-muted-foreground">{extra}</span> : null}
      </div>
      <div className="prose text-[13.5px] leading-relaxed text-foreground/90" dangerouslySetInnerHTML={{ __html: html }} />
    </motion.div>
  );
}
