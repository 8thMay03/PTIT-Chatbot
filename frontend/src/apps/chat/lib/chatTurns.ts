import type { AnswerStatus, ConversationMessage, Rating, Source } from "@/api/types";

export type TurnPhase = "loading" | "streaming" | "done" | "error" | "stopped";
// llm: UC02 8a; server: máy chủ trả lỗi; network: mất kết nối (mục 2.3.4).
type TurnError = "llm" | "server" | "network";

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
  // Đang chạy thử câu hỏi liên quan sau `done`: hiện ô giữ chỗ tới khi có event `related`.
  relatedPending?: boolean;
  messageId: string | null;
  rating: Rating | null;
  error: TurnError | null;
  errorDetail: string;
  layoutId?: string;
}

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
  if (step === "query_decomposition") {
    // Chỉ hiện khi câu được tách: câu đơn ý cũng phát event để đo nhưng không có gì để kể.
    const subQueries = Array.isArray(detail.sub_queries)
      ? detail.sub_queries.filter((item): item is string => typeof item === "string" && item.trim().length > 0)
      : [];
    if (detail.decomposed !== true || subQueries.length < 2) return { item: null };
    return {
      item: { step, status: "done", label: `Chia thành ${subQueries.length} ý tìm kiếm`, count: subQueries.length },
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
  if (step === "suggestion" && detail.hit) {
    return {
      item: { step, status: "done", label: "Dùng câu trả lời đã kiểm tra trước cho câu hỏi gợi ý" },
    };
  }
  return { item: null };
}

export function appendStep(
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

export function turnsFromMessages(messages: ConversationMessage[]): Turn[] {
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
      const stopped = !failed && message.interrupted === true;
      let steps: StepLog[] = [];
      let retrievedCount = 0;
      for (const raw of message.steps ?? []) {
        const res = appendStep(steps, retrievedCount, raw, pending.question);
        steps = res.steps;
        retrievedCount = res.retrievedCount;
      }
      pending = {
        ...pending,
        answer: stopped ? "" : message.content ?? "",
        phase: failed ? "error" : stopped ? "stopped" : "done",
        answerStatus: message.answer_status,
        sources: stopped || (failed && !message.content?.trim()) ? [] : message.sources ?? [],
        steps: steps.map((s) => ({ ...s, status: "done" as const })),
        retrievedCount: retrievedCount || (message.sources ?? []).length,
        streamCached: false,
        related: failed || stopped ? [] : message.related_questions ?? [],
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
