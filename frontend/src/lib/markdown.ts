import MarkdownIt from "markdown-it";
import type { MarkdownIt as MarkdownItInstance, RendererRule, Token } from "markdown-it";
import DOMPurify from "dompurify";
import type { Source } from "@/api/types";

/**
 * Renderer Markdown dùng chung cho chat và màn tài liệu.
 * Mọi thứ đi qua `markdown-it` rồi `DOMPurify` với allowlist chặt.
 */

export type MarkdownSource = Partial<Source> & { heading?: string | null };

export interface RenderMarkdownOptions {
  /** Tự động chuyển URL trần (http/https/mailto) và email thành thẻ `<a>`. */
  linkify?: boolean;
  /** Bật plugin biến `[n]` thành chip trích dẫn (tắt khi render nội dung nguồn). */
  enableCitations?: boolean;
}

interface MarkdownEnv {
  sources?: MarkdownSource[];
}

const CITATION_CLASS = "citation-chip";

/** Class CSS đã có trong `document.css`/`chat.css`, giữ nguyên giao diện cũ. */
const TOKEN_CLASSES: Partial<Record<string, string>> = {
  paragraph_open: "doc-p",
  bullet_list_open: "doc-ul",
  ordered_list_open: "doc-ol",
  blockquote_open: "doc-blockquote",
  table_open: "doc-table",
  hr: "doc-hr",
  code_inline: "doc-inline-code",
};

const SAFE_LINK_PROTOCOL = /^(?:https?:|mailto:)/i;

function decorateTokens(tokens: Token[]): void {
  for (const token of tokens) {
    if (token.type === "heading_open") {
      token.attrJoin("class", `doc-h${token.tag.slice(1)}`);
    } else if (TOKEN_CLASSES[token.type]) {
      token.attrJoin("class", TOKEN_CLASSES[token.type] as string);
    } else if (token.type === "link_open") {
      token.attrJoin("class", "doc-link");
      token.attrSet("target", "_blank");
      token.attrSet("rel", "noopener noreferrer");
    }

    if (token.children) decorateTokens(token.children);
  }
}

const RAW_TABLE_OPEN = /<table\b/gi;
const RAW_TABLE_CLOSE = /<\/table>/gi;

function wrapRawHtmlTables(tokens: Token[]): void {
  for (const token of tokens) {
    if (token.type === "html_block" && /<table\b/i.test(token.content)) {
      token.content = token.content
        .replace(RAW_TABLE_OPEN, '<div class="doc-table-wrapper"><table')
        .replace(RAW_TABLE_CLOSE, "</table></div>");
    }
    if (token.children) wrapRawHtmlTables(token.children);
  }
}

const renderToken: RendererRule = (tokens, idx, options, _env, self) =>
  self.renderToken(tokens, idx, options);

/**
 * Plugin chip trích dẫn `[n]`.
 * Chạy trong bộ parse nên `[n]` trong inline code, code block hoặc link label
 * không bị biến thành chip.
 */
function citationPlugin(instance: MarkdownItInstance): void {
  instance.inline.ruler.before("text", "doc_citation", (state, silent) => {
    const start = state.pos;
    if (state.src.charCodeAt(start) !== 0x5b /* [ */) return false;

    const match = /^\[(\d{1,3})\]/.exec(state.src.slice(start));
    if (!match) return false;

    if (!silent) {
      const token = state.push("doc_citation", "", 0);
      token.content = match[1];
    }
    state.pos += match[0].length;
    return true;
  });

  instance.renderer.rules.doc_citation = (tokens, idx, _options, env) => {
    const id = tokens[idx].content;
    const rawEnv = env as MarkdownEnv | undefined;
    const sources = Array.isArray(rawEnv?.sources) ? rawEnv.sources : [];
    const source = sources.find((item) => String(item?.citation_id) === id);

    if (!source) return `[${instance.utils.escapeHtml(id)}]`;

    const label =
      source.locator || source.section_path || source.heading || source.source_name || "";
    const ariaLabel = `Xem nguồn trích dẫn số ${id}${label ? `: ${label}` : ""}`;

    return (
      `<button type="button" class="${CITATION_CLASS}" ` +
      `data-citation-id="${instance.utils.escapeHtml(id)}" ` +
      `aria-label="${instance.utils.escapeHtml(ariaLabel)}">` +
      `${instance.utils.escapeHtml(id)}</button>`
    );
  };
}

function createMarkdownInstance({
  linkify,
  enableCitations,
}: Required<RenderMarkdownOptions>): MarkdownItInstance {
  const instance = new MarkdownIt({
    html: true,
    linkify,
    // Giữ xuống dòng đơn: tài liệu PDF/DOCX tách dòng theo layout.
    breaks: true,
    typographer: false,
  });

  if (linkify) {
    // Chỉ linkify URL có scheme (http/https/mailto) và email, tránh nhận nhầm tên file hay "Điều 1.Học".
    instance.linkify.set({ fuzzyLink: false, fuzzyEmail: true });
  }

  instance.core.ruler.push("doc_classes", (state) => {
    decorateTokens(state.tokens);
  });

  instance.core.ruler.push("doc_raw_tables", (state) => {
    wrapRawHtmlTables(state.tokens);
  });

  const defaultTableOpen = instance.renderer.rules.table_open || renderToken;
  const defaultTableClose = instance.renderer.rules.table_close || renderToken;

  instance.renderer.rules.table_open = (tokens, idx, options, env, self) =>
    `<div class="doc-table-wrapper">${defaultTableOpen(tokens, idx, options, env, self)}`;
  instance.renderer.rules.table_close = (tokens, idx, options, env, self) =>
    `${defaultTableClose(tokens, idx, options, env, self)}</div>`;

  instance.renderer.rules.fence = (tokens, idx) => {
    const token = tokens[idx];
    const info = token.info ? instance.utils.escapeHtml(token.info.trim()) : "";
    const langClass = info ? ` language-${info}` : "";
    return (
      `<pre class="doc-pre"><code class="doc-code-block${langClass}">` +
      `${instance.utils.escapeHtml(token.content)}</code></pre>\n`
    );
  };

  instance.renderer.rules.code_block = (tokens, idx) =>
    `<pre class="doc-pre"><code class="doc-code-block">${instance.utils.escapeHtml(
      tokens[idx].content
    )}</code></pre>\n`;

  instance.renderer.rules.image = (tokens, idx) =>
    instance.utils.escapeHtml(String(tokens[idx].content || tokens[idx].attrGet("alt") || ""));

  if (enableCitations) {
    instance.use(citationPlugin);
  }

  return instance;
}

const instanceCache = new Map<string, MarkdownItInstance>();

function getMarkdownInstance(options: Required<RenderMarkdownOptions>): MarkdownItInstance {
  const key = `${options.linkify ? 1 : 0}:${options.enableCitations ? 1 : 0}`;
  let instance = instanceCache.get(key);
  if (!instance) {
    instance = createMarkdownInstance(options);
    instanceCache.set(key, instance);
  }
  return instance;
}

const ALLOWED_TAGS = [
  "a",
  "b",
  "blockquote",
  "br",
  "button",
  "caption",
  "code",
  "col",
  "colgroup",
  "dd",
  "del",
  "div",
  "dl",
  "dt",
  "em",
  "h1",
  "h2",
  "h3",
  "h4",
  "h5",
  "h6",
  "hr",
  "i",
  "ins",
  "li",
  "mark",
  "ol",
  "p",
  "pre",
  "s",
  "span",
  "strong",
  "sub",
  "sup",
  "table",
  "tbody",
  "td",
  "tfoot",
  "th",
  "thead",
  "tr",
  "u",
  "ul",
];

const ALLOWED_ATTR = [
  "align",
  "aria-label",
  "class",
  "colspan",
  "data-citation-id",
  "href",
  "rel",
  "rowspan",
  "scope",
  "start",
  "target",
  "title",
  "type",
  "valign",
];

const FORBID_TAGS = [
  "audio",
  "base",
  "canvas",
  "embed",
  "form",
  "iframe",
  "img",
  "input",
  "link",
  "math",
  "meta",
  "noscript",
  "object",
  "option",
  "script",
  "select",
  "source",
  "style",
  "svg",
  "template",
  "textarea",
  "track",
  "video",
];

const SANITIZE_CONFIG = {
  ALLOWED_TAGS,
  ALLOWED_ATTR,
  FORBID_TAGS,
  ALLOW_DATA_ATTR: false,
  ALLOW_ARIA_ATTR: true,
  KEEP_CONTENT: true,
};

const ALLOWED_CLASS = /^(?:doc-[a-z0-9-]+|citation-chip)$/;

DOMPurify.addHook("afterSanitizeAttributes", (node) => {
  if (!(node instanceof Element)) return;
  const tagName = node.tagName.toLowerCase();

  if (tagName === "a") {
    const href = (node.getAttribute("href") || "").trim();
    const isAllowed =
      href.startsWith("#") || href.startsWith("/") || SAFE_LINK_PROTOCOL.test(href);

    if (!isAllowed) {
      node.removeAttribute("href");
    } else {
      node.setAttribute("rel", "noopener noreferrer");
      node.setAttribute("target", "_blank");
    }
  }

  // Chỉ giữ class của giao diện; class lạ từ HTML thô bị bỏ.
  const classValue = node.getAttribute("class");
  if (classValue) {
    const kept = classValue
      .split(/\s+/)
      .filter((name) => name && ALLOWED_CLASS.test(name));
    if (kept.length > 0) node.setAttribute("class", kept.join(" "));
    else node.removeAttribute("class");
  }

  if (tagName === "table") node.classList.add("doc-table");
});

/** Trả về HTML đã render + sanitize. */
export function renderMarkdownHtml(
  rawText: string,
  sources: MarkdownSource[] = [],
  options: RenderMarkdownOptions = {}
): string {
  if (!rawText) return "";
  const resolved: Required<RenderMarkdownOptions> = {
    linkify: options.linkify ?? false,
    enableCitations: options.enableCitations ?? true,
  };
  const instance = getMarkdownInstance(resolved);
  const rendered = instance.render(
    String(rawText),
    resolved.enableCitations ? { sources } : {}
  );
  return DOMPurify.sanitize(rendered, SANITIZE_CONFIG);
}

const HTML_ENTITY_MAP: Record<string, string> = {
  "&amp;": "&",
  "&lt;": "<",
  "&gt;": ">",
  "&quot;": '"',
  "&#39;": "'",
  "&nbsp;": " ",
};

function decodeBasicEntities(text: string): string {
  return text.replace(/&(?:amp|lt|gt|quot|#39|nbsp);/gi, (match) => {
    return HTML_ENTITY_MAP[match.toLowerCase()] ?? match;
  });
}

function normalizeHeadingKey(raw: string): string {
  return decodeBasicEntities(raw)
    .replace(/^#{1,6}\s+/, "")
    .replace(/\s*#+\s*$/, "")
    .replace(/!\[([^\]]*)\]\([^)]*\)/g, "$1")
    .replace(/\[([^\]]+)\]\([^)]*\)/g, "$1")
    .replace(/[*_`~]/g, "")
    .normalize("NFC")
    .toLowerCase()
    .replace(/\s+/g, " ")
    .replace(/[:.\-–—\s]+$/, "")
    .trim();
}

/**
 * Ẩn dòng heading ATX đầu tiên nếu trùng với tiêu đề đã hiển thị ở header.
 * Giữ nguyên mọi sub-heading bên trong phần thân văn bản.
 */
export function stripDuplicateLeadingHeading(
  rawText: string,
  displayedHeaders: Array<string | null | undefined> = []
): string {
  if (!rawText) return "";
  const normalized = rawText.replace(/\r\n?/g, "\n");
  if (!displayedHeaders.length) return normalized;

  const lines = normalized.split("\n");
  let firstIdx = 0;
  while (firstIdx < lines.length && !lines[firstIdx].trim()) {
    firstIdx += 1;
  }
  if (firstIdx >= lines.length) return "";

  const headingMatch = /^#{1,6}\s+(.+?)\s*#*$/.exec(lines[firstIdx].trim());
  if (!headingMatch) return normalized;

  const headingKey = normalizeHeadingKey(headingMatch[1]);
  if (!headingKey) return normalized;

  const headerKeys = new Set<string>();
  for (const header of displayedHeaders) {
    if (!header) continue;
    const fullKey = normalizeHeadingKey(header);
    if (fullKey) headerKeys.add(fullKey);

    for (const segment of header.split(/\s*[>›/]\s*/)) {
      const segKey = normalizeHeadingKey(segment);
      if (segKey) headerKeys.add(segKey);
      const beforeDot = segment.split(/\s*[·|]\s*/)[0];
      const dotKey = normalizeHeadingKey(beforeDot);
      if (dotKey) headerKeys.add(dotKey);
    }
  }

  if (!headerKeys.has(headingKey)) return normalized;

  let nextIdx = firstIdx + 1;
  while (nextIdx < lines.length && !lines[nextIdx].trim()) {
    nextIdx += 1;
  }
  return lines.slice(nextIdx).join("\n");
}

/**
 * Chuyển chuỗi Markdown/HTML thô sang plain-text sạch cho tooltip / popover xem nhanh.
 * Giữ nội dung đọc được (bảng ngăn cách bằng "·", link giữ nhãn), không để lọt ký tự Markdown thô.
 */
export function markdownToPlainText(
  rawText: string,
  displayedHeaders: Array<string | null | undefined> = []
): string {
  if (!rawText) return "";
  const withoutDup = stripDuplicateLeadingHeading(rawText, displayedHeaders);

  const lines = withoutDup.split("\n");
  const cleanedLines: string[] = [];

  for (const rawLine of lines) {
    const trimmed = rawLine.trim();
    if (!trimmed) continue;
    // Bỏ dòng mở/đóng fenced code block và dòng kẻ ngang.
    if (/^(?:`{3,}|~{3,})/.test(trimmed)) continue;
    if (/^(?:[-*_]\s*){3,}$/.test(trimmed)) continue;
    // Bỏ dòng phân cách header của bảng Markdown (| --- | :---: |).
    if (/^\|?(?:\s*:?-{3,}:?\s*\|)+\s*(?::?-{3,}:?\s*\|?)?$/.test(trimmed)) continue;

    let line = trimmed;
    // Bảng pipe: bỏ dấu | hai đầu, đổi | giữa các cột thành " · ".
    if (line.includes("|") && (/^\|/.test(line) || /\|\s*$/.test(line) || (line.match(/\|/g)?.length ?? 0) >= 2)) {
      line = line
        .replace(/^\|+/, "")
        .replace(/\|+$/, "")
        .split("|")
        .map((cell) => cell.trim())
        .filter(Boolean)
        .join(" · ");
    }

    line = line
      .replace(/^#{1,6}\s+/, "")
      .replace(/^\s*(?:>\s*)+/, "")
      .replace(/^\s*[-*+]\s+/, "")
      .replace(/!\[([^\]]*)\]\([^)]*\)/g, "$1")
      .replace(/\[([^\]]+)\]\([^)]*\)/g, "$1")
      .replace(/<br\s*\/?>/gi, " ")
      .replace(/<\/(?:td|th|tr|p|div|li|h[1-6])>/gi, " ")
      .replace(/<[^>]+>/g, " ")
      .replace(/`([^`]+)`/g, "$1")
      .replace(/\\([\\`*_{}[\]()#+\-.!|])/g, "$1")
      .replace(/~~([\s\S]*?)~~/g, "$1")
      .replace(/\*{1,3}([^*\n]+?)\*{1,3}/g, "$1")
      .replace(/(^|[\s([{"'“‘])_{1,3}([^_\n]+?)_{1,3}(?=$|[\s)\]}"'”’.,;:!?])/g, "$1$2")
      .replace(/\*\*/g, "")
      .replace(/__/g, "");

    line = decodeBasicEntities(line).replace(/\s+/g, " ").trim();
    if (line) cleanedLines.push(line);
  }

  return cleanedLines.join(" ").replace(/\s+/g, " ").trim();
}
