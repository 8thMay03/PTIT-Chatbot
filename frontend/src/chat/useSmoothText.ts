import { useCallback, useEffect, useRef, useState } from "react";
import { useReducedMotion } from "motion/react";

const CHARS_PER_FRAME_MIN = 2;
const DONE_FLUSH_MAX_MS = 250;
const CACHE_REVEAL_MS = 560;

// Tham số điều tốc theo tốc độ đến thực tế (Plan 11 B4).
const START_MIN_CHARS = 12;
const START_WAIT_MS = 150;
const EMA_ALPHA = 0.3;
const ARRIVAL_WINDOW_MS = 1000;
const TARGET_LAG_SECONDS = 0.2;
const MIN_TARGET_BACKLOG = 6;
const CATCHUP_HORIZON_SECONDS = 0.5;
const MIN_REVEAL_CPS = 20;
const MAX_REVEAL_CPS = 1500;
const WORD_SNAP_THRESHOLD_CPS = 120;

const WORD_CHAR_RE = /[\p{L}\p{M}\p{N}_]/u;
const COMBINING_MARK_RE = /\p{M}/u;
const MAX_HOLD_TAIL_WORD = 24;
const MAX_SCAN_AHEAD_WORD = 18;

function isWordChar(ch: string | undefined): boolean {
  return Boolean(ch && WORD_CHAR_RE.test(ch));
}

/** Cắt từng ký tự an toàn khi chạy chậm: không tách dấu tổ hợp \p{M} hay cặp surrogate UTF-16. */
function stepByCharacterSafe(text: string, targetIndex: number, minIndex: number): number {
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

/**
 * Tìm vị trí cắt an toàn theo ranh giới từ để không cắt đôi tiếng Việt có dấu
 * và không nháy phần trích dẫn dở như `[1`.
 */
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
    // Khi vẫn đang stream, giữ lại từ đang gõ dở ở cuối buffer cho đến khi gặp dấu tách.
    let end = len;
    while (end > minIndex && isWordChar(text[end - 1])) {
      end -= 1;
    }
    if (len - end <= MAX_HOLD_TAIL_WORD && end >= minIndex) {
      return end;
    }
    return len;
  }

  let next = targetIndex;
  // Nếu cắt trúng giữa ký tự tổ hợp dấu hoặc giữa từ, đẩy tới hết từ (trong giới hạn ngắn).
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

  // Không cắt giữa cụm `[12]` khi ký tự `[` mở gần đây nhưng chưa đóng.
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

  // Giữ nguyên khối code đang mở, chỉ đóng tạm rào ``` để không hỏng bố cục phía sau.
  if (isInsideFencedCode(output)) {
    const trimmed = output.replace(/\n`{1,2}$/, "");
    return trimmed === output ? `${output}\n\`\`\`` : `${trimmed}\n\`\`\``;
  }

  // Ẩn trích dẫn `[1` hoặc liên kết `[nhãn](url` chưa đóng ở cuối chuỗi.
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

  // Không để dấu `**`, `~~`, `` ` `` trơ trọi ở cuối khi chưa có chữ theo sau.
  output = output.replace(/(\*\*|~~|`)+$/, "");

  // Đóng tạm `**` hoặc `` ` `` đang mở dở trong đoạn cuối để không lộ ký tự đánh dấu thô.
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

type RevealMode = "idle" | "streaming" | "flush" | "cache";

export interface UseSmoothTextOptions {
  text: string;
  isStreaming: boolean;
  /** Bật riêng cho câu trả lời vừa lấy từ cache trong lượt hỏi hiện tại (~560ms). */
  streamCached?: boolean;
  reducedMotion?: boolean;
}

export interface SmoothTextResult {
  revealedText: string;
  isRevealing: boolean;
  reduced: boolean;
}

interface ArrivalSample {
  t: number;
  len: number;
}

function clamp(val: number, min: number, max: number): number {
  return Math.max(min, Math.min(max, val));
}

export function useSmoothText({
  text,
  isStreaming,
  streamCached = false,
  reducedMotion,
}: UseSmoothTextOptions): SmoothTextResult {
  const prefersReduced = useReducedMotion();
  const reduced = reducedMotion ?? Boolean(prefersReduced);

  const initialCursor = reduced
    ? isStreaming
      ? completedParagraphEnd(text)
      : text.length
    : isStreaming || (streamCached && text.length > 0)
      ? 0
      : text.length;

  const [cursor, setCursor] = useState<number>(initialCursor);
  const cursorRef = useRef(initialCursor);
  const textRef = useRef(text);
  const isStreamingRef = useRef(isStreaming);
  const reducedRef = useRef(reduced);

  const prevTextRef = useRef(text);
  const prevStreamingRef = useRef(isStreaming);
  const streamSeqRef = useRef(0);
  const modeRef = useRef<RevealMode>(
    streamCached && text.length > 0 ? "cache" : isStreaming ? "streaming" : "idle"
  );
  const phaseStartRef = useRef<number | null>(
    streamCached && text.length > 0 ? performance.now() : null
  );
  const flushFromRef = useRef(0);

  // Ref theo dõi tốc độ đến thực tế trong phiên stream hiện tại.
  const samplesRef = useRef<ArrivalSample[]>(text.length > 0 ? [{ t: performance.now(), len: text.length }] : []);
  const emaRateRef = useRef<number | null>(null);
  const firstDataAtRef = useRef<number | null>(text.length > 0 ? performance.now() : null);
  const startedRef = useRef<boolean>(!isStreaming || text.length >= START_MIN_CHARS);
  const fracCharsRef = useRef<number>(0);

  textRef.current = text;
  isStreamingRef.current = isStreaming;
  reducedRef.current = reduced;

  const commitCursor = useCallback((next: number) => {
    cursorRef.current = next;
    setCursor(next);
  }, []);

  // Phát hiện câu mới hoặc độ dài tăng để cập nhật ước lượng tốc độ đến.
  if (prevTextRef.current !== text) {
    const now = performance.now();
    if (!text.startsWith(prevTextRef.current)) {
      streamSeqRef.current += 1;
      const resetVal = reduced
        ? isStreaming
          ? completedParagraphEnd(text)
          : text.length
        : isStreaming || (streamCached && text.length > 0)
          ? 0
          : text.length;
      cursorRef.current = resetVal;
      if (cursor !== resetVal) {
        setCursor(resetVal);
      }
      modeRef.current = streamCached && text.length > 0 ? "cache" : isStreaming ? "streaming" : "idle";
      phaseStartRef.current = streamCached && text.length > 0 ? now : null;
      flushFromRef.current = resetVal;
      samplesRef.current = text.length > 0 ? [{ t: now, len: text.length }] : [];
      emaRateRef.current = null;
      firstDataAtRef.current = text.length > 0 ? now : null;
      startedRef.current = !isStreaming || text.length >= START_MIN_CHARS;
      fracCharsRef.current = 0;
    } else if (text.length > prevTextRef.current.length) {
      if (prevTextRef.current === "" && streamCached && text.length > 0 && cursorRef.current === 0) {
        modeRef.current = "cache";
        phaseStartRef.current = now;
      }
      if (firstDataAtRef.current === null) {
        firstDataAtRef.current = now;
      }
      if (text.length >= START_MIN_CHARS) {
        startedRef.current = true;
      }
      const samples = samplesRef.current;
      const lastSample = samples[samples.length - 1];
      if (!lastSample || text.length > lastSample.len) {
        samples.push({ t: now, len: text.length });
        while (samples.length > 2 && samples[1].t < now - ARRIVAL_WINDOW_MS) {
          samples.shift();
        }
        if (samples.length >= 2) {
          const spanSec = Math.max(0.016, (now - samples[0].t) / 1000);
          const windowRate = (samples[samples.length - 1].len - samples[0].len) / spanSec;
          emaRateRef.current =
            emaRateRef.current === null
              ? windowRate
              : EMA_ALPHA * windowRate + (1 - EMA_ALPHA) * emaRateRef.current;
        }
      }
    }
    prevTextRef.current = text;
  }

  // Phân biệt gói cache đến nguyên khối (~560ms) với stream vừa done (xả <= 280ms).
  if (isStreaming) {
    if (modeRef.current !== "streaming") {
      modeRef.current = "streaming";
      phaseStartRef.current = null;
      if (text.length > 0 && firstDataAtRef.current === null) {
        firstDataAtRef.current = performance.now();
      }
      startedRef.current = text.length >= START_MIN_CHARS;
    }
  } else if (cursorRef.current === 0 && streamCached && text.length > 0) {
    if (modeRef.current !== "cache") {
      modeRef.current = "cache";
      phaseStartRef.current = performance.now();
    }
  } else if (prevStreamingRef.current && cursorRef.current < text.length) {
    modeRef.current = "flush";
    phaseStartRef.current = performance.now();
    flushFromRef.current = cursorRef.current;
    startedRef.current = true;
  } else if (modeRef.current === "idle" && cursorRef.current !== text.length && !reduced) {
    cursorRef.current = text.length;
    if (cursor !== text.length) {
      setCursor(text.length);
    }
  } else if (cursorRef.current >= text.length) {
    modeRef.current = "idle";
  }
  prevStreamingRef.current = isStreaming;

  const modeKey = `${modeRef.current}:${streamSeqRef.current}`;
  const wantLoop =
    !reduced &&
    (isStreaming || modeRef.current === "flush" || modeRef.current === "cache");

  useEffect(() => {
    if (reduced) {
      const target = isStreamingRef.current ? completedParagraphEnd(textRef.current) : textRef.current.length;
      if (cursorRef.current !== target) {
        commitCursor(target);
      }
      return undefined;
    }

    if (!wantLoop) {
      if (!isStreamingRef.current && modeRef.current === "idle" && cursorRef.current !== textRef.current.length) {
        commitCursor(textRef.current.length);
      }
      return undefined;
    }

    let frameId = 0;
    let lastFrameAt = performance.now();

    const tick = (now: number) => {
      const dtMs = Math.max(8, now - lastFrameAt);
      lastFrameAt = now;
      const curText = textRef.current;
      const streamingNow = isStreamingRef.current;
      const cur = cursorRef.current;

      if (reducedRef.current) {
        return;
      }

      if (cur >= curText.length) {
        fracCharsRef.current = 0;
        if (!streamingNow) {
          modeRef.current = "idle";
          return;
        }
        frameId = requestAnimationFrame(tick);
        return;
      }

      let nextCursor = cur;

      if (!streamingNow && modeRef.current === "cache") {
        const start = phaseStartRef.current ?? now;
        phaseStartRef.current = start;
        const progress = Math.min(1, (now - start) / CACHE_REVEAL_MS);
        const rawTarget = Math.round(curText.length * progress);
        nextCursor =
          progress >= 1
            ? curText.length
            : snapToWordBoundary(curText, Math.max(cur + CHARS_PER_FRAME_MIN, rawTarget), cur, true);
      } else if (!streamingNow && modeRef.current === "flush") {
        const start = phaseStartRef.current ?? now;
        phaseStartRef.current = start;
        const progress = Math.min(1, (now - start) / DONE_FLUSH_MAX_MS);
        const rawTarget = Math.round(flushFromRef.current + (curText.length - flushFromRef.current) * progress);
        nextCursor =
          progress >= 1 ? curText.length : snapToWordBoundary(curText, Math.max(cur + 1, rawTarget), cur, true);
      } else {
        // Chế độ streaming: chờ >= 12 ký tự hoặc >= 150ms từ gói đầu rồi mới nhả đều.
        if (!startedRef.current) {
          const waited = firstDataAtRef.current !== null ? now - firstDataAtRef.current : 0;
          if (curText.length >= START_MIN_CHARS || waited >= START_WAIT_MS) {
            startedRef.current = true;
          } else {
            frameId = requestAnimationFrame(tick);
            return;
          }
        }

        const fallbackRate = clamp(curText.length * 3, 40, 300);
        const arrivalRate = emaRateRef.current ?? fallbackRate;
        const backlog = curText.length - cur;
        const targetBacklog = Math.max(MIN_TARGET_BACKLOG, arrivalRate * TARGET_LAG_SECONDS);
        const revealRate = clamp(
          arrivalRate + (backlog - targetBacklog) / CATCHUP_HORIZON_SECONDS,
          MIN_REVEAL_CPS,
          MAX_REVEAL_CPS
        );

        const dtSec = Math.min(0.1, dtMs / 1000);
        fracCharsRef.current += revealRate * dtSec;
        const wholeChars = Math.floor(fracCharsRef.current);

        if (wholeChars >= 1) {
          const targetIdx = cur + wholeChars;
          if (revealRate < WORD_SNAP_THRESHOLD_CPS) {
            nextCursor = stepByCharacterSafe(curText, targetIdx, cur);
          } else {
            nextCursor = snapToWordBoundary(curText, targetIdx, cur, true);
          }
          fracCharsRef.current = Math.max(0, fracCharsRef.current - (nextCursor - cur));
        }
      }

      if (nextCursor > cur) {
        commitCursor(nextCursor);
      }

      if (nextCursor < curText.length || streamingNow) {
        frameId = requestAnimationFrame(tick);
      } else {
        modeRef.current = "idle";
      }
    };

    frameId = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(frameId);
  }, [wantLoop, reduced, modeKey, commitCursor]);

  const effectiveCursor = reduced
    ? isStreaming
      ? completedParagraphEnd(text)
      : text.length
    : Math.min(cursor, text.length);

  return {
    revealedText: text.slice(0, effectiveCursor),
    isRevealing: effectiveCursor < text.length,
    reduced,
  };
}
