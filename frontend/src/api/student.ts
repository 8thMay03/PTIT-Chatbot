// API của app sinh viên: CN01 đăng nhập, CN02 hỏi đáp, CN03 nguồn, CN04 gợi ý, CN05 lịch sử, CN06 đánh giá.
import { api, apiStream } from "@/api/http";
import { parseNdjson as parseNdjsonStream } from "@/api/ndjson";
import type {
  ConversationDetail,
  ConversationItem,
  FeedbackResponse,
  MeResponse,
  Rating,
  ShellIdentity,
  SourceDetail,
  StreamEvent,
  StudentSessionResponse,
  SuggestedQuestion,
} from "./types";

export const auth = {
  me: (signal?: AbortSignal) => api<MeResponse>("auth/me", { signal }),
  studentLogin: (student_code: string, password: string) =>
    api<StudentSessionResponse>("auth/student-login", { method: "POST", body: { student_code, password } }),
  shell: (identity: ShellIdentity) => api<StudentSessionResponse>("auth/shell", { method: "POST", body: identity }),
  logout: () => api<unknown>("auth/logout", { method: "POST" }),
};

export const suggestions = {
  popular: (signal?: AbortSignal) => api<SuggestedQuestion[]>("suggested-questions", { query: { limit: 5 }, signal }),
  countAsk: (id: string) => api<void>(`suggested-questions/${encodeURIComponent(id)}/ask`, { method: "POST" }),
};

export const conversations = {
  list: (signal?: AbortSignal) =>
    api<{ total: number; conversations: ConversationItem[] }>("conversations", { query: { limit: 50 }, signal }),
  get: (id: string, signal?: AbortSignal) => api<ConversationDetail>(`conversations/${encodeURIComponent(id)}`, { signal }),
  rename: (id: string, title: string) =>
    api<ConversationItem>(`conversations/${encodeURIComponent(id)}`, { method: "PATCH", body: { title } }),
  remove: (id: string) => api<unknown>(`conversations/${encodeURIComponent(id)}`, { method: "DELETE" }),
};

export const sources = {
  get: (chunkId: string, signal?: AbortSignal) => api<SourceDetail>(`sources/${encodeURIComponent(chunkId)}`, { signal }),
  fileUrl: (chunkId: string) => `${(import.meta.env.VITE_API_BASE_URL ?? "/api").replace(/\/+$/, "")}/sources/${encodeURIComponent(chunkId)}/file`,
};

export const feedback = {
  submit: (messageId: string, rating: Rating, comment?: string) =>
    api<FeedbackResponse>(`messages/${encodeURIComponent(messageId)}/feedback`, {
      method: "POST",
      body: { rating, comment: comment?.trim() || null },
    }),
};

/** Tách NDJSON thành event; dòng hỏng bị bỏ qua. Xuất riêng để test không cần mạng. */
export async function* parseNdjson(body: ReadableStream<Uint8Array>): AsyncGenerator<StreamEvent> {
  yield* parseNdjsonStream<StreamEvent>(body);
}

export async function* streamChat(
  message: string,
  conversationId: string | null,
  signal?: AbortSignal
): AsyncGenerator<StreamEvent> {
  const response = await apiStream("chat/stream", {
    method: "POST",
    body: { message, conversation_id: conversationId },
    signal,
    timeout: 0,
  });
  if (!response.body) throw new Error("Trình duyệt không hỗ trợ hiển thị dần.");
  yield* parseNdjson(response.body);
}
