import {
  createElement,
  memo,
  useEffect,
  useLayoutEffect,
  useMemo,
  useRef,
  useState,
  type MouseEvent,
  type ReactNode,
  type RefObject,
} from "react";
import { ArrowDown } from "@phosphor-icons/react";
import type { Source } from "@/api/types";
import { useSmoothText } from "@/apps/chat/hooks/useSmoothText";
import { splitMarkdownBlocks, stabilizeMarkdown } from "@/apps/chat/lib/smoothText";
import { renderMarkdownHtml } from "@/lib/markdown";
import { cn } from "@/lib/utils";

export interface StreamingMarkdownProps {
  text: string;
  sources?: Source[];
  isStreaming?: boolean;
  streamCached?: boolean;
  immediate?: boolean;
  reducedMotion?: boolean;
  activeCitationId?: number | null;
  onCitationClick?: (citationId: number, anchor?: HTMLElement) => void;
  onCitationHover?: (citationId: number | null, anchor?: HTMLElement) => void;
  onRevealingChange?: (revealing: boolean) => void;
  scrollContainerRef?: RefObject<HTMLElement | null>;
  minHeight?: number;
  className?: string;
}

const BOTTOM_THRESHOLD_PX = 24;
const VOID_TAGS = new Set(["br", "hr", "col"]);
const NO_WORD_SPLIT_TAGS = new Set(["code", "pre", "button", "script", "style"]);
const STRUCTURAL_CONTAINER_TAGS = new Set(["ul", "ol", "table", "thead", "tbody", "tfoot", "tr", "colgroup", "dl"]);
const TABLE_WHITESPACE_STRIP_TAGS = new Set(["table", "thead", "tbody", "tfoot", "tr", "colgroup"]);
const CURSOR_CONTAINER_TAGS = new Set(["p", "li", "h1", "h2", "h3", "h4", "h5", "h6", "td", "th", "blockquote"]);
const ALLOWED_PASSTHROUGH_ATTRS = new Set(["align", "href", "rel", "scope", "target", "title", "type"]);

function isNearBottom(el: HTMLElement): boolean {
  return el.scrollHeight - el.scrollTop - el.clientHeight <= BOTTOM_THRESHOLD_PX;
}

function findCursorHost(root: ParentNode): Element | null {
  const lastEl = root.lastElementChild;
  if (lastEl && lastEl.tagName.toLowerCase() === "pre" && lastEl.lastElementChild?.tagName.toLowerCase() === "code") {
    return lastEl.lastElementChild;
  }
  let found: Element | null = null;
  const walk = (node: ParentNode) => {
    for (let child = node.firstElementChild; child; child = child.nextElementSibling) {
      if (CURSOR_CONTAINER_TAGS.has(child.tagName.toLowerCase())) {
        found = child;
      }
      walk(child);
    }
  };
  walk(root);
  return found;
}

function buildElementProps(el: Element, key: string): Record<string, unknown> {
  const props: Record<string, unknown> = { key };
  for (const attr of Array.from(el.attributes)) {
    const name = attr.name.toLowerCase();
    if (name === "class") {
      props.className = attr.value;
    } else if (name === "colspan") {
      props.colSpan = Number(attr.value);
    } else if (name === "rowspan") {
      props.rowSpan = Number(attr.value);
    } else if (name === "start") {
      props.start = Number(attr.value);
    } else if (ALLOWED_PASSTHROUGH_ATTRS.has(name) || name.startsWith("aria-") || name.startsWith("data-")) {
      props[name] = attr.value;
    }
  }
  return props;
}

function domChildrenToReact(
  parent: ParentNode,
  parentTag: string,
  path: string,
  skipWordSplit: boolean,
  cursorHost: Element | null
): ReactNode[] {
  const out: ReactNode[] = [];
  const isStructural = STRUCTURAL_CONTAINER_TAGS.has(parentTag);
  const stripTableWhitespace = TABLE_WHITESPACE_STRIP_TAGS.has(parentTag);

  Array.from(parent.childNodes).forEach((child, childIndex) => {
    if (child.nodeType === 3) {
      const text = child.nodeValue ?? "";
      if (!text) return;
      if (stripTableWhitespace && !text.trim()) return;
      if (skipWordSplit || isStructural || !text.trim()) {
        out.push(text);
        return;
      }
      const tokens = text.match(/\S+\s*|\s+/g) ?? [];
      tokens.forEach((token, tokenIndex) => {
        if (!token.trim()) {
          out.push(token);
        } else {
          out.push(
            <span key={`${path}-${childIndex}-w-${tokenIndex}`} className="v2-word-fade">
              {token}
            </span>
          );
        }
      });
      return;
    }

    if (child.nodeType === 1) {
      const el = child as Element;
      const tag = el.tagName.toLowerCase();
      const childPath = `${path}/${childIndex}-${tag}`;
      const props = buildElementProps(el, childPath);
      if (VOID_TAGS.has(tag)) {
        out.push(createElement(tag, props));
        return;
      }
      const nextSkip = skipWordSplit || NO_WORD_SPLIT_TAGS.has(tag);
      const children = domChildrenToReact(el, tag, childPath, nextSkip, cursorHost);
      if (cursorHost === el) {
        children.push(
          <span
            key="streaming-cursor"
            className="v2-cursor"
            data-testid="streaming-cursor"
            aria-hidden="true"
          />
        );
      }
      out.push(createElement(tag, props, ...children));
    }
  });

  return out;
}

const AnimatedHtmlBlock = memo(function AnimatedHtmlBlock({
  html,
  showCursor,
}: {
  html: string;
  showCursor: boolean;
}) {
  const nodes = useMemo(() => {
    if (!html || typeof document === "undefined") return null;
    const template = document.createElement("template");
    template.innerHTML = html;
    const cursorHost = showCursor ? findCursorHost(template.content) : null;
    const children = domChildrenToReact(template.content, "div", "b", false, cursorHost);
    if (showCursor && !cursorHost) {
      children.push(
        <span
          key="streaming-cursor"
          className="v2-cursor"
          data-testid="streaming-cursor"
          aria-hidden="true"
        />
      );
    }
    return children;
  }, [html, showCursor]);

  return <div>{nodes}</div>;
});

/**
 * Hiển thị câu trả lời Markdown mượt theo ranh giới từ, ẩn cú pháp dở,
 * có con trỏ cuối dòng, giữ chiều cao ổn định và nút "Xuống cuối".
 */
export function StreamingMarkdown({
  text,
  sources = [],
  isStreaming = false,
  streamCached = false,
  immediate = false,
  reducedMotion,
  activeCitationId = null,
  onCitationClick,
  onCitationHover,
  onRevealingChange,
  scrollContainerRef,
  minHeight,
  className,
}: StreamingMarkdownProps) {
  const { revealedText, isRevealing, reduced } = useSmoothText({
    text,
    isStreaming,
    streamCached,
    immediate,
    reducedMotion,
  });

  useEffect(() => {
    onRevealingChange?.(isRevealing);
  }, [isRevealing, onRevealingChange]);

  const active = isStreaming || isRevealing;
  const everAnimatedRef = useRef(active && !reduced && !immediate);
  if (reduced || immediate) {
    everAnimatedRef.current = false;
  } else if (active) {
    everAnimatedRef.current = true;
  }
  const useAnimatedBlocks = everAnimatedRef.current && !reduced;

  const stabilized = useMemo(() => stabilizeMarkdown(revealedText, !active), [revealedText, active]);
  const blocks = useMemo(() => splitMarkdownBlocks(stabilized), [stabilized]);
  const completedCacheRef = useRef<{ sources: Source[]; map: Map<string, string> }>({
    sources,
    map: new Map(),
  });

  const renderedBlocks = useMemo(() => {
    if (completedCacheRef.current.sources !== sources) {
      completedCacheRef.current = { sources, map: new Map() };
    }
    const cache = completedCacheRef.current.map;
    const lastIndex = blocks.length - 1;

    return blocks.map((block, index) => {
      if (index < lastIndex) {
        const cached = cache.get(block);
        if (cached !== undefined) return cached;
        const html = renderMarkdownHtml(block, sources);
        cache.set(block, html);
        return html;
      }
      return renderMarkdownHtml(block, sources);
    });
  }, [blocks, sources]);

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
    if (Number.isFinite(cid)) onCitationClick(cid, chip);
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
        useAnimatedBlocks ? (
          renderedBlocks.map((html, index) => (
            <AnimatedHtmlBlock
              key={index}
              html={html}
              showCursor={active && index === renderedBlocks.length - 1}
            />
          ))
        ) : (
          renderedBlocks.map((html, index) => (
            <div key={index} dangerouslySetInnerHTML={{ __html: html }} />
          ))
        )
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
