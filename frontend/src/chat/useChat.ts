import { useCallback, useRef, useState } from "react";
import { errorMessage, errorStatus, isNetworkError } from "../api/http";
import { conversations, streamChat } from "../api/student";
import type { AnswerStatus, ConversationMessage, Rating, Source } from "../api/types";

export type TurnPhase = "loading" | "streaming" | "done" | "error";
// llm: UC02 8a; server: máy chủ trả lỗi; network: mất kết nối (mục 2.3.4).
export type TurnError = "llm" | "server" | "network";

export interface StepLog {
  step: string;
  status: "start" | "done";
  label: string;
  emphasis?: string;
  count?: number;
}

export interface Turn {
  key: string;
  question: string;
  answer: string;
  phase: TurnPhase;
  answerStatus: AnswerStatus | null;
  sources: Source[];
  steps: StepLog[];
  retrievedCount: number;
  streamCached: boolean;
  related: string[];
  messageId: string | null;
  rating: Rating | null;
  error: TurnError | null;
  errorDetail: string;
  layoutId?: string;
}

let counter = 0;
const nextKey = () => `t${Date.now()}-${counter++}`;

function parseStepEvent(
  raw: Record<string, unknown>,
  question: string
): { item: StepLog | null; retrievedCount?: number } {
  const step = typeof raw.step === "string" ? raw.step : "";
  const status = raw.status === "start" ? "start" : "done";
  const detail = (raw.detail && typeof raw.detail === "object" ? raw.detail : {}) as Record<string, unknown>;

  if (step === "query_rewrite") {
    const query =
      (typeof detail.rewritten_query === "string" && detail.rewritten_query.trim()) ||
      (typeof detail.corrected_query === "string" && detail.corrected_query.trim()) ||
      question;
    return {
      item: { step, status: "done", label: "Đã hiểu câu hỏi:", emphasis: query },
    };
  }
  if (step === "retrieve") {
    const count = Number(detail.candidate_count ?? 0);
    const docs = Array.isArray(detail.sources) ? detail.sources.length : 0;
    const label =
      docs > 0
        ? `Tìm thấy ${count} đoạn trong ${docs} văn bản`
        : `Tìm thấy ${count} đoạn liên quan`;
    return {
      item: { step, status: "done", label, count },
      retrievedCount: count,
    };
  }
  if (step === "rerank") {
    const count = Number(detail.selected_count ?? 0);
    if (!detail.enabled || !count) return { item: null, retrievedCount: count || undefined };
    return {
      item: { step, status: "done", label: `Chọn ${count} đoạn phù hợp nhất`, count },
      retrievedCount: count,
    };
  }
  if (step === "generate") {
    return {
      item: { step, status, label: "Đang viết câu trả lời…" },
    };
  }
  if (step === "cache" && detail.hit) {
    return {
      item: { step, status: "done", label: "Tìm thấy câu trả lời từ bộ nhớ đệm" },
    };
  }
  return { item: null };
}

function appendStep(
  prevSteps: StepLog[],
  prevCount: number,
  raw: Record<string, unknown>,
  question: string
): { steps: StepLog[]; retrievedCount: number } {
  const parsed = parseStepEvent(raw, question);
  const retrievedCount = parsed.retrievedCount ?? prevCount;
  if (!parsed.item) return { steps: prevSteps, retrievedCount };

  const next = prevSteps.filter((s) => s.step !== parsed.item!.step);
  // Đánh dấu các bước trước đó đã xong khi có bước mới xuất hiện.
  const settled = next.map((s) => (s.status === "start" ? { ...s, status: "done" as const } : s));
  settled.push(parsed.item);
  return { steps: settled, retrievedCount };
}

function turnsFromMessages(messages: ConversationMessage[]): Turn[] {
  const turns: Turn[] = [];
  let pending: Turn | null = null;
  for (const message of messages) {
    if (message.role === "user") {
      if (pending) turns.push(pending);
      pending = {
        key: message.id,
        question: message.content,
        answer: "",
        phase: "error",
        answerStatus: null,
        sources: [],
        steps: [],
        retrievedCount: 0,
        streamCached: false,
        related: [],
        messageId: null,
        rating: null,
        error: "server",
        errorDetail: "",
      };
    } else if (pending) {
      const failed = message.answer_status === "error" || !!message.error;
      let steps: StepLog[] = [];
      let retrievedCount = 0;
      for (const raw of message.steps ?? []) {
        const res = appendStep(steps, retrievedCount, raw, pending.question);
        steps = res.steps;
        retrievedCount = res.retrievedCount;
      }
      pending = {
        ...pending,
        answer: message.content ?? "",
        phase: failed ? "error" : "done",
        answerStatus: message.answer_status,
        sources: failed && !message.content?.trim() ? [] : message.sources ?? [],
        steps: steps.map((s) => ({ ...s, status: "done" as const })),
        retrievedCount: retrievedCount || (message.sources ?? []).length,
        streamCached: false,
        related: failed ? [] : message.related_questions ?? [],
        messageId: message.id,
        rating: message.rating,
        error: failed ? "llm" : null,
      };
      turns.push(pending);
      pending = null;
    }
  }
  if (pending) turns.push(pending);
  return turns;
}

interface Options {
  onConversationStarted: (id: string) => void;
  onUnauthorized: () => void;
  onOffline: () => void;
}

export function useChat({ onConversationStarted, onUnauthorized, onOffline }: Options) {
  const [conversationId, setConversationId] = useState<string | null>(null);
  const [turns, setTurns] = useState<Turn[]>([]);
  const [title, setTitle] = useState<string | null>(null);
  const [startedAt, setStartedAt] = useState<string | null>(null);
  const abortRef = useRef<AbortController | null>(null);
  const busy = turns.some((turn) => turn.phase === "loading" || turn.phase === "streaming");

  const patch = useCallback((key: string, change: Partial<Turn> | ((turn: Turn) => Partial<Turn>)) => {
    setTurns((all) => all.map((turn) => (turn.key === key ? { ...turn, ...(typeof change === "function" ? change(turn) : change) } : turn)));
  }, []);

  const run = useCallback(
    async (key: string, question: string, convId: string | null) => {
      const controller = new AbortController();
      abortRef.current = controller;
      try {
        for await (const event of streamChat(question, convId, controller.signal)) {
          if (event.type === "start") {
            setConversationId(event.conversation_id);
            onConversationStarted(event.conversation_id);
          } else if (event.type === "step") {
            patch(key, (turn) => appendStep(turn.steps, turn.retrievedCount, event, turn.question));
          } else if (event.type === "delta") {
            patch(key, (turn) => ({
              phase: "streaming",
              answer: turn.answer + (event.content ?? ""),
              steps: turn.steps.map((s) => (s.status === "start" ? { ...s, status: "done" as const } : s)),
            }));
          } else if (event.type === "replace") {
            // UC02 9a: câu trả lời đã hiện không có trích dẫn hợp lệ thì được thay.
            patch(key, { answer: event.content, answerStatus: event.answer_status, sources: [] });
          } else if (event.type === "related") {
            patch(key, { related: event.questions ?? [] });
          } else if (event.type === "done") {
            patch(key, (turn) => ({
              phase: "done",
              answer: event.answer,
              sources: event.sources ?? [],
              steps: turn.steps.map((s) => ({ ...s, status: "done" as const })),
              retrievedCount: turn.retrievedCount || (event.sources ?? []).length,
              streamCached: Boolean(event.from_cache),
              answerStatus: event.answer_status,
              related: event.related_questions ?? [],
              messageId: event.message_id,
            }));
            onConversationStarted(event.conversation_id);
          } else if (event.type === "error") {
            // B6: lỗi trước chữ đầu → thẻ lỗi M8; lỗi sau khi đã có chữ → giữ chữ dở + thẻ gián đoạn.
            patch(key, (turn) => ({
              phase: "error",
              error: "llm",
              answer: turn.answer,
              sources: turn.answer.trim() ? turn.sources : [],
              related: [],
              errorDetail: "",
            }));
          }
        }
        patch(key, (turn) =>
          turn.phase === "done" || turn.phase === "error"
            ? {}
            : {
                phase: "error",
                error: "llm",
                answer: turn.answer,
                sources: turn.answer.trim() ? turn.sources : [],
                related: [],
              }
        );
      } catch (err) {
        if (controller.signal.aborted) return;
        if (errorStatus(err) === 401) {
          onUnauthorized();
          return;
        }
        const offline = isNetworkError(err);
        if (offline) onOffline();
        const status = errorStatus(err);
        patch(key, (turn) => ({
          phase: "error",
          error: offline ? "network" : status >= 500 || status === 0 ? "server" : "llm",
          answer: turn.answer,
          sources: turn.answer.trim() ? turn.sources : [],
          related: [],
          errorDetail: status >= 500 || offline ? "" : errorMessage(err),
        }));
      } finally {
        if (abortRef.current === controller) abortRef.current = null;
      }
    },
    [onConversationStarted, onOffline, onUnauthorized, patch]
  );

  const ask = useCallback(
    (question: string, askOptions?: { layoutId?: string }) => {
      const text = question.trim();
      if (!text || busy) return;
      const key = nextKey();
      setTurns((all) => [
        ...all,
        {
          key,
          question: text,
          answer: "",
          phase: "loading",
          answerStatus: null,
          sources: [],
          steps: [],
          retrievedCount: 0,
          streamCached: false,
          related: [],
          messageId: null,
          rating: null,
          error: null,
          errorDetail: "",
          layoutId: askOptions?.layoutId,
        },
      ]);
      void run(key, text, conversationId);
    },
    [busy, conversationId, run]
  );

  const retry = useCallback(
    (key: string) => {
      const turn = turns.find((item) => item.key === key);
      if (!turn || busy) return;
      patch(key, {
        phase: "loading",
        error: null,
        errorDetail: "",
        answer: "",
        sources: [],
        steps: [],
        retrievedCount: 0,
        streamCached: false,
        related: [],
      });
      void run(key, turn.question, conversationId);
    },
    [busy, conversationId, patch, run, turns]
  );

  const reset = useCallback(() => {
    abortRef.current?.abort();
    setConversationId(null);
    setTurns([]);
    setTitle(null);
    setStartedAt(null);
  }, []);

  const open = useCallback(
    async (id: string) => {
      abortRef.current?.abort();
      try {
        const detail = await conversations.get(id);
        setConversationId(detail.id);
        setTitle(detail.title);
        setStartedAt(detail.created_at);
        setTurns(turnsFromMessages(detail.messages));
      } catch (err) {
        if (errorStatus(err) === 401) onUnauthorized();
        else if (isNetworkError(err)) onOffline();
      }
    },
    [onOffline, onUnauthorized]
  );

  const setRating = useCallback((key: string, rating: Rating) => patch(key, { rating }), [patch]);

  return { conversationId, turns, title, startedAt, busy, ask, retry, reset, open, setRating, setTitle };
}
