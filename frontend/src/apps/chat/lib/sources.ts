import type { Source } from "@/api/types";
import { markdownToPlainText, stripDuplicateLeadingHeading } from "@/lib/markdown";

export interface ParsedClause {
  num: string | null;
  text: string;
}

export interface CitationRenderBlock {
  markdown: string;
  highlighted: boolean;
  clauseNum: string | null;
}

const STANDALONE_BOLD_RE = /(?<!\*)\*\*(?!\*)/g;
const OCR_BOLD_QUOTE_RE = /\*\*([""'“”‘’])\*\*/g;
const TOP_CLAUSE_NUM_RE = /^(?:\*\*\s*)?(\d{1,2}[a-z]?)[.)](?:\*\*)?\s+\S/i;
const TOP_CLAUSE_WORD_RE = /^(?:\*\*\s*)?Khoản\s+(\d{1,2}[a-z]?)(?:\s*[.):])?(?:\*\*)?(?:\s+\S|$)/i;

/** Bỏ ký hiệu Markdown thô ở trích đoạn nguồn và văn bản gốc (P2). */
export function stripMarkdownSyntax(raw: string): string {
  return markdownToPlainText(raw);
}

/**
 * Vá nhẹ lỗi Markdown an toàn ngoài code block:
 * - decode `&amp;` còn sót
 * - bỏ dấu `**` bọc đơn lẻ dấu ngoặc kép (lỗi OCR)
 * - gỡ dấu `**` lẻ/mất cặp ở ranh giới chunk bị cắt ngang (không tự bịa bảng hay cấu trúc mới)
 */
function cleanPlainSegment(segment: string): string {
  const decoded = segment.replace(/&amp;/gi, "&").replace(OCR_BOLD_QUOTE_RE, "$1");

  return decoded
    .split(/(\n[ \t]*\n)/)
    .map((part, idx) => {
      if (idx % 2 === 1 || !part.includes("**")) return part;
      const matches = [...part.matchAll(STANDALONE_BOLD_RE)];
      if (matches.length % 2 === 0) return part;

      const first = matches[0];
      const last = matches[matches.length - 1];
      const firstIdx = first.index ?? 0;
      const lastIdx = last.index ?? 0;

      const firstCharBefore = firstIdx > 0 ? part[firstIdx - 1] : "";
      const firstCharAfter = part[firstIdx + 2] ?? "";
      const isStrayCloser = Boolean(firstCharBefore && !/\s/.test(firstCharBefore) && (!firstCharAfter || /\s/.test(firstCharAfter)));

      if (isStrayCloser) {
        return part.slice(0, firstIdx) + part.slice(firstIdx + 2);
      }

      const lastCharBefore = lastIdx > 0 ? part[lastIdx - 1] : "";
      const lastCharAfter = part[lastIdx + 2] ?? "";
      const isStrayOpener = Boolean((!lastCharBefore || /\s/.test(lastCharBefore)) && lastCharAfter && !/\s/.test(lastCharAfter));

      if (isStrayOpener) {
        return part.slice(0, lastIdx) + part.slice(lastIdx + 2);
      }

      if (matches.length === 1) {
        return part.slice(0, firstIdx) + part.slice(firstIdx + 2);
      }
      return part;
    })
    .join("");
}

function cleanOutsideInlineCode(text: string): string {
  const parts = text.split(/(`[^`\n]+`)/);
  return parts
    .map((part, idx) => (idx % 2 === 1 ? part : cleanPlainSegment(part)))
    .join("");
}

export function normalizeCitationMarkdown(rawText: string): string {
  if (!rawText) return "";
  const lines = rawText.replace(/\r\n?/g, "\n").split("\n");
  const segments: Array<{ isFence: boolean; text: string }> = [];

  let buffer: string[] = [];
  let inFence = false;
  let fenceChar = "";
  let fenceLen = 0;

  const flush = (isFence: boolean) => {
    if (!buffer.length) return;
    segments.push({ isFence, text: buffer.join("\n") });
    buffer = [];
  };

  for (const line of lines) {
    const fenceMatch = /^\s*(`{3,}|~{3,})/.exec(line);
    if (!inFence && fenceMatch) {
      flush(false);
      inFence = true;
      fenceChar = fenceMatch[1][0];
      fenceLen = fenceMatch[1].length;
      buffer.push(line);
    } else if (inFence && fenceMatch && fenceMatch[1][0] === fenceChar && fenceMatch[1].length >= fenceLen) {
      buffer.push(line);
      flush(true);
      inFence = false;
      fenceChar = "";
      fenceLen = 0;
    } else {
      buffer.push(line);
    }
  }
  flush(inFence);

  return segments
    .map((seg) => (seg.isFence ? seg.text : cleanOutsideInlineCode(seg.text)))
    .join("\n");
}

/** Chuẩn bị Markdown nguồn trước khi render: bỏ heading lặp ở đầu và vá nhẹ cú pháp an toàn. */
export function prepareCitationMarkdown(
  rawText: string,
  displayedHeaders: Array<string | null | undefined> = []
): string {
  if (!rawText) return "";
  const withoutDup = stripDuplicateLeadingHeading(rawText, displayedHeaders);
  return normalizeCitationMarkdown(withoutDup).trim();
}

/** Rút danh sách số hiệu Khoản được trích dẫn; trống nếu không xác định (P3). */
export function knownClauseNumbers(source: Pick<Source, "clauses" | "locator">): Set<string> {
  const nums = new Set<string>();
  for (const c of source.clauses ?? []) {
    const m = /(\d+[a-z]?)/i.exec(c);
    if (m) nums.add(m[1].toLowerCase());
  }
  const loc = source.locator ?? "";
  for (const m of loc.matchAll(/khoản\s+(\d+[a-z]?)/gi)) {
    nums.add(m[1].toLowerCase());
  }
  return nums;
}

function matchTopClauseNumber(line: string): string | null {
  if (!line || /^\s/.test(line)) return null;
  const wordMatch = TOP_CLAUSE_WORD_RE.exec(line);
  if (wordMatch) return wordMatch[1];
  const numMatch = TOP_CLAUSE_NUM_RE.exec(line);
  if (numMatch) return numMatch[1];
  return null;
}

/**
 * Tách văn bản Markdown thành các khối theo ranh giới Khoản cấp 1 nhưng GIỮ NGUYÊN
 * toàn bộ cấu trúc Markdown bên trong (bảng, list con a/b/c, đoạn văn nối tiếp),
 * sau đó gộp các khối không highlight liên tiếp để giữ liền mạch danh sách `<ol>`.
 */
export function groupClauseBlocks(
  markdown: string,
  highlightedNums: Set<string>
): CitationRenderBlock[] {
  const trimmed = markdown.trim();
  if (!trimmed) return [];
  if (highlightedNums.size === 0) {
    return [{ markdown: trimmed, highlighted: false, clauseNum: null }];
  }

  const lines = trimmed.split("\n");
  const spans: Array<{ num: string | null; startLine: number; endLine: number }> = [];

  let inFence = false;
  let fenceChar = "";
  let fenceLen = 0;
  let htmlTableDepth = 0;

  let currentNum: string | null = null;
  let currentStart = 0;
  let hasContent = false;

  for (let i = 0; i < lines.length; i += 1) {
    const line = lines[i];

    const fenceMatch = /^\s*(`{3,}|~{3,})/.exec(line);
    if (!inFence && fenceMatch) {
      inFence = true;
      fenceChar = fenceMatch[1][0];
      fenceLen = fenceMatch[1].length;
      hasContent = true;
      continue;
    }
    if (inFence) {
      if (fenceMatch && fenceMatch[1][0] === fenceChar && fenceMatch[1].length >= fenceLen) {
        inFence = false;
        fenceChar = "";
        fenceLen = 0;
      }
      hasContent = true;
      continue;
    }

    const openTables = (line.match(/<table\b/gi) ?? []).length;
    const closeTables = (line.match(/<\/table>/gi) ?? []).length;

    const clauseNum = htmlTableDepth === 0 ? matchTopClauseNumber(line) : null;
    if (clauseNum !== null) {
      if (hasContent && i > currentStart) {
        spans.push({ num: currentNum, startLine: currentStart, endLine: i });
      }
      currentNum = clauseNum;
      currentStart = i;
      hasContent = true;
    } else if (line.trim()) {
      hasContent = true;
    }

    htmlTableDepth = Math.max(0, htmlTableDepth + openTables - closeTables);
  }

  if (hasContent && currentStart < lines.length) {
    spans.push({ num: currentNum, startLine: currentStart, endLine: lines.length });
  }

  const hasAnyHighlight = spans.some(
    (span) => span.num !== null && highlightedNums.has(span.num.toLowerCase())
  );
  if (!hasAnyHighlight) {
    return [{ markdown: trimmed, highlighted: false, clauseNum: null }];
  }

  const blocks: CitationRenderBlock[] = [];
  let plainStart: number | null = null;
  let plainEnd = 0;

  const flushPlain = () => {
    if (plainStart === null) return;
    const text = lines.slice(plainStart, plainEnd).join("\n").trim();
    if (text) {
      blocks.push({ markdown: text, highlighted: false, clauseNum: null });
    }
    plainStart = null;
  };

  for (const span of spans) {
    const isHighlighted = Boolean(span.num && highlightedNums.has(span.num.toLowerCase()));
    if (isHighlighted) {
      flushPlain();
      const text = lines.slice(span.startLine, span.endLine).join("\n").trim();
      if (text) {
        blocks.push({ markdown: text, highlighted: true, clauseNum: span.num });
      }
    } else {
      if (plainStart === null) plainStart = span.startLine;
      plainEnd = span.endLine;
    }
  }
  flushPlain();

  return blocks;
}

/** Tách nội dung thành từng Khoản đánh số (1., 2., ...) sau khi bỏ Markdown. */
export function parseClauses(rawText: string): ParsedClause[] {
  const normalized = normalizeCitationMarkdown(rawText);
  if (!normalized.trim()) return [];
  const lines = normalized.split("\n");
  const clauses: ParsedClause[] = [];

  for (const rawLine of lines) {
    const clean = markdownToPlainText(rawLine);
    if (!clean) continue;
    const match = /^(?:Khoản\s+)?(\d+[a-z]?)[.)]\s+(.+)$/i.exec(clean);
    if (match) {
      clauses.push({ num: match[1], text: match[2].trim() });
    } else if (clauses.length > 0 && clauses[clauses.length - 1].num !== null) {
      clauses[clauses.length - 1].text = `${clauses[clauses.length - 1].text} ${clean}`;
    } else {
      clauses.push({ num: null, text: clean });
    }
  }
  return clauses;
}

export function splitSectionHeading(
  sectionPath: string | null | undefined,
  article: string | null | undefined
): {
  chapter: string | null;
  heading: string | null;
} {
  const parts = (sectionPath || "")
    .split(/\s*[>›/]\s*/)
    .map((p) => p.trim())
    .filter(Boolean);
  if (parts.length >= 2) {
    return {
      chapter: parts.slice(0, -1).join(" · "),
      heading: parts[parts.length - 1],
    };
  }
  if (parts.length === 1) {
    return { chapter: null, heading: parts[0] };
  }
  return { chapter: null, heading: article ?? null };
}

export function distinctDocumentCount(items: Source[]): number {
  const keys = new Set(items.map((s) => s.document_id || s.document_title || s.source_name));
  return Math.max(1, keys.size);
}
