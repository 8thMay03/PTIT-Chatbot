import { act } from "react";
import { createRoot, type Root } from "react-dom/client";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { ApiError } from "@/api/errors";
import type { ConversationDetail, StreamEvent } from "@/api/types";
import type { Turn } from "./useChat";

const mockStreamChat = vi.fn<(...args: unknown[]) => AsyncGenerator<StreamEvent>>();
const mockConvGet = vi.fn<(id: string) => Promise<ConversationDetail>>();

vi.mock("@/api/student", () => ({
  streamChat: (...args: unknown[]) => mockStreamChat(...args),
  conversations: {
    get: (id: string) => mockConvGet(id),
  },
}));

const { useChat } = await import("./useChat");

function Harness({
  onUnauthorized,
  onOffline,
  onState,
}: {
  onUnauthorized: () => void;
  onOffline: () => void;
  onState: (turns: Turn[], api: ChatApi) => void;
}) {
  const chat = useChat({
    onConversationStarted: vi.fn(),
    onUnauthorized,
    onOffline,
  });
  onState(chat.turns, { ask: chat.ask, open: chat.open, stop: chat.stop, reset: chat.reset });
  return null;
}

interface ChatApi {
  ask: (q: string) => void;
  open: (id: string) => Promise<void>;
  stop: () => void;
  reset: () => void;
}

/** Stream giữ nguyên sau chữ đầu tiên tới khi bị hủy bằng signal, như kết nối thật. */
function hangingStream(): (...args: unknown[]) => AsyncGenerator<StreamEvent> {
  return async function* (...args: unknown[]) {
    const signal = args[2] as AbortSignal;
    yield { type: "start", conversation_id: "c1" };
    yield { type: "delta", content: "Học phí là " };
    await new Promise<never>((_resolve, reject) => {
      signal.addEventListener("abort", () => reject(new DOMException("aborted", "AbortError")));
    });
  };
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
      yield* [] as StreamEvent[];
      throw new ApiError({ status: 401, detail: "Vui lòng đăng nhập." });
    });

    const onUnauthorized = vi.fn();
    const onOffline = vi.fn();
    let api!: ChatApi;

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

  it("stop() khi đang stream chuyển lượt sang stopped, giữ phần chữ đã hiện", async () => {
    mockStreamChat.mockImplementation(hangingStream());
    let turns: Turn[] = [];
    let api!: ChatApi;
    act(() => {
      root.render(<Harness onUnauthorized={vi.fn()} onOffline={vi.fn()} onState={(t, a) => ((turns = t), (api = a))} />);
    });

    await act(async () => {
      api.ask("Học phí?");
      await Promise.resolve();
    });
    await vi.waitFor(() => expect(turns[0]?.answer).toBe("Học phí là "));

    await act(async () => {
      api.stop();
      await Promise.resolve();
    });

    await vi.waitFor(() => expect(turns[0].phase).toBe("stopped"));
    expect(turns[0]).toMatchObject({ answer: "Học phí là ", sources: [], related: [], error: null });
  });

  it("reset() khi đang stream hủy lượt mà không tạo phase stopped", async () => {
    mockStreamChat.mockImplementation(hangingStream());
    let turns: Turn[] = [];
    let api!: ChatApi;
    act(() => {
      root.render(<Harness onUnauthorized={vi.fn()} onOffline={vi.fn()} onState={(t, a) => ((turns = t), (api = a))} />);
    });

    await act(async () => {
      api.ask("Học phí?");
      await Promise.resolve();
    });
    await vi.waitFor(() => expect(turns[0]?.answer).toBe("Học phí là "));

    await act(async () => {
      api.reset();
      await Promise.resolve();
    });

    expect(turns).toHaveLength(0);
    expect(turns.some((turn) => turn.phase === "stopped")).toBe(false);
  });
});

describe("useChat câu hỏi liên quan chạy thử sau done", () => {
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

  const done: StreamEvent = {
    type: "done",
    answer: "Thu theo tín chỉ [1].",
    sources: [],
    conversation_id: "c1",
    answer_status: "answered",
    related_questions: [],
    related_pending: true,
    from_cache: false,
    message_id: "m1",
  };

  function render(onTurns: (turns: Turn[]) => void): ChatApi {
    let api!: ChatApi;
    act(() => {
      root.render(<Harness onUnauthorized={vi.fn()} onOffline={vi.fn()} onState={(t, a) => (onTurns(t), (api = a))} />);
    });
    return api;
  }

  it("done có related_pending thì chờ, event related thay bằng câu đã đạt", async () => {
    let release!: () => void;
    const gate = new Promise<void>((resolve) => (release = resolve));
    mockStreamChat.mockImplementation(async function* () {
      yield { type: "start", conversation_id: "c1" };
      yield { type: "delta", content: "Thu theo tín chỉ [1]." };
      yield done;
      await gate;
      yield { type: "related", questions: ["Học phí đóng khi nào?"] };
    });
    let turns: Turn[] = [];
    const api = render((t) => (turns = t));

    await act(async () => {
      api.ask("Học phí?");
      await Promise.resolve();
    });
    await vi.waitFor(() => expect(turns[0]?.phase).toBe("done"));
    expect(turns[0]).toMatchObject({ relatedPending: true, related: [] });

    await act(async () => {
      release();
      await Promise.resolve();
    });
    await vi.waitFor(() => expect(turns[0].related).toEqual(["Học phí đóng khi nào?"]));
    expect(turns[0].relatedPending).toBe(false);
  });

  it("stream đóng mà không có event related thì bỏ trạng thái chờ", async () => {
    mockStreamChat.mockImplementation(async function* () {
      yield { type: "start", conversation_id: "c1" };
      yield done;
    });
    let turns: Turn[] = [];
    const api = render((t) => (turns = t));

    await act(async () => {
      api.ask("Học phí?");
      await Promise.resolve();
    });
    await vi.waitFor(() => expect(turns[0]?.phase).toBe("done"));
    await vi.waitFor(() => expect(turns[0].relatedPending).toBe(false));
    expect(turns[0].related).toEqual([]);
  });
});
