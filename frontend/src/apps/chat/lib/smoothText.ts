const CURSOR_HTML = '<span class="v2-cursor" data-testid="streaming-cursor" aria-hidden="true"></span>';

const EMA_ALPHA = 0.25;
const ARRIVAL_WINDOW_MS = 1000;
const TARGET_LAG_SECONDS = 0.35;
const MIN_TARGET_BACKLOG = 10;
const CATCHUP_HORIZON_SECONDS = 1.4;
const MIN_REVEAL_CPS = 45;
const BASE_REVEAL_CPS = 72;
const MAX_REVEAL_CPS = 102;
const DRAIN_BASE_CPS = 72;
const DRAIN_MAX_SECONDS = 10.7;
const DRAIN_MAX_CPS = 108;

const WORD_CHAR_RE = /[\p{L}\p{M}\p{N}_]/u;
const COMBINING_MARK_RE = /\p{M}/u;
const MAX_HOLD_TAIL_WORD = 24;
const MAX_SCAN_AHEAD_WORD = 18;
const TRAILING_PUNCT_RE = /^[.,;:!?…)"'”’]+/;
const MARKDOWN_SYNTAX_RE = /(?:\*\*|__|~~|`{1,3}|^#{1,6}\s+|^>\s+|^[-*+]\s+)/gm;

export interface ArrivalSample {
  t: number;
  len: number;
}

function clamp(val: number, min: number, max: number): number {
  return Math.max(min, Math.min(max, val));
}

function isWordChar(ch: string | undefined): boolean {
  return Boolean(ch && WORD_CHAR_RE.test(ch));
}

export function computeRevealRate(curTextLength: number, cur: number, emaRate: number | null): number {
  const backlog = Math.max(0, curTextLength - cur);
  const fallbackRate = clamp(curTextLength * 2, MIN_REVEAL_CPS, BASE_REVEAL_CPS);
  const arrivalRate = emaRate !== null ? Math.min(emaRate, BASE_REVEAL_CPS) : fallbackRate;
  const targetBacklog = Math.max(MIN_TARGET_BACKLOG, arrivalRate * TARGET_LAG_SECONDS);
  return clamp(
    arrivalRate + (backlog - targetBacklog) / CATCHUP_HORIZON_SECONDS,
    MIN_REVEAL_CPS,
    MAX_REVEAL_CPS
  );
}

export function computeDrainRate(remainingChars: number): number {
  if (remainingChars <= 0) return DRAIN_BASE_CPS;
  return clamp(Math.max(DRAIN_BASE_CPS, remainingChars / DRAIN_MAX_SECONDS), DRAIN_BASE_CPS, DRAIN_MAX_CPS);
}

/** Cập nhật cửa sổ trượt và EMA tốc độ đến của gói dữ liệu stream. */
export function recordArrivalSample(
  samples: ArrivalSample[],
  now: number,
  textLength: number,
  prevEma: number | null
): number | null {
  const lastSample = samples[samples.length - 1];
  if (lastSample && textLength <= lastSample.len) return prevEma;
  samples.push({ t: now, len: textLength });
  while (samples.length > 2 && samples[1].t < now - ARRIVAL_WINDOW_MS) {
    samples.shift();
  }
  if (samples.length < 2) return prevEma;
  const spanSec = Math.max(0.016, (now - samples[0].t) / 1000);
  const windowRate = (samples[samples.length - 1].len - samples[0].len) / spanSec;
  return prevEma === null ? windowRate : EMA_ALPHA * windowRate + (1 - EMA_ALPHA) * prevEma;
}

/** Cắt từng ký tự an toàn khi chạy chậm: không tách dấu tổ hợp \p{M} hay cặp surrogate UTF-16. */
export function stepByCharacterSafe(text: string, targetIndex: number, minIndex: number): number {
  const len = text.length;
  let next = Math.max(minIndex, Math.min(len, targetIndex));
  if (next > 0 && next < len) {
    const prevCode = text.charCodeAt(next - 1);
    const curCode = text.charCodeAt(next);
    if (prevCode >= 0xd800 && prevCode <= 0xdbff && curCode >= 0xdc00 && curCode <= 0xdfff) {
      next += 1;
    }
  }
  while (next < len && COMBINING_MARK_RE.test(text[next])) {
    next += 1;
  }
  return Math.min(len, next);
}

/** Tìm vị trí cắt an toàn theo ranh giới từ để không cắt đôi tiếng Việt có dấu hoặc `[1`. */
export function snapToWordBoundary(
  text: string,
  targetIndex: number,
  minIndex: number,
  allowPartialTail: boolean
): number {
  const len = text.length;
  if (targetIndex <= 0) return 0;
  if (targetIndex >= len) {
    if (allowPartialTail) return len;
    let end = len;
    while (end > minIndex && isWordChar(text[end - 1])) end -= 1;
    return len - end <= MAX_HOLD_TAIL_WORD && end >= minIndex ? end : len;
  }

  let next = targetIndex;
  if (isWordChar(text[next - 1]) && isWordChar(text[next])) {
    let forward = next;
    while (forward < len && isWordChar(text[forward]) && forward - next < MAX_SCAN_AHEAD_WORD) {
      forward += 1;
    }
    if (forward === len && !allowPartialTail && forward - next >= MAX_HOLD_TAIL_WORD) {
      let back = next;
      while (back > minIndex && isWordChar(text[back - 1])) back -= 1;
      next = back;
    } else if (isWordChar(text[forward]) && !allowPartialTail) {
      let back = next;
      while (back > minIndex && isWordChar(text[back - 1])) back -= 1;
      next = back > minIndex ? back : next;
    } else {
      next = forward;
    }
  }

  const openBracket = text.lastIndexOf("[", next - 1);
  if (openBracket >= minIndex && next - openBracket <= 8) {
    const slice = text.slice(openBracket + 1, next);
    if (/^\d*$/.test(slice) && !text.slice(openBracket, next).includes("]")) {
      const closeBracket = text.indexOf("]", openBracket + 1);
      if (closeBracket !== -1 && closeBracket - openBracket <= 8) {
        next = closeBracket + 1;
      } else if (!allowPartialTail) {
        next = openBracket;
      }
    }
  }

  return Math.max(minIndex, Math.min(len, next));
}

function isInsideFencedCode(text: string): boolean {
  const fences = text.match(/```/g);
  return Boolean(fences && fences.length % 2 === 1);
}

/** Tạm ẩn hoặc đóng gọn cú pháp Markdown còn dang dở khi đang chạy chữ. */
export function stabilizeMarkdown(raw: string, isComplete: boolean): string {
  if (!raw || isComplete) return raw;

  let output = raw;
  if (isInsideFencedCode(output)) {
    const trimmed = output.replace(/\n`{1,2}$/, "");
    return trimmed === output ? `${output}\n\`\`\`` : `${trimmed}\n\`\`\``;
  }

  const lastOpenBracket = output.lastIndexOf("[");
  if (lastOpenBracket !== -1) {
    const tailAfterOpen = output.slice(lastOpenBracket);
    const closedAtTail = tailAfterOpen.indexOf("]");
    if (closedAtTail === -1 && !tailAfterOpen.includes("\n")) {
      output = output.slice(0, lastOpenBracket);
    } else if (closedAtTail !== -1) {
      const afterBracket = tailAfterOpen.slice(closedAtTail + 1);
      if (afterBracket.startsWith("(") && !afterBracket.includes(")") && !afterBracket.includes("\n")) {
        output = output.slice(0, lastOpenBracket);
      }
    }
  }

  output = output.replace(/(\*\*|~~|`)+$/, "");

  const lastParaStart = Math.max(output.lastIndexOf("\n\n") + 2, 0);
  const tailPara = output.slice(lastParaStart);
  const inlineCodeCount = (tailPara.match(/(?<!`)`(?!`)/g) ?? []).length;
  if (inlineCodeCount % 2 === 1) {
    const cleanTail = tailPara.trimEnd();
    const lastTick = cleanTail.lastIndexOf("`");
    if (lastTick !== -1 && lastTick < cleanTail.length - 1) {
      output = `${output.slice(0, lastParaStart)}${cleanTail}\``;
    } else if (lastTick !== -1) {
      output = `${output.slice(0, lastParaStart)}${cleanTail.slice(0, lastTick)}`;
    }
  }

  const boldCount = (output.slice(lastParaStart).match(/\*\*/g) ?? []).length;
  if (boldCount % 2 === 1) {
    const currentTail = output.slice(lastParaStart);
    const lastBold = currentTail.lastIndexOf("**");
    const contentAfterBold = currentTail.slice(lastBold + 2).trimEnd();
    if (contentAfterBold.length > 0) {
      output = `${output.slice(0, lastParaStart)}${currentTail.slice(0, lastBold + 2)}${contentAfterBold}**`;
    } else if (lastBold !== -1) {
      output = `${output.slice(0, lastParaStart)}${currentTail.slice(0, lastBold)}`;
    }
  }

  return output;
}

/** Tách nội dung Markdown thành từng đoạn độc lập (không cắt giữa code fence hay mục liền kề). */
export function splitMarkdownBlocks(markdown: string): string[] {
  if (!markdown) return [];
  const lines = markdown.split("\n");
  const blocks: string[] = [];
  let current: string[] = [];
  let inFence = false;

  const pushCurrent = () => {
    const text = current.join("\n").trim();
    if (text) blocks.push(text);
    current = [];
  };

  for (let i = 0; i < lines.length; i++) {
    const line = lines[i];
    if (line.trimStart().startsWith("```")) {
      inFence = !inFence;
      current.push(line);
      continue;
    }
    if (!inFence && line.trim() === "") {
      const prevLine = current[current.length - 1] ?? "";
      const nextLine = lines[i + 1] ?? "";
      const inListContinuity = /^(\s{2,}|[-*+] |\d+\. )/.test(nextLine) && /^([-*+] |\d+\. |\s{2,})/.test(prevLine);
      if (!inListContinuity) {
        pushCurrent();
        continue;
      }
    }
    current.push(line);
  }
  pushCurrent();
  return blocks;
}

export function completedParagraphEnd(text: string): number {
  let inFence = false;
  let lastBreak = 0;
  let pos = 0;
  const lines = text.split("\n");
  for (let i = 0; i < lines.length; i++) {
    const line = lines[i];
    if (line.trimStart().startsWith("```")) inFence = !inFence;
    pos += line.length + (i < lines.length - 1 ? 1 : 0);
    if (!inFence && line.trim() === "" && i < lines.length - 1) {
      lastBreak = pos;
    }
  }
  return lastBreak;
}

function hasVisibleChars(slice: string): boolean {
  return slice.replace(/[*_`~#>\s-]+/g, "").length > 0;
}

function countReadableChars(slice: string): number {
  return Math.max(1, slice.replace(MARKDOWN_SYNTAX_RE, "").length);
}

/** Bước tiến tối thiểu 1 từ hiển thị trọn vẹn (kèm dấu câu/khoảng trắng), bỏ qua bước rỗng chỉ có cú pháp Markdown. */
export function advanceVisibleWordStep(
  text: string,
  cur: number,
  minChars: number
): { next: number; visibleChars: number } {
  const len = text.length;
  if (cur >= len) return { next: len, visibleChars: 0 };

  let next = snapToWordBoundary(text, Math.min(len, cur + Math.max(1, minChars)), cur, true);

  if (next < len && !hasVisibleChars(text.slice(cur, next))) {
    let probe = next;
    while (probe < len && !hasVisibleChars(text.slice(cur, probe + 1))) {
      probe += 1;
    }
    next = probe < len ? snapToWordBoundary(text, Math.min(len, probe + 1), cur, true) : len;
  }

  while (next < len && (text[next] === "*" || text[next] === "_" || text[next] === "~" || text[next] === "`")) {
    next += 1;
  }

  const punctMatch = TRAILING_PUNCT_RE.exec(text.slice(next));
  if (punctMatch) {
    next += punctMatch[0].length;
  }

  while (next < len && (text[next] === " " || text[next] === "\t")) {
    next += 1;
  }

  return {
    next,
    visibleChars: countReadableChars(text.slice(cur, next)),
  };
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
