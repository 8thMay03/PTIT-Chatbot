import { CaretRight } from "@phosphor-icons/react";
import type { Source } from "@/api/types";
import { formatDay, sourceTitle } from "@/apps/chat/lib/format";

/** Danh sách nguồn gọn dưới câu trả lời trên điện thoại (M4, UC03 b1–2). */
export function SourceList({ items, onOpen }: { items: Source[]; onOpen: (source: Source) => void }) {
  if (!items.length) return null;
  return (
    <section aria-label="Nguồn trích dẫn" className="flex flex-col gap-1.5">
      {items.map((source) => {
        const where = source.locator || source.section_path;
        const meta = [where, source.issued_date ? `Ban hành ${formatDay(source.issued_date)}` : ""]
          .filter(Boolean)
          .join(" · ");
        return (
          <button
            key={source.citation_id}
            type="button"
            onClick={() => onOpen(source)}
            className="flex w-full items-center gap-2.5 rounded-[10px] border border-[var(--ui-border)] bg-[var(--card)] px-3 py-2.5 text-left transition-colors hover:bg-[var(--muted)]"
          >
            <span className="inline-flex h-[18px] min-w-[18px] shrink-0 items-center justify-center rounded-[5px] border border-[var(--ui-border)] bg-[var(--muted)] px-[5px] text-[11px] font-semibold text-[var(--muted-foreground)]">
              {source.citation_id}
            </span>
            <span className="min-w-0 flex-1">
              <span className="block truncate text-[13px] font-medium leading-[18px] text-[var(--foreground)]">
                {sourceTitle(source)}
              </span>
              {meta ? (
                <span className="block truncate text-xs leading-4 text-[var(--muted-foreground)]">{meta}</span>
              ) : null}
            </span>
            <CaretRight className="size-4 shrink-0 text-[var(--subtle-foreground)]" aria-hidden="true" />
          </button>
        );
      })}
    </section>
  );
}
