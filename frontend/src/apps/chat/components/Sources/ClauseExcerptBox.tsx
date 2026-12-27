import { CaretDown, CaretUp } from "@phosphor-icons/react";
import { useEffect, useLayoutEffect, useMemo, useRef, useState } from "react";
import { cn } from "@/lib/utils";
import { renderMarkdownHtml } from "@/lib/markdown";
import type { Source } from "@/api/types";
import {
  groupClauseBlocks,
  knownClauseNumbers,
  prepareCitationMarkdown,
} from "@/apps/chat/lib/sources";

const COLLAPSE_THRESHOLD_PX = 260;

export function ClauseExcerptBox({
  text,
  source,
  inBox = true,
  displayedHeaders,
  collapsible = false,
}: {
  text: string;
  source: Source;
  inBox?: boolean;
  displayedHeaders?: Array<string | null | undefined>;
  collapsible?: boolean;
}) {
  const headerKey = (displayedHeaders ?? [source.locator, source.section_path, source.article])
    .filter(Boolean)
    .join("\u0000");

  const sourceClauses = source.clauses;
  const sourceLocator = source.locator;

  const blocks = useMemo(() => {
    const headers = headerKey ? headerKey.split("\u0000") : [];
    const prepared = prepareCitationMarkdown(text, headers);
    if (!prepared) return [];
    const highlighted = knownClauseNumbers({
      clauses: sourceClauses,
      locator: sourceLocator,
    });
    return groupClauseBlocks(prepared, highlighted).map((block) => ({
      ...block,
      html: renderMarkdownHtml(block.markdown, [], {
        linkify: true,
        enableCitations: false,
      }),
    }));
  }, [text, headerKey, sourceClauses, sourceLocator]);

  const contentRef = useRef<HTMLDivElement | null>(null);
  const [expanded, setExpanded] = useState(false);
  const [isOverflowing, setIsOverflowing] = useState(false);

  useEffect(() => {
    setExpanded(false);
  }, [text, source.chunk_id]);

  useLayoutEffect(() => {
    if (!collapsible) {
      setIsOverflowing(false);
      return;
    }
    const el = contentRef.current;
    if (!el) return;

    const measure = () => {
      setIsOverflowing(el.scrollHeight > COLLAPSE_THRESHOLD_PX + 12);
    };
    measure();

    if (typeof ResizeObserver === "undefined") return;
    const observer = new ResizeObserver(measure);
    observer.observe(el);
    return () => observer.disconnect();
  }, [collapsible, blocks]);

  if (!blocks.length) return null;

  const isCollapsed = collapsible && isOverflowing && !expanded;
  const proseClass = cn(
    "prose prose-citation min-w-0",
    inBox && "prose-citation-compact"
  );

  return (
    <div
      className={cn(
        "min-w-0",
        inBox && "rounded-[var(--v2-radius)] bg-[var(--muted)] p-3"
      )}
    >
      <div
        className={cn(
          "relative min-w-0",
          isCollapsed && "max-h-[260px] overflow-hidden"
        )}
      >
        <div ref={contentRef} className="flex min-w-0 flex-col gap-2">
          {blocks.map((block, idx) =>
            block.highlighted ? (
              <div
                key={`hl-${block.clauseNum ?? idx}-${idx}`}
                role="mark"
                aria-label={
                  block.clauseNum
                    ? `Khoản ${block.clauseNum} được trích dẫn`
                    : "Đoạn được trích dẫn"
                }
                data-clause-highlighted="true"
                data-clause-num={block.clauseNum ?? undefined}
                className={cn("citation-clause-highlight", proseClass)}
                dangerouslySetInnerHTML={{ __html: block.html }}
              />
            ) : (
              <div
                key={`md-${idx}`}
                className={proseClass}
                dangerouslySetInnerHTML={{ __html: block.html }}
              />
            )
          )}
        </div>

        {isCollapsed ? (
          <div
            aria-hidden="true"
            className={cn(
              "pointer-events-none absolute inset-x-0 bottom-0 h-12 bg-gradient-to-t to-transparent",
              inBox ? "from-[var(--muted)]" : "from-[var(--background)]"
            )}
          />
        ) : null}
      </div>

      {collapsible && isOverflowing ? (
        <button
          type="button"
          aria-expanded={expanded}
          onClick={() => setExpanded((prev) => !prev)}
          className="mt-2 inline-flex items-center gap-1 text-xs font-medium text-[var(--primary)] hover:text-[var(--primary-hover)] hover:underline"
        >
          {expanded ? (
            <>
              Thu gọn
              <CaretUp className="size-3.5" aria-hidden="true" />
            </>
          ) : (
            <>
              Xem thêm
              <CaretDown className="size-3.5" aria-hidden="true" />
            </>
          )}
        </button>
      ) : null}
    </div>
  );
}
