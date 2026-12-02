import MarkdownIt from "markdown-it";
import type { MarkdownIt as MarkdownItInstance, RendererRule, Token } from "markdown-it";
import DOMPurify from "dompurify";
import type { Source } from "@/api/types";

/**
 * Renderer Markdown dùng chung cho chat và màn tài liệu.
 * Mọi thứ đi qua `markdown-it` rồi `DOMPurify` với allowlist chặt.
 */

export type MarkdownSource = Partial<Source> & { heading?: string | null };

interface MarkdownEnv {
  sources?: MarkdownSource[];
}

const CITATION_CLASS = "citation-chip";

const md = new MarkdownIt({
  html: true,
  linkify: false,
  // Giữ xuống dòng đơn: tài liệu PDF/DOCX tách dòng theo layout.
  breaks: true,
  typographer: false,
});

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

md.core.ruler.push("doc_classes", (state) => {
  decorateTokens(state.tokens);
});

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

md.core.ruler.push("doc_raw_tables", (state) => {
  wrapRawHtmlTables(state.tokens);
});

const renderToken: RendererRule = (tokens, idx, options, _env, self) =>
  self.renderToken(tokens, idx, options);

const defaultTableOpen = md.renderer.rules.table_open || renderToken;
const defaultTableClose = md.renderer.rules.table_close || renderToken;

md.renderer.rules.table_open = (tokens, idx, options, env, self) =>
  `<div class="doc-table-wrapper">${defaultTableOpen(tokens, idx, options, env, self)}`;
md.renderer.rules.table_close = (tokens, idx, options, env, self) =>
  `${defaultTableClose(tokens, idx, options, env, self)}</div>`;

md.renderer.rules.fence = (tokens, idx) => {
  const token = tokens[idx];
  const info = token.info ? md.utils.escapeHtml(token.info.trim()) : "";
  const langClass = info ? ` language-${info}` : "";
  return (
    `<pre class="doc-pre"><code class="doc-code-block${langClass}">` +
    `${md.utils.escapeHtml(token.content)}</code></pre>\n`
  );
};

md.renderer.rules.code_block = (tokens, idx) =>
  `<pre class="doc-pre"><code class="doc-code-block">${md.utils.escapeHtml(
    tokens[idx].content
  )}</code></pre>\n`;

md.renderer.rules.image = (tokens, idx) =>
  md.utils.escapeHtml(String(tokens[idx].content || tokens[idx].attrGet("alt") || ""));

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

md.use(citationPlugin);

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
export function renderMarkdownHtml(rawText: string, sources: MarkdownSource[] = []): string {
  if (!rawText) return "";
  const rendered = md.render(String(rawText), { sources });
  return DOMPurify.sanitize(rendered, SANITIZE_CONFIG);
}
