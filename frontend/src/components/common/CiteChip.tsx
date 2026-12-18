import { cn } from "@/lib/utils";
import { markdownToPlainText } from "@/lib/markdown";
import { Popover, PopoverContent, PopoverTrigger } from "@/components/ui/popover";
import type { Source } from "@/api/types";

interface CiteChipProps {
  id: number;
  active?: boolean;
  source?: Source;
  showPopover?: boolean;
  onClick?: () => void;
  className?: string;
}

export function CiteChip({ id, active = false, source, showPopover = false, onClick, className }: CiteChipProps) {
  const chipClass = cn(
    "mx-px inline-flex h-[18px] min-w-[18px] cursor-pointer items-center justify-center rounded-[5px] border px-[5px] align-[1px] text-[11px] leading-none font-semibold transition-colors",
    active
      ? "border-[#ecd3d1] bg-[var(--primary-soft)] text-[var(--primary)]"
      : "border-[var(--ui-border)] bg-[var(--muted)] text-[var(--muted-foreground)] hover:border-[#ecd3d1] hover:bg-[var(--primary-soft)] hover:text-[var(--primary)]",
    className
  );

  if (!showPopover || !source) {
    return (
      <button type="button" className={chipClass} aria-label={`Xem nguồn trích dẫn số ${id}`} onClick={onClick}>
        {id}
      </button>
    );
  }

  const title = source.document_title || source.source_name || "Văn bản nguồn";
  const where = source.locator || source.section_path;
  const excerptPreview = source.excerpt
    ? markdownToPlainText(source.excerpt, [where, source.locator, source.section_path, source.article])
    : "";
  return (
    <Popover>
      <PopoverTrigger asChild>
        <button type="button" className={chipClass} aria-label={`Xem nguồn trích dẫn số ${id}: ${where || title}`}>
          {id}
        </button>
      </PopoverTrigger>
      <PopoverContent align="start" className="w-80 space-y-2 p-3 text-left">
        <div className="text-[13px] leading-snug font-medium text-[var(--foreground)]">{title}</div>
        {where ? <div className="text-xs text-[var(--muted-foreground)]">{where}</div> : null}
        {excerptPreview ? (
          <p className="line-clamp-3 rounded-md bg-[var(--muted)] px-2.5 py-2 text-xs leading-relaxed text-[var(--foreground)]">
            {excerptPreview}
          </p>
        ) : null}
        {onClick ? (
          <button
            type="button"
            className="text-xs font-medium text-[var(--primary)] hover:underline"
            onClick={onClick}
          >
            Xem chi tiết nguồn →
          </button>
        ) : null}
      </PopoverContent>
    </Popover>
  );
}
