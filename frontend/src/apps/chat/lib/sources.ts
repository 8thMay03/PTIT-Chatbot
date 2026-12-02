import type { Source } from "@/api/types";

export interface ParsedClause {
  num: string | null;
  text: string;
}

/** Bỏ ký hiệu Markdown thô ở trích đoạn nguồn và văn bản gốc (P2). */
export function stripMarkdownSyntax(raw: string): string {
  return raw
    .replace(/^#{1,6}\s+/gm, "")
    .replace(/\*\*(.*?)\*\*/g, "$1")
    .replace(/__(.*?)__/g, "$1")
    .replace(/`([^`]+)`/g, "$1")
    .replace(/^\s*[-*+]\s+/gm, "")
    .trim();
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

/** Tách nội dung thành từng Khoản đánh số (1., 2., ...) sau khi bỏ Markdown. */
export function parseClauses(rawText: string): ParsedClause[] {
  const clean = stripMarkdownSyntax(rawText);
  if (!clean) return [];
  const lines = clean.split("\n").map((l) => l.trim()).filter(Boolean);
  const clauses: ParsedClause[] = [];

  for (const line of lines) {
    const match = /^(?:Khoản\s+)?(\d+[a-z]?)[.)]\s+(.+)$/i.exec(line);
    if (match) {
      clauses.push({ num: match[1], text: match[2].trim() });
    } else if (clauses.length > 0 && clauses[clauses.length - 1].num !== null) {
      clauses[clauses.length - 1].text = `${clauses[clauses.length - 1].text} ${line}`;
    } else {
      clauses.push({ num: null, text: line });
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
