import { act } from "react";
import { createRoot, type Root } from "react-dom/client";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { ApiError } from "../api/errors";
import type { ConversationDetail, StreamEvent } from "../api/types";
import type { Turn } from "./useChat";

const mockStreamChat = vi.fn<(...args: unknown[]) => AsyncGenerator<StreamEvent>>();
const mockConvGet = vi.fn<(id: string) => Promise<ConversationDetail>>();

vi.mock("../api/student", () => ({
  streamChat: (...args: unknown[]) => mockStreamChat(...args),
  conversations: {
    get: (id: string) => mockConvGet(id),
  },
}));

const { useChat } = await import("./useChat");

(globalThis as typeof globalThis & { IS_REACT_ACT_ENVIRONMENT?: boolean }).IS_REACT_ACT_ENVIRONMENT = true;

function Harness({
  onUnauthorized,
  onOffline,
  onState,
}: {
  onUnauthorized: () => void;
  onOffline: () => void;
  onState: (turns: Turn[], api: { ask: (q: string) => void; open: (id: string) => Promise<void> }) => void;
}) {
  const chat = useChat({
    onConversationStarted: vi.fn(),
    onUnauthorized,
    onOffline,
  });
  onState(chat.turns, { ask: chat.ask, open: chat.open });
  return null;
}

describe("useChat B3 & B6", () => {
  let container: HTMLDivElement;
  let root: Root;

  beforeEach(() => {
    vi.clearAllMocks();
    container = document.createElement("div");
    document.body.appendChild(container);
    root = createRoot(container);
  });

  afterEach(() => {
    act(() => root.unmount());
    container.remove();
  });

  it("B3: 401 từ /chat/stream gọi onUnauthorized mà không báo mất mạng", async () => {
    mockStreamChat.mockImplementation(async function* () {
      throw new ApiError({ status: 401, detail: "Vui lòng đăng nhập." });
    });

    const onUnauthorized = vi.fn();
    const onOffline = vi.fn();
    let api!: { ask: (q: string) => void; open: (id: string) => Promise<void> };

    act(() => {
      root.render(<Harness onUnauthorized={onUnauthorized} onOffline={onOffline} onState={(_t, a) => (api = a)} />);
    });

    await act(async () => {
      api.ask("Học phí?");
      await Promise.resolve();
    });

    await vi.waitFor(() => expect(onUnauthorized).toHaveBeenCalledTimes(1));
    expect(onOffline).not.toHaveBeenCalled();
  });

  it("B6: event error trước delta giữ answer rỗng; error sau delta giữ phần chữ đã stream", async () => {
    mockStreamChat.mockImplementationOnce(async function* () {
      yield { type: "start", conversation_id: "c1" };
      yield { type: "error", message: "Mô hình bị gián đoạn", request_id: "req1" };
    });

    let turns: Turn[] = [];
    let api!: { ask: (q: string) => void; open: (id: string) => Promise<void> };
    act(() => {
      root.render(<Harness onUnauthorized={vi.fn()} onOffline={vi.fn()} onState={(t, a) => ((turns = t), (api = a))} />);
    });

    await act(async () => {
      api.ask("Câu hỏi 1");
      await Promise.resolve();
    });

    await vi.waitFor(() => expect(turns[0]?.phase).toBe("error"));
    expect(turns[0].answer).toBe("");
    expect(turns[0].error).toBe("llm");

    mockStreamChat.mockImplementationOnce(async function* () {
      yield { type: "start", conversation_id: "c1" };
      yield { type: "delta", content: "Học phí là " };
      yield { type: "error", message: "Mô hình bị gián đoạn", request_id: "req2" };
    });

    await act(async () => {
      api.ask("Câu hỏi 2");
      await Promise.resolve();
    });

    await vi.waitFor(() => expect(turns[1]?.phase).toBe("error"));
    expect(turns[1].answer).toBe("Học phí là ");
    expect(turns[1].error).toBe("llm");
  });

  it("B6: tải lại lịch sử có answer_status=error phục hồi đúng thẻ lỗi hoặc chữ dở", async () => {
    mockConvGet.mockResolvedValue({
      id: "c-hist",
      title: "Lịch sử lỗi",
      message_count: 4,
      created_at: "2026-12-01T00:00:00Z",
      updated_at: "2026-12-01T00:00:03Z",
      messages: [
        {
          id: "u1",
          role: "user",
          content: "Hỏi 1?",
          answer_status: null,
          from_cache: false,
          related_questions: [],
          sources: [],
          steps: [],
          rating: null,
          error: null,
          created_at: "2026-12-01T00:00:00Z",
        },
        {
          id: "a1",
          role: "assistant",
          content: "",
          answer_status: "error",
          from_cache: false,
          related_questions: [],
          sources: [],
          steps: [],
          rating: null,
          error: { type: "llm_stream", request_id: "req1" },
          created_at: "2026-12-01T00:00:01Z",
        },
        {
          id: "u2",
          role: "user",
          content: "Hỏi 2?",
          answer_status: null,
          from_cache: false,
          related_questions: [],
          sources: [],
          steps: [],
          rating: null,
          error: null,
          created_at: "2026-12-01T00:00:02Z",
        },
        {
          id: "a2",
          role: "assistant",
          content: "Phần đã lưu trước khi đứt",
          answer_status: "error",
          from_cache: false,
          related_questions: [],
          sources: [],
          steps: [],
          rating: null,
          error: { type: "llm_stream", request_id: "req2" },
          created_at: "2026-12-01T00:00:03Z",
        },
      ],
    });

    let turns: Turn[] = [];
    let api!: { ask: (q: string) => void; open: (id: string) => Promise<void> };
    act(() => {
      root.render(<Harness onUnauthorized={vi.fn()} onOffline={vi.fn()} onState={(t, a) => ((turns = t), (api = a))} />);
    });

    await act(async () => {
      await api.open("c-hist");
    });

    expect(turns).toHaveLength(2);
    expect(turns[0]).toMatchObject({ phase: "error", error: "llm", answer: "" });
    expect(turns[1]).toMatchObject({ phase: "error", error: "llm", answer: "Phần đã lưu trước khi đứt" });
  });
});
