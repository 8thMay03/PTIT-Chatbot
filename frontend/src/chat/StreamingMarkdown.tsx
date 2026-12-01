import { useEffect, useLayoutEffect, useMemo, useRef, useState, type MouseEvent, type RefObject } from "react";
import { ArrowDown } from "lucide-react";
import { cn } from "cn";
import type { Source } from "@/api/types";
import { renderMarkdownHtml } from "@/lib/markdown";
import { splitMarkdownBlocks, stabilizeMarkdown, useSmoothText } from "./useSmoothText";

export interface StreamingMarkdownProps {
  text: string;
  sources?: Source[];
  isStreaming?: boolean;
  streamCached?: boolean;
  reducedMotion?: boolean;
  activeCitationId?: number | null;
  onCitationClick?: (citationId: number, anchor?: HTMLElement) => void;
  onCitationHover?: (citationId: number | null, anchor?: HTMLElement) => void;
  scrollContainerRef?: RefObject<HTMLElement | null>;
  minHeight?: number;
  className?: string;
}

const BOTTOM_THRESHOLD_PX = 24;
const CURSOR_HTML = '<span class="v2-cursor" data-testid="streaming-cursor" aria-hidden="true"></span>';

function isNearBottom(el: HTMLElement): boolean {
  return el.scrollHeight - el.scrollTop - el.clientHeight <= BOTTOM_THRESHOLD_PX;
}

/** Chèn con trỏ `▍` vào cuối phần tử chữ cuối (sau DOMPurify) để không rớt xuống dòng riêng. */
export function injectStreamingCursor(html: string): string {
  const trimmed = html.trimEnd();
  if (!trimmed) return CURSOR_HTML;
  if (trimmed.endsWith("</code></pre>")) {
    const idx = trimmed.lastIndexOf("</code></pre>");
    return `${trimmed.slice(0, idx)}${CURSOR_HTML}${trimmed.slice(idx)}`;
  }
  const tagMatches = [...trimmed.matchAll(/<\/(?:p|li|h[1-6]|td|th|blockquote)>/gi)];
  const lastMatch = tagMatches[tagMatches.length - 1];
  if (lastMatch && lastMatch.index !== undefined) {
    return `${trimmed.slice(0, lastMatch.index)}${CURSOR_HTML}${trimmed.slice(lastMatch.index)}`;
  }
  return `${trimmed}${CURSOR_HTML}`;
}

/**
 * Hiển thị câu trả lời Markdown mượt theo ranh giới từ (tốc độ nhanh như Claude/Gemini).
 * Hỗ trợ ẩn cú pháp dở, con trỏ `▍` cuối dòng, giữ chiều cao và nút "Xuống cuối".
 */
export function StreamingMarkdown({
  text,
  sources = [],
  isStreaming = false,
  streamCached = false,
  reducedMotion,
  activeCitationId = null,
  onCitationClick,
  onCitationHover,
  scrollContainerRef,
  minHeight,
  className,
}: StreamingMarkdownProps) {
  const { revealedText, isRevealing, reduced } = useSmoothText({
    text,
    isStreaming,
    streamCached,
    reducedMotion,
  });

  const active = isStreaming || isRevealing;
  const stabilized = useMemo(() => stabilizeMarkdown(revealedText, !active), [revealedText, active]);
  const blocks = useMemo(() => splitMarkdownBlocks(stabilized), [stabilized]);
  const renderedBlocks = useMemo(() => {
    const htmlBlocks = blocks.map((block) => renderMarkdownHtml(block, sources));
    if (active && !reduced && htmlBlocks.length > 0) {
      const lastIndex = htmlBlocks.length - 1;
      htmlBlocks[lastIndex] = injectStreamingCursor(htmlBlocks[lastIndex]);
    }
    return htmlBlocks;
  }, [blocks, sources, active, reduced]);

  const rootRef = useRef<HTMLDivElement>(null);
  const peakHeightRef = useRef(minHeight ?? 0);
  const [lockedMinHeight, setLockedMinHeight] = useState(minHeight ?? 0);
  const scrollRafRef = useRef<number | null>(null);
  const [userScrolledUp, setUserScrolledUp] = useState(false);

  // Theo dõi chiều cao tối đa ngay sau layout trong lúc stream để khung không bao giờ bị co lại.
  useLayoutEffect(() => {
    if (!active) {
      const base = minHeight ?? 0;
      peakHeightRef.current = base;
      setLockedMinHeight(base);
      return;
    }
    const el = rootRef.current;
    const measured = el ? Math.max(minHeight ?? 0, el.offsetHeight) : minHeight ?? 0;
    if (measured > peakHeightRef.current) {
      peakHeightRef.current = measured;
      setLockedMinHeight(measured);
    }
  }, [active, minHeight, stabilized]);

  // Theo dõi cuộn thủ công của người dùng để tạm dừng tự cuộn và hiện nút "Xuống cuối".
  useEffect(() => {
    const container = scrollContainerRef?.current;
    if (!container) return undefined;
    const handleScroll = () => {
      setUserScrolledUp(!isNearBottom(container));
    };
    container.addEventListener("scroll", handleScroll, { passive: true });
    return () => container.removeEventListener("scroll", handleScroll);
  }, [scrollContainerRef]);

  useEffect(() => {
    if (!active) {
      setUserScrolledUp(false);
      if (scrollRafRef.current !== null) {
        cancelAnimationFrame(scrollRafRef.current);
        scrollRafRef.current = null;
      }
      return undefined;
    }
    const container = scrollContainerRef?.current;
    if (!container || userScrolledUp || scrollRafRef.current !== null) return undefined;

    scrollRafRef.current = requestAnimationFrame(() => {
      scrollRafRef.current = null;
      const root = rootRef.current;
      if (!root || userScrolledUp) return;

      const cursorEl = root.querySelector<HTMLElement>('[data-testid="streaming-cursor"]') ?? root;
      const cRect = container.getBoundingClientRect();
      const tRect = cursorEl.getBoundingClientRect();

      let targetTop: number | null = null;
      if (cRect.height > 0 && tRect.height > 0) {
        if (tRect.bottom > cRect.bottom - 12) {
          targetTop = Math.min(container.scrollHeight, container.scrollTop + (tRect.bottom - cRect.bottom) + 24);
        }
      } else if (container.scrollHeight - container.scrollTop - container.clientHeight > 0) {
        targetTop = container.scrollHeight;
      }

      if (targetTop !== null) {
        if (typeof container.scrollTo === "function") {
          container.scrollTo({ top: targetTop, behavior: "auto" });
        } else {
          container.scrollTop = targetTop;
        }
      }
    });

    return () => {
      if (scrollRafRef.current !== null) {
        cancelAnimationFrame(scrollRafRef.current);
        scrollRafRef.current = null;
      }
    };
  }, [active, stabilized, scrollContainerRef, userScrolledUp]);

  // Đánh dấu chip trích dẫn đang được chọn bên panel nguồn.
  useEffect(() => {
    const root = rootRef.current;
    if (!root) return;
    const chips = root.querySelectorAll<HTMLButtonElement>("button.citation-chip[data-citation-id]");
    chips.forEach((chip) => {
      const cid = Number(chip.dataset.citationId);
      chip.dataset.active = activeCitationId !== null && cid === activeCitationId ? "true" : "false";
    });
  }, [renderedBlocks, activeCitationId]);

  const handleClick = (event: MouseEvent<HTMLDivElement>) => {
    if (!onCitationClick) return;
    const target = event.target as HTMLElement | null;
    const chip = target?.closest<HTMLButtonElement>("button.citation-chip[data-citation-id]");
    if (!chip) return;
    const cid = Number(chip.dataset.citationId);
    if (Number.isFinite(cid)) {
      onCitationClick(cid, chip);
    }
  };

  const handleMouseOver = (event: MouseEvent<HTMLDivElement>) => {
    if (!onCitationHover) return;
    const target = event.target as HTMLElement | null;
    const chip = target?.closest<HTMLButtonElement>("button.citation-chip[data-citation-id]");
    if (!chip) return;
    const cid = Number(chip.dataset.citationId);
    if (Number.isFinite(cid)) onCitationHover(cid, chip);
  };

  const handleMouseOut = (event: MouseEvent<HTMLDivElement>) => {
    if (!onCitationHover) return;
    const target = event.target as HTMLElement | null;
    const chip = target?.closest<HTMLButtonElement>("button.citation-chip[data-citation-id]");
    if (!chip) return;
    const related = event.relatedTarget as HTMLElement | null;
    if (related && chip.contains(related)) return;
    onCitationHover(null);
  };

  const scrollToBottom = () => {
    const container = scrollContainerRef?.current;
    if (!container) return;
    if (typeof container.scrollTo === "function") {
      container.scrollTo({ top: container.scrollHeight, behavior: "auto" });
    } else {
      container.scrollTop = container.scrollHeight;
    }
    setUserScrolledUp(false);
  };

  const effectiveMinHeight = active ? Math.max(minHeight ?? 0, lockedMinHeight) : minHeight ?? 0;

  return (
    <div
      ref={rootRef}
      onClick={handleClick}
      onMouseOver={onCitationHover ? handleMouseOver : undefined}
      onMouseOut={onCitationHover ? handleMouseOut : undefined}
      className={cn("relative prose max-w-none", className)}
      style={effectiveMinHeight > 0 ? { minHeight: `${effectiveMinHeight}px` } : undefined}
    >
      {renderedBlocks.length > 0 ? (
        renderedBlocks.map((html, index) => (
          <div
            key={index}
            className={cn(!reduced && active && index === renderedBlocks.length - 1 && "v2-delta-fade")}
            dangerouslySetInnerHTML={{ __html: html }}
          />
        ))
      ) : active && !reduced ? (
        <p className="doc-p">
          <span className="v2-cursor" data-testid="streaming-cursor" aria-hidden="true" />
        </p>
      ) : null}

      {active && userScrolledUp && scrollContainerRef ? (
        <div className="sticky bottom-2 mt-2 flex justify-center">
          <button
            type="button"
            onClick={scrollToBottom}
            className="inline-flex items-center gap-1.5 rounded-full border border-[var(--ui-border)] bg-[var(--card)] px-3 py-1.5 text-xs font-medium text-[var(--foreground)] shadow-[var(--v2-shadow-md)] hover:bg-[var(--muted)]"
          >
            <ArrowDown className="size-3.5" aria-hidden="true" />
            Xuống cuối
          </button>
        </div>
      ) : null}
    </div>
  );
}
