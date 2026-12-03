/**
 * Đánh dấu đoạn văn của một chunk trong bản Markdown đã render.
 *
 * Khung hiển thị `parsed_text` sau khi `markdown-it` + DOMPurify, còn chunk được
 * tách từ `clean_text(parsed_text)`. Hai bên khác nhau ở cú pháp Markdown, thẻ
 * HTML trong bảng và những dòng bị cleaner bỏ (số trang, quốc hiệu, khối chữ
 * ký…). Vì vậy không so khớp chuỗi thô: mỗi bên được tách thành token chữ/số,
 * chọn token hiếm trong đoạn đầu chunk làm mốc rồi nối tiếp hai chiều, cho phép
 * bỏ qua vài token lạc.
 *
 * Chọn mốc theo độ hiếm (không phải cửa sổ cố định) để tài liệu lặp cấu trúc —
 * hàng trăm "Điều N. …" giống nhau — vẫn khớp đúng đoạn.
 */

const TOKEN_PATTERN = /[\p{L}\p{N}]+/gu;
const HTML_TAG = /<[^>]*>/g;
const ZERO_WIDTH = /[\u200b-\u200d\ufeff]/g;
const VN_D_STROKE = /[đð]/g;

export const CHUNK_MARK_CLASS = "chunk-highlight-mark";

/** Một token chữ/số trong text node, kèm khoảng offset để bọc `<mark>`. */
interface TextToken {
  text: string;
  node: Text;
  start: number;
  end: number;
}

/** Vùng đã khớp, tính trên chỉ số token của chunk và của DOM. */
interface Alignment {
  chunkStart: number;
  chunkEnd: number;
  domStart: number;
  domEnd: number;
  chars: number;
}

interface Extension {
  index: number;
  cost: number;
}

/** Chỉ chọn mốc trong đoạn đầu chunk: phần đuôi đã được nối tiếp sau mốc. */
const SEED_WINDOW = 12;
/** Bỏ qua mốc quá phổ biến trong tài liệu (token một ký tự, số trang lặp…). */
const SEED_MAX_FREQUENCY = 400;
/** Số token lạc được bỏ qua mỗi bên khi nối tiếp (dòng bị cleaner bỏ / URL…). */
const DOM_SKIP = 10;
const CHUNK_SKIP = 6;
const MAX_SKIPS = 200;
/** Trần công so khớp cho một lần dò: tài liệu rất lớn vẫn không treo khi trỏ chuột. */
const MAX_WORK = 300_000;
const MIN_TOKENS = 4;
const MIN_CHARS = 16;
/** Chunk dài mà chỉ khớp được một mẩu nhỏ thì gần như chắc chắn khớp nhầm. */
const MIN_COVERAGE = 0.3;
const COVERAGE_CHARS = 120;

function normalizeToken(raw: string): string {
  return raw.normalize("NFC").replace(ZERO_WIDTH, "").replace(VN_D_STROKE, "d").toLowerCase();
}

function tokenize(value: string): string[] {
  return (value.match(TOKEN_PATTERN) ?? []).map(normalizeToken).filter(Boolean);
}

function collectTokens(root: HTMLElement): TextToken[] {
  const doc = root.ownerDocument ?? document;
  const walker = doc.createTreeWalker(root, NodeFilter.SHOW_TEXT);
  const tokens: TextToken[] = [];

  for (let node = walker.nextNode(); node; node = walker.nextNode()) {
    const value = node.nodeValue ?? "";
    if (!value.trim()) continue;
    const tag = node.parentElement?.tagName.toLowerCase();
    if (tag === "script" || tag === "style") continue;

    for (const match of value.matchAll(TOKEN_PATTERN)) {
      const raw = match[0];
      const start = match.index ?? 0;
      tokens.push({ text: normalizeToken(raw), node: node as Text, start, end: start + raw.length });
    }
  }

  return tokens;
}

/** Vị trí từng token trong DOM: tra mốc theo token thay vì quét toàn bộ. */
function indexTokens(dom: TextToken[]): Map<string, number[]> {
  const index = new Map<string, number[]>();
  for (let position = 0; position < dom.length; position += 1) {
    const list = index.get(dom[position].text);
    if (list) list.push(position);
    else index.set(dom[position].text, [position]);
  }
  return index;
}

function sumLength(tokens: string[], from: number, to: number): number {
  let total = 0;
  for (let index = from; index < to && index < tokens.length; index += 1) total += tokens[index].length;
  return total;
}

/** Chỉ số token của chunk trong đoạn đầu, mỗi token một lần, xếp từ hiếm tới phổ biến. */
function pickSeeds(chunk: readonly string[], domIndex: Map<string, number[]>): number[] {
  const unique = new Set<string>();
  const seeds: number[] = [];
  for (let at = 0; at < Math.min(SEED_WINDOW, chunk.length); at += 1) {
    if (unique.has(chunk[at])) continue;
    unique.add(chunk[at]);
    const positions = domIndex.get(chunk[at]);
    // Mốc chưa có trong tài liệu thì không dùng được; mốc quá phổ biến thì tốn công vô ích.
    if (!positions || positions.length === 0 || positions.length > SEED_MAX_FREQUENCY) continue;
    seeds.push(at);
  }

  const frequency = (at: number) => domIndex.get(chunk[at])?.length ?? Number.MAX_SAFE_INTEGER;
  return seeds.sort((a, b) => frequency(a) - frequency(b) || a - b);
}

/** Token mang thông tin phân biệt (có chữ số): không bao giờ được phép "bỏ qua" ở phía chunk. */
const SIGNIFICANT_TOKEN = /\d/;
/** Chỉ kiểm tra token số trong đoạn đầu chunk: đủ để phát hiện chunk của bản khác. */
const SIGNIFICANT_WINDOW = 60;

/**
 * Chunk có token số mà bản render không hề có ⇒ chunk thuộc bản parse khác
 * (hoặc đã bị chia lại) nên không thể khớp đúng. Ví dụ "Điều 999" không được
 * phép khớp vào "Điều 1" chỉ vì phần đuôi giống nhau.
 */
function hasForeignNumbers(chunk: string[], domIndex: Map<string, number[]>): boolean {
  const limit = Math.min(SIGNIFICANT_WINDOW, chunk.length);
  for (let at = 0; at < limit; at += 1) {
    if (!SIGNIFICANT_TOKEN.test(chunk[at])) continue;
    if (!domIndex.has(chunk[at])) return true;
  }
  return false;
}

function prevInDom(dom: TextToken[], from: number, target: string, limit: number): number | null {
  const stop = Math.max(-1, from - limit - 1);
  for (let index = from - 1; index > stop; index -= 1) {
    if (dom[index].text === target) return index;
  }
  return null;
}

function prevInChunk(chunk: readonly string[], from: number, target: string, limit: number): number | null {
  const stop = Math.max(-1, from - limit - 1);
  for (let index = from - 1; index > stop; index -= 1) {
    if (chunk[index] === target) return index;
    if (SIGNIFICANT_TOKEN.test(chunk[index])) return null;
  }
  return null;
}

function nextInDom(dom: TextToken[], from: number, target: string, limit: number): number | null {
  const stop = Math.min(dom.length, from + limit + 1);
  for (let index = from + 1; index < stop; index += 1) {
    if (dom[index].text === target) return index;
  }
  return null;
}

/** Tìm token tiếp theo phía chunk; không nhảy qua token số (xem `SIGNIFICANT_TOKEN`). */
function nextInChunk(chunk: readonly string[], from: number, target: string, limit: number): number | null {
  const stop = Math.min(chunk.length, from + limit + 1);
  for (let index = from + 1; index < stop; index += 1) {
    if (chunk[index] === target) return index;
    // Bỏ qua một con số là bỏ qua đúng phần phân biệt "Điều 1" với "Điều 12".
    if (SIGNIFICANT_TOKEN.test(chunk[index])) return null;
  }
  return null;
}

/** Nối ngược từ mốc: bên nào có token thừa (dòng bị cleaner bỏ) thì bỏ qua bên đó. */
function extendBack(
  dom: TextToken[],
  chunk: readonly string[],
  domAt: number,
  chunkAt: number
): Extension & { chunk: number } {
  let domIndex = domAt - 1;
  let chunkIndex = chunkAt - 1;
  let skipped = 0;
  let cost = 0;

  while (domIndex >= 0 && chunkIndex >= 0 && skipped < MAX_SKIPS) {
    cost += 1;
    if (dom[domIndex].text === chunk[chunkIndex]) {
      domIndex -= 1;
      chunkIndex -= 1;
      continue;
    }
    const domBack = prevInDom(dom, domIndex, chunk[chunkIndex], DOM_SKIP);
    if (domBack !== null) {
      skipped += domIndex - domBack;
      domIndex = domBack - 1;
      continue;
    }
    const chunkBack = prevInChunk(chunk, chunkIndex, dom[domIndex].text, CHUNK_SKIP);
    if (chunkBack === null) break;
    skipped += chunkIndex - chunkBack;
    chunkIndex = chunkBack - 1;
  }

  return { index: domIndex + 1, chunk: chunkIndex + 1, cost: cost + skipped };
}

/** Nối xuôi từ mốc, cùng quy tắc với `extendBack`. */
function extendForward(
  dom: TextToken[],
  chunk: readonly string[],
  domAt: number,
  chunkAt: number
): Extension & { chunk: number } {
  let domIndex = domAt + 1;
  let chunkIndex = chunkAt + 1;
  let skipped = 0;
  let cost = 0;

  while (domIndex < dom.length && chunkIndex < chunk.length && skipped < MAX_SKIPS) {
    cost += 1;
    if (dom[domIndex].text === chunk[chunkIndex]) {
      domIndex += 1;
      chunkIndex += 1;
      continue;
    }
    const domAhead = nextInDom(dom, domIndex, chunk[chunkIndex], DOM_SKIP);
    const chunkAhead = nextInChunk(chunk, chunkIndex, dom[domIndex].text, CHUNK_SKIP);
    if (domAhead !== null && (chunkAhead === null || domAhead - domIndex <= chunkAhead - chunkIndex)) {
      skipped += domAhead - domIndex;
      domIndex = domAhead;
    } else if (chunkAhead !== null) {
      skipped += chunkAhead - chunkIndex;
      chunkIndex = chunkAhead;
    } else {
      break;
    }
  }

  return { index: domIndex - 1, chunk: chunkIndex - 1, cost: cost + skipped };
}

/** Khớp hai chiều quanh một cặp token bằng nhau. */
function alignAt(dom: TextToken[], chunk: readonly string[], domAt: number, chunkAt: number): Alignment {
  const head = extendBack(dom, chunk, domAt, chunkAt);
  const tail = extendForward(dom, chunk, domAt, chunkAt);
  const chunkStart = Math.min(head.chunk, chunkAt);
  const chunkEnd = Math.max(tail.chunk, chunkAt);
  const domStart = Math.min(head.index, domAt);
  const domEnd = Math.max(tail.index, domAt);

  return {
    chunkStart,
    chunkEnd,
    domStart,
    domEnd,
    chars: sumLength(chunk as string[], chunkStart, chunkEnd + 1),
  };
}

function alignTokens(dom: TextToken[], chunk: string[]): Alignment | null {
  const domIndex = indexTokens(dom);
  if (hasForeignNumbers(chunk, domIndex)) return null;

  const chunkChars = sumLength(chunk, 0, chunk.length);
  const minChars = Math.max(MIN_CHARS, Math.min(chunkChars * MIN_COVERAGE, COVERAGE_CHARS));
  let best: Alignment | null = null;
  let work = 0;

  for (const at of pickSeeds(chunk, domIndex)) {
    for (const from of domIndex.get(chunk[at]) ?? []) {
      const alignment = alignAt(dom, chunk, from, at);
      work += 1 + alignment.chars;
      if (!best || alignment.chars > best.chars) best = alignment;
      // Khớp trọn chunk là kết quả tốt nhất có thể: dừng ngay.
      if (alignment.chunkStart === 0 && alignment.chunkEnd === chunk.length - 1) return alignment;
      if (work > MAX_WORK) break;
    }
    if (work > MAX_WORK) break;
  }

  if (!best || best.chars < minChars) return null;
  const matchedTokens = best.domEnd - best.domStart + 1;
  // Chunk dài đáng kể mà vùng khớp không phủ gần hết thì là khớp nhầm.
  const chunkTokens = best.chunkEnd - best.chunkStart + 1;
  if (chunkTokens >= MIN_TOKENS * 4 && matchedTokens < chunkTokens * 0.5) return null;
  return matchedTokens < MIN_TOKENS ? null : best;
}

/** Bọc các token đã khớp bằng `<mark>`; trả về mark đầu tiên (để cuộn tới). */
function wrapTokens(tokens: TextToken[], start: number, end: number): HTMLElement | null {
  const doc = tokens[start]?.node.ownerDocument ?? document;
  const segments: { node: Text; start: number; end: number }[] = [];

  for (let index = start; index <= end; index += 1) {
    const token = tokens[index];
    const last = segments.at(-1);
    if (last && last.node === token.node) last.end = token.end;
    else segments.push({ node: token.node, start: token.start, end: token.end });
  }

  let first: HTMLElement | null = null;
  // Từ cuối lên: tách một text node không làm lệch offset của các node khác.
  for (let index = segments.length - 1; index >= 0; index -= 1) {
    const segment = segments[index];
    if (!segment.node.parentNode) continue;
    const range = doc.createRange();
    range.setStart(segment.node, segment.start);
    range.setEnd(segment.node, segment.end);
    const mark = doc.createElement("mark");
    mark.className = CHUNK_MARK_CLASS;
    range.surroundContents(mark);
    first = mark;
  }

  return first;
}

/** Gỡ mọi đánh dấu và gộp lại text node để DOM trở về đúng như bản render. */
export function clearChunkHighlight(root: HTMLElement): void {
  const marks = root.querySelectorAll(`mark.${CHUNK_MARK_CLASS}`);
  if (marks.length === 0) return;
  marks.forEach((mark) => mark.replaceWith(mark.textContent ?? ""));
  root.normalize();
}

/** Đánh dấu vị trí của `chunkText` trong DOM đã render; `null` khi không khớp. */
export function highlightChunkText(root: HTMLElement, chunkText: string): HTMLElement | null {
  clearChunkHighlight(root);
  const chunk = tokenize(chunkText.replace(HTML_TAG, " "));
  if (chunk.length === 0) return null;

  const tokens = collectTokens(root);
  const alignment = alignTokens(tokens, chunk);
  if (!alignment) return null;

  return wrapTokens(tokens, alignment.domStart, alignment.domEnd);
}

/** Cuộn khung chứa để mark nằm trong tầm nhìn, giữ nguyên vị trí trang. */
export function scrollMarkIntoView(scroller: HTMLElement, mark: HTMLElement, smooth: boolean): void {
  // Khung chưa tràn (hoặc jsdom): không có gì để cuộn.
  if (scroller.scrollHeight <= scroller.clientHeight) return;

  const box = scroller.getBoundingClientRect();
  const rect = mark.getBoundingClientRect();
  const padding = 24;
  let delta = 0;
  if (rect.top < box.top + padding) delta = rect.top - box.top - padding;
  else if (rect.bottom > box.bottom - padding) delta = rect.bottom - box.bottom + padding;
  if (delta === 0) return;

  if (typeof scroller.scrollTo === "function") {
    scroller.scrollTo({ top: scroller.scrollTop + delta, behavior: smooth ? "smooth" : "auto" });
  } else {
    scroller.scrollTop += delta;
  }
}
