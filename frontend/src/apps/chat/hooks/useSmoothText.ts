import { useCallback, useEffect, useRef, useState } from "react";
import { useReducedMotion } from "motion/react";
import {
  advanceVisibleWordStep,
  completedParagraphEnd,
  computeDrainRate,
  computeRevealRate,
  recordArrivalSample,
  type ArrivalSample,
} from "@/apps/chat/lib/smoothText";

const START_MIN_CHARS = 12;
const START_WAIT_MS = 150;
const MIN_STEP_CHARS = 5;
const MAX_STEP_WAIT_MS = 105;

function commonPrefixLength(a: string, b: string): number {
  const limit = Math.min(a.length, b.length);
  let i = 0;
  while (i < limit && a.charCodeAt(i) === b.charCodeAt(i)) {
    i += 1;
  }
  return i;
}

type RevealMode = "idle" | "streaming" | "drain";

export interface UseSmoothTextOptions {
  text: string;
  isStreaming: boolean;
  /** Bật riêng cho câu trả lời vừa lấy từ cache hoặc câu hỏi gợi ý trong lượt hiện tại. */
  streamCached?: boolean;
  /** Chốt ngay phần văn bản hiện có (khi người dùng bấm Dừng hoặc gặp lỗi). */
  immediate?: boolean;
  reducedMotion?: boolean;
}

export interface SmoothTextResult {
  revealedText: string;
  isRevealing: boolean;
  reduced: boolean;
}

export function useSmoothText({
  text,
  isStreaming,
  streamCached = false,
  immediate = false,
  reducedMotion,
}: UseSmoothTextOptions): SmoothTextResult {
  const prefersReduced = useReducedMotion();
  const reduced = reducedMotion ?? Boolean(prefersReduced);

  const initialCursor = immediate
    ? text.length
    : reduced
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
  const immediateRef = useRef(immediate);
  const reducedRef = useRef(reduced);

  const prevTextRef = useRef(text);
  const prevStreamingRef = useRef(isStreaming);
  const streamSeqRef = useRef(0);
  const modeRef = useRef<RevealMode>(
    immediate || reduced ? "idle" : isStreaming ? "streaming" : streamCached && text.length > 0 ? "drain" : "idle"
  );
  const drainRateRef = useRef<number>(computeDrainRate(text.length));

  const samplesRef = useRef<ArrivalSample[]>(text.length > 0 ? [{ t: performance.now(), len: text.length }] : []);
  const emaRateRef = useRef<number | null>(null);
  const firstDataAtRef = useRef<number | null>(text.length > 0 ? performance.now() : null);
  const startedRef = useRef<boolean>(!isStreaming || text.length >= START_MIN_CHARS);
  const fracCharsRef = useRef<number>(0);

  textRef.current = text;
  isStreamingRef.current = isStreaming;
  immediateRef.current = immediate;
  reducedRef.current = reduced;

  const commitCursor = useCallback((next: number) => {
    cursorRef.current = next;
    setCursor(next);
  }, []);

  if (prevTextRef.current !== text) {
    const now = performance.now();
    if (!text.startsWith(prevTextRef.current)) {
      const shared = commonPrefixLength(prevTextRef.current, text);
      const minShared = Math.min(12, prevTextRef.current.trim().length, text.trim().length);
      const isNormalizedSameAnswer =
        !immediate &&
        !reduced &&
        (prevStreamingRef.current || modeRef.current === "drain") &&
        minShared > 0 &&
        (shared >= minShared ||
          prevTextRef.current.trimStart().startsWith(text.trimStart().slice(0, minShared)));

      if (isNormalizedSameAnswer) {
        const kept = Math.min(cursorRef.current, text.length);
        cursorRef.current = kept;
        if (cursor !== kept) {
          setCursor(kept);
        }
        if (!isStreaming && kept < text.length) {
          modeRef.current = "drain";
          drainRateRef.current = computeDrainRate(text.length - kept);
          startedRef.current = true;
        }
      } else {
        streamSeqRef.current += 1;
        const resetVal = immediate
          ? text.length
          : reduced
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
        modeRef.current =
          immediate || reduced
            ? "idle"
            : isStreaming
              ? "streaming"
              : streamCached && text.length > 0
                ? "drain"
                : "idle";
        drainRateRef.current = computeDrainRate(text.length);
        samplesRef.current = text.length > 0 ? [{ t: now, len: text.length }] : [];
        emaRateRef.current = null;
        firstDataAtRef.current = text.length > 0 ? now : null;
        startedRef.current = !isStreaming || text.length >= START_MIN_CHARS;
        fracCharsRef.current = 0;
      }
    } else if (text.length > prevTextRef.current.length) {
      if (!immediate && !reduced && prevTextRef.current === "" && streamCached && text.length > 0 && cursorRef.current === 0) {
        modeRef.current = "drain";
        drainRateRef.current = computeDrainRate(text.length);
        startedRef.current = true;
      }
      if (firstDataAtRef.current === null) firstDataAtRef.current = now;
      if (text.length >= START_MIN_CHARS) startedRef.current = true;
      emaRateRef.current = recordArrivalSample(samplesRef.current, now, text.length, emaRateRef.current);
    }
    prevTextRef.current = text;
  }

  if (immediate) {
    modeRef.current = "idle";
    fracCharsRef.current = 0;
    if (cursorRef.current !== text.length) {
      cursorRef.current = text.length;
      if (cursor !== text.length) {
        setCursor(text.length);
      }
    }
  } else if (isStreaming) {
    if (modeRef.current !== "streaming") {
      modeRef.current = "streaming";
      if (text.length > 0 && firstDataAtRef.current === null) {
        firstDataAtRef.current = performance.now();
      }
      startedRef.current = text.length >= START_MIN_CHARS;
    }
  } else if (prevStreamingRef.current && cursorRef.current < text.length) {
    modeRef.current = "drain";
    drainRateRef.current = computeDrainRate(text.length - cursorRef.current);
    startedRef.current = true;
  } else if (cursorRef.current === 0 && streamCached && text.length > 0) {
    if (modeRef.current !== "drain") {
      modeRef.current = "drain";
      drainRateRef.current = computeDrainRate(text.length);
      startedRef.current = true;
    }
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
  const wantLoop = !reduced && !immediate && (isStreaming || modeRef.current === "drain");

  useEffect(() => {
    if (immediate) {
      if (cursorRef.current !== textRef.current.length) {
        commitCursor(textRef.current.length);
      }
      return undefined;
    }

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
    let lastEmitAt = lastFrameAt;

    const tick = (now: number) => {
      const dtMs = Math.max(0, Math.min(100, now - lastFrameAt));
      lastFrameAt = now;
      const curText = textRef.current;
      const streamingNow = isStreamingRef.current;
      const cur = cursorRef.current;

      if (reducedRef.current || immediateRef.current) return;

      if (cur >= curText.length) {
        fracCharsRef.current = 0;
        lastEmitAt = now;
        if (!streamingNow) {
          modeRef.current = "idle";
          return;
        }
        frameId = requestAnimationFrame(tick);
        return;
      }

      if (streamingNow && !startedRef.current) {
        const waited = firstDataAtRef.current !== null ? now - firstDataAtRef.current : 0;
        if (curText.length >= START_MIN_CHARS || waited >= START_WAIT_MS) {
          startedRef.current = true;
          lastEmitAt = now;
        } else {
          frameId = requestAnimationFrame(tick);
          return;
        }
      }

      const rate =
        !streamingNow && modeRef.current === "drain"
          ? drainRateRef.current
          : computeRevealRate(curText.length, cur, emaRateRef.current);
      const dtSec = dtMs / 1000;
      fracCharsRef.current += rate * dtSec;

      let nextCursor = cur;
      const budgetChars = Math.floor(fracCharsRef.current);
      const readyForEnd = !streamingNow && cur + budgetChars >= curText.length;
      const readyBySize = fracCharsRef.current >= MIN_STEP_CHARS;
      const readyByTime = fracCharsRef.current >= 1 && now - lastEmitAt >= MAX_STEP_WAIT_MS;

      if (readyForEnd || readyBySize || readyByTime) {
        if (readyForEnd) {
          nextCursor = curText.length;
          fracCharsRef.current = 0;
        } else {
          const step = advanceVisibleWordStep(curText, cur, Math.max(1, budgetChars));
          nextCursor = step.next;
          fracCharsRef.current = Math.max(-24, fracCharsRef.current - step.visibleChars);
        }
        lastEmitAt = now;
      }

      if (nextCursor > cur) commitCursor(nextCursor);

      if (nextCursor < curText.length || streamingNow) {
        frameId = requestAnimationFrame(tick);
      } else {
        modeRef.current = "idle";
      }
    };

    frameId = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(frameId);
  }, [wantLoop, reduced, immediate, modeKey, commitCursor]);

  const effectiveCursor = immediate
    ? text.length
    : reduced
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
