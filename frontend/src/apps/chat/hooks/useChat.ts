import { useCallback, useRef, useState } from "react";
import { errorMessage, errorStatus, isNetworkError } from "@/api/errors";
import { conversations, streamChat } from "@/api/student";
import type { Rating } from "@/api/types";
import { appendStep, turnsFromMessages, type Turn } from "@/apps/chat/lib/chatTurns";

export type { StepLog, Turn, TurnPhase } from "@/apps/chat/lib/chatTurns";

let counter = 0;
const nextKey = () => `t${Date.now()}-${counter++}`;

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
  const stoppedRef = useRef(false);
  const busy = turns.some((turn) => turn.phase === "loading" || turn.phase === "streaming");

  const patch = useCallback((key: string, change: Partial<Turn> | ((turn: Turn) => Partial<Turn>)) => {
    setTurns((all) =>
      all.map((turn) => (turn.key === key ? { ...turn, ...(typeof change === "function" ? change(turn) : change) } : turn))
    );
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
            patch(key, { related: event.questions ?? [], relatedPending: false });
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
              relatedPending: Boolean(event.related_pending),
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
        // Stream đóng mà chưa có event `related`: không câu hỏi liên quan nào, bỏ ô giữ chỗ.
        patch(key, (turn) => (turn.relatedPending ? { relatedPending: false } : {}));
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
        if (controller.signal.aborted) {
          // Chỉ nút Dừng đánh dấu "đã dừng"; reset/mở hội thoại khác hủy lặng lẽ.
          if (stoppedRef.current) {
            stoppedRef.current = false;
            patch(key, (turn) => ({
              phase: "stopped",
              sources: [],
              related: [],
              relatedPending: false,
              steps: turn.steps.map((s) => ({ ...s, status: "done" as const })),
            }));
          }
          return;
        }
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
          relatedPending: false,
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

  const stop = useCallback(() => {
    if (!abortRef.current) return;
    stoppedRef.current = true;
    abortRef.current.abort();
  }, []);

  const reset = useCallback(() => {
    stoppedRef.current = false;
    abortRef.current?.abort();
    setConversationId(null);
    setTurns([]);
    setTitle(null);
    setStartedAt(null);
  }, []);

  const open = useCallback(
    async (id: string) => {
      stoppedRef.current = false;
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

  return { conversationId, turns, title, startedAt, busy, ask, stop, retry, reset, open, setRating, setTitle };
}
