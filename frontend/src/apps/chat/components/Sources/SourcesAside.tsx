import { X } from "@phosphor-icons/react";
import { motion } from "motion/react";
import { useMotionPresets } from "@/components/common";
import type { Source } from "@/api/types";
import { distinctDocumentCount } from "@/apps/chat/lib/sources";
import { SourceDetailCard } from "./SourceDetailCard";

/** W2: cột nguồn bên phải trên web 1440; trượt 320ms từ phải. */
export function SourcesAside({
  items,
  activeId,
  onSelect,
  onOpenFull,
  onClose,
}: {
  items: Source[];
  activeId: number | null;
  onSelect: (id: number) => void;
  onOpenFull?: (source: Source) => void;
  onClose: () => void;
}) {
  const presets = useMotionPresets();
  const docCount = distinctDocumentCount(items);

  return (
    <motion.aside
      initial={presets.reduced ? { opacity: 0 } : { opacity: 0, x: 24 }}
      animate={presets.reduced ? { opacity: 1 } : { opacity: 1, x: 0 }}
      exit={presets.reduced ? { opacity: 0 } : { opacity: 0, x: 24 }}
      transition={{ duration: presets.reduced ? 0.08 : 0.32, ease: [0.2, 0.8, 0.2, 1] }}
      aria-label="Nguồn trích dẫn"
      className="flex w-[380px] flex-none flex-col border-l border-[var(--ui-border)] bg-[var(--card)]"
    >
      <div className="flex h-[52px] shrink-0 items-center justify-between border-b border-[var(--ui-border)] pl-5 pr-3">
        <div className="flex items-baseline gap-2">
          <span className="text-[15px] font-semibold leading-5 tracking-[-0.01em]">Nguồn</span>
          <span className="text-xs text-[var(--muted-foreground)]">
            {items.length} đoạn · {docCount} văn bản
          </span>
        </div>
        <button
          className="grid size-8 place-items-center rounded-[var(--v2-radius)] text-[var(--muted-foreground)] hover:bg-[var(--muted)]"
          type="button"
          aria-label="Đóng"
          onClick={onClose}
        >
          <X className="size-4" aria-hidden="true" />
        </button>
      </div>
      <div className="min-w-0 flex-1 space-y-2.5 overflow-y-auto p-4">
        {items.map((source) => (
          <SourceDetailCard
            key={source.citation_id}
            source={source}
            active={source.citation_id === activeId}
            onSelect={() => onSelect(source.citation_id)}
            onOpenFull={onOpenFull}
          />
        ))}
      </div>
    </motion.aside>
  );
}
