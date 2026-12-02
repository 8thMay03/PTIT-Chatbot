import { useCallback, useEffect, useRef, useState } from "react";
import { useReducedMotion } from "motion/react";
import {
  completedParagraphEnd,
  computeRevealRate,
  recordArrivalSample,
  snapToWordBoundary,
  stepByCharacterSafe,
  type ArrivalSample,
} from "@/apps/chat/lib/smoothText";

const CHARS_PER_FRAME_MIN = 2;
const DONE_FLUSH_MAX_MS = 250;
const CACHE_REVEAL_MS = 560;
const START_MIN_CHARS = 12;
const START_WAIT_MS = 150;
const WORD_SNAP_THRESHOLD_CPS = 120;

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
      if (firstDataAtRef.current === null) firstDataAtRef.current = now;
      if (text.length >= START_MIN_CHARS) startedRef.current = true;
      emaRateRef.current = recordArrivalSample(samplesRef.current, now, text.length, emaRateRef.current);
    }
    prevTextRef.current = text;
  }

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

      if (reducedRef.current) return;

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
        if (!startedRef.current) {
          const waited = firstDataAtRef.current !== null ? now - firstDataAtRef.current : 0;
          if (curText.length >= START_MIN_CHARS || waited >= START_WAIT_MS) {
            startedRef.current = true;
          } else {
            frameId = requestAnimationFrame(tick);
            return;
          }
        }

        const revealRate = computeRevealRate(curText.length, cur, emaRateRef.current);
        const dtSec = Math.min(0.1, dtMs / 1000);
        fracCharsRef.current += revealRate * dtSec;
        const wholeChars = Math.floor(fracCharsRef.current);

        if (wholeChars >= 1) {
          const targetIdx = cur + wholeChars;
          nextCursor =
            revealRate < WORD_SNAP_THRESHOLD_CPS
              ? stepByCharacterSafe(curText, targetIdx, cur)
              : snapToWordBoundary(curText, targetIdx, cur, true);
          fracCharsRef.current = Math.max(0, fracCharsRef.current - (nextCursor - cur));
        }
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
