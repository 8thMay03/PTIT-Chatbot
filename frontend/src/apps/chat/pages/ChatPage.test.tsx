import { act } from "react";
import { createRoot, type Root } from "react-dom/client";
import { MotionGlobalConfig } from "motion/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import type { ConversationItem, StudentProfile } from "@/api/types";
import type { Turn } from "@/apps/chat/hooks/useChat";

const mockNotifySuccess = vi.fn();
const mockNotifyError = vi.fn();
const mockNotifyInfo = vi.fn();
const mockNotifyDismiss = vi.fn();
const mockConvRemove = vi.fn();
const mockConvList = vi.fn();
const mockConvGet = vi.fn();
const mockConvRename = vi.fn();
const mockSuggestionsPopular = vi.fn();
const mockStreamChat = vi.fn();

vi.mock("@/lib/notify", () => ({
  notify: {
    success: mockNotifySuccess,
    error: mockNotifyError,
    info: mockNotifyInfo,
    dismiss: mockNotifyDismiss,
    loading: vi.fn(),
    promise: vi.fn(),
  },
}));

vi.mock("@/apps/chat/hooks/useServerHealth", () => ({ useServerHealth: () => "ok" }));

vi.mock("@/api/student", () => ({
  auth: { logout: vi.fn().mockResolvedValue({}) },
  conversations: {
    list: mockConvList,
    get: mockConvGet,
    rename: mockConvRename,
    remove: mockConvRemove,
  },
  suggestions: {
    popular: mockSuggestionsPopular,
    countAsk: vi.fn().mockResolvedValue(undefined),
  },
  streamChat: (...args: unknown[]) => mockStreamChat(...args),
  feedback: {
    submit: vi.fn().mockResolvedValue({ id: "f1", message_id: "m1", rating: "not_helpful", comment: null }),
  },
  sources: {
    get: vi.fn(),
    fileUrl: (id: string) => `/api/sources/${id}/file`,
  },
}));

const { AnswerCard } = await import("@/apps/chat/components/AnswerCard");
const { Composer } = await import("@/apps/chat/components/Composer");
const { HistoryPanel } = await import("@/apps/chat/components/HistoryPanel");
const { isLastWeek } = await import("@/apps/chat/lib/format");
const { ChatPage } = await import("./ChatPage");

(globalThis as typeof globalThis & { IS_REACT_ACT_ENVIRONMENT?: boolean }).IS_REACT_ACT_ENVIRONMENT = true;

function makeTurn(overrides: Partial<Turn> = {}): Turn {
  return {
    key: "t1",
    question: "Câu hỏi",
    answer: "",
    phase: "done",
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
    ...overrides,
  };
}

const STUDENT: StudentProfile = {
  id: "u1",
  student_code: "B24DCCN001",
  full_name: "Sinh viên Test",
  email: null,
  role: "student",
  auth_source: "password",
  cohort: "D24",
  major: "CNTT",
};

describe("C7 & C8 trạng thái trả lời, góp ý và lịch sử hội thoại", () => {
  let container: HTMLDivElement;
  let root: Root;

  beforeEach(() => {
    vi.clearAllMocks();
    vi.useFakeTimers();
    mockConvList.mockResolvedValue({ total: 0, conversations: [] });
    mockSuggestionsPopular.mockResolvedValue([]);
    mockConvRemove.mockResolvedValue({});
    Object.defineProperty(window, "matchMedia", {
      configurable: true,
      writable: true,
      value: vi.fn().mockImplementation((query: string) => ({
        matches: query.includes("1024px"),
        media: query,
        addEventListener: vi.fn(),
        removeEventListener: vi.fn(),
        addListener: vi.fn(),
        removeListener: vi.fn(),
      })),
    });
    container = document.createElement("div");
    document.body.appendChild(container);
    root = createRoot(container);
  });

  afterEach(() => {
    act(() => {
      root.unmount();
    });
    container.remove();
    vi.useRealTimers();
  });

  it("AnswerCard phân biệt 3 trạng thái từ chối/thiếu căn cứ kèm phòng ban và lỗi Thử lại", () => {
    const onRetry = vi.fn();

    act(() => {
      root.render(
        <div>
          <AnswerCard
            turn={makeTurn({
              answerStatus: "out_of_scope",
              answer: "Mình không tra cứu được dữ liệu cá nhân như điểm thi hay công nợ.",
            })}
            onCite={vi.fn()}
            onRate={vi.fn()}
            onRetry={onRetry}
          />
          <AnswerCard
            turn={makeTurn({
              key: "t2",
              answerStatus: "no_context",
              answer:
                "Chưa tìm thấy thông tin này trong tài liệu. Bạn vui lòng liên hệ Phòng Tài chính – Kế toán (024 3756 2186) để được hỗ trợ.",
            })}
            onCite={vi.fn()}
            onRate={vi.fn()}
            onRetry={onRetry}
          />
          <AnswerCard
            turn={makeTurn({
              key: "t3",
              phase: "error",
              error: "llm",
              errorDetail: "",
            })}
            latest={true}
            onCite={vi.fn()}
            onRate={vi.fn()}
            onRetry={onRetry}
          />
        </div>
      );
    });

    expect(container.textContent).toContain("Mình không tra cứu được dữ liệu cá nhân");
    expect(container.textContent).toContain("Chưa đủ căn cứ để trả lời");
    expect(container.textContent).toContain("Phòng Tài chính – Kế toán");
    expect(container.textContent).toContain("024 3756 2186");
    expect(container.textContent).toContain("Chưa tạo được câu trả lời");

    const retryBtn = Array.from(container.querySelectorAll("button")).find((b) =>
      b.textContent?.includes("Thử lại")
    );
    expect(retryBtn).toBeTruthy();
    act(() => {
      retryBtn?.click();
    });
    expect(onRetry).toHaveBeenCalledTimes(1);
  });

  it("HistoryPanel phân nhóm Hôm nay và 7 ngày trước", () => {
    const now = new Date();
    const yesterday = new Date(now.getTime() - 2 * 24 * 60 * 60 * 1000).toISOString();
    expect(isLastWeek(yesterday, now)).toBe(true);

    const items: ConversationItem[] = [
      { id: "c1", title: "Học phí hôm nay", message_count: 2, created_at: now.toISOString(), updated_at: now.toISOString() },
      { id: "c2", title: "Vé tháng 2 ngày trước", message_count: 2, created_at: yesterday, updated_at: yesterday },
    ];

    act(() => {
      root.render(
        <HistoryPanel
          user={STUDENT}
          items={items}
          activeId="c1"
          variant="side"
          onNew={vi.fn()}
          onOpen={vi.fn()}
          onRename={vi.fn()}
          onDelete={vi.fn()}
          onLogout={vi.fn()}
        />
      );
    });

    expect(container.textContent).toContain("Hôm nay");
    expect(container.textContent).toContain("7 ngày trước");
    expect(container.textContent).toContain("Học phí hôm nay");
    expect(container.textContent).toContain("Vé tháng 2 ngày trước");
  });

  it("ChatPage xóa hội thoại hiện toast Hoàn tác và gọi API xóa sau hết thời gian chờ", async () => {
    const now = new Date().toISOString();
    mockConvList.mockResolvedValue({
      total: 1,
      conversations: [{ id: "c1", title: "Hỏi học phí", message_count: 2, created_at: now, updated_at: now }],
    });

    await act(async () => {
      root.render(<ChatPage user={STUDENT} embed={false} onSignedOut={vi.fn()} />);
    });

    const moreBtn = container.querySelector<HTMLButtonElement>('button[aria-label="Thao tác"]')!;
    expect(moreBtn).not.toBeNull();

    await act(async () => {
      moreBtn.dispatchEvent(new KeyboardEvent("keydown", { key: "Enter", bubbles: true }));
    });

    const deleteItem = Array.from(document.body.querySelectorAll('[role="menuitem"]')).find((el) =>
      el.textContent?.includes("Xóa")
    ) as HTMLElement | undefined;
    expect(deleteItem).toBeTruthy();

    await act(async () => {
      deleteItem!.click();
    });
    expect(mockNotifyInfo).toHaveBeenCalledWith(
      "Đã xóa hội thoại",
      "Hỏi học phí",
      expect.objectContaining({
        action: expect.objectContaining({ label: "Hoàn tác" }),
      })
    );
    expect(mockConvRemove).not.toHaveBeenCalled();

    // Bấm Hoàn tác hủy lệnh gọi API xóa
    const undoArg = mockNotifyInfo.mock.calls[0][2] as { action: { onClick: () => void } };
    act(() => {
      undoArg.action.onClick();
      vi.advanceTimersByTime(5000);
    });
    expect(mockConvRemove).not.toHaveBeenCalled();
  });

  it("F5: Composer bỏ qua Enter khi bộ gõ đang ghép chữ (isComposing / keyCode 229)", () => {
    const onSend = vi.fn();
    act(() => {
      root.render(<Composer busy={false} placeholder="Nhập câu hỏi…" onSend={onSend} />);
    });

    const textarea = container.querySelector<HTMLTextAreaElement>("#q")!;
    act(() => {
      const setter = Object.getOwnPropertyDescriptor(HTMLTextAreaElement.prototype, "value")!.set!;
      setter.call(textarea, "Học phí");
      textarea.dispatchEvent(new Event("input", { bubbles: true }));
    });

    act(() => {
      textarea.dispatchEvent(new KeyboardEvent("keydown", { key: "Enter", isComposing: true, bubbles: true }));
    });
    expect(onSend).not.toHaveBeenCalled();

    const ime229 = new KeyboardEvent("keydown", { key: "Enter", bubbles: true });
    Object.defineProperty(ime229, "keyCode", { value: 229 });
    act(() => {
      textarea.dispatchEvent(ime229);
    });
    expect(onSend).not.toHaveBeenCalled();

    act(() => {
      textarea.dispatchEvent(new KeyboardEvent("keydown", { key: "Enter", isComposing: false, bubbles: true }));
    });
    expect(onSend).toHaveBeenCalledWith("Học phí");
  });

  it("F6: xóa A, xóa B, hoàn tác A chỉ chèn lại A theo thứ tự thời gian và không khôi phục B", async () => {
    const prevSkip = MotionGlobalConfig.skipAnimations;
    MotionGlobalConfig.skipAnimations = true;
    try {
      const tA = "2026-12-01T10:00:00Z";
      const tB = "2026-12-01T09:00:00Z";
      const tC = "2026-12-01T08:00:00Z";
      const itemA = { id: "c-a", title: "Hội thoại A", message_count: 2, created_at: tA, updated_at: tA };
      const itemC = { id: "c-c", title: "Hội thoại C", message_count: 2, created_at: tC, updated_at: tC };
      mockConvList
        .mockResolvedValueOnce({
          total: 3,
          conversations: [
            itemA,
            { id: "c-b", title: "Hội thoại B", message_count: 2, created_at: tB, updated_at: tB },
            itemC,
          ],
        })
        .mockResolvedValue({ total: 2, conversations: [itemA, itemC] });

      await act(async () => {
        root.render(<ChatPage user={STUDENT} embed={false} onSignedOut={vi.fn()} />);
      });

      const clickDeleteByTitle = async (title: string) => {
        const rowBtn = Array.from(container.querySelectorAll("aside button")).find((b) => b.textContent?.trim() === title)!;
        const moreBtn = rowBtn.parentElement!.querySelector<HTMLButtonElement>('button[aria-label="Thao tác"]')!;
        await act(async () => {
          moreBtn.dispatchEvent(new KeyboardEvent("keydown", { key: "Enter", bubbles: true }));
        });
        const deleteItem = Array.from(document.body.querySelectorAll('[role="menuitem"]')).find((el) =>
          el.textContent?.includes("Xóa")
        ) as HTMLElement;
        await act(async () => {
          deleteItem.click();
        });
      };

      await clickDeleteByTitle("Hội thoại A");
      await clickDeleteByTitle("Hội thoại B");

      expect(mockNotifyInfo.mock.calls.map((c) => c[1])).toEqual(["Hội thoại A", "Hội thoại B"]);
      expect(container.querySelector("aside")?.textContent).not.toContain("Hội thoại A");
      expect(container.querySelector("aside")?.textContent).not.toContain("Hội thoại B");
      expect(container.querySelector("aside")?.textContent).toContain("Hội thoại C");

      const undoA = mockNotifyInfo.mock.calls[0][2] as { action: { onClick: () => void } };
      await act(async () => {
        undoA.action.onClick();
      });

      const asideText = container.querySelector("aside")!.textContent ?? "";
      expect(asideText).toContain("Hội thoại A");
      expect(asideText).not.toContain("Hội thoại B");
      expect(asideText.indexOf("Hội thoại A")).toBeLessThan(asideText.indexOf("Hội thoại C"));

      // B xóa lỗi cũng chỉ khôi phục B, không ảnh hưởng danh sách hiện tại (vẫn có A và C).
      mockConvRemove.mockRejectedValueOnce(new Error("Lỗi xóa B"));
      await act(async () => {
        vi.advanceTimersByTime(4500);
      });
      await vi.waitFor(() => expect(mockNotifyError).toHaveBeenCalled());
      const afterFailText = container.querySelector("aside")!.textContent ?? "";
      expect(afterFailText).toContain("Hội thoại A");
      expect(afterFailText).toContain("Hội thoại B");
      expect(afterFailText).toContain("Hội thoại C");
      expect(afterFailText.indexOf("Hội thoại A")).toBeLessThan(afterFailText.indexOf("Hội thoại B"));
      expect(afterFailText.indexOf("Hội thoại B")).toBeLessThan(afterFailText.indexOf("Hội thoại C"));
      expect(mockConvRemove).toHaveBeenCalledTimes(1);
      expect(mockConvRemove).toHaveBeenCalledWith("c-b");
    } finally {
      MotionGlobalConfig.skipAnimations = prevSkip;
    }
  });

  it("F7: đổi tên hội thoại lỗi không đổi tiêu đề trên header và danh sách", async () => {
    const now = new Date().toISOString();
    mockConvList.mockResolvedValue({
      total: 1,
      conversations: [{ id: "c1", title: "Tên ban đầu", message_count: 2, created_at: now, updated_at: now }],
    });
    mockConvGet.mockResolvedValue({
      id: "c1",
      title: "Tên ban đầu",
      messages: [
        { id: "m1", role: "user", content: "Hỏi gì?", sources: [], steps: [], created_at: now },
        { id: "m2", role: "assistant", content: "Trả lời.", sources: [], steps: [], answer_status: "answered", created_at: now },
      ],
    });
    mockConvRename.mockRejectedValue(new Error("Lỗi đổi tên"));

    await act(async () => {
      root.render(<ChatPage user={STUDENT} embed={false} onSignedOut={vi.fn()} />);
    });

    const openBtn = Array.from(container.querySelectorAll<HTMLButtonElement>("aside button")).find((b) =>
      b.textContent?.includes("Tên ban đầu")
    )!;
    await act(async () => {
      openBtn.click();
    });
    await vi.waitFor(() => expect(container.querySelector("header")?.textContent).toContain("Tên ban đầu"));

    const moreBtn = container.querySelector<HTMLButtonElement>('button[aria-label="Thao tác"]')!;
    await act(async () => {
      moreBtn.dispatchEvent(new KeyboardEvent("keydown", { key: "Enter", bubbles: true }));
    });
    const renameItem = Array.from(document.body.querySelectorAll('[role="menuitem"]')).find((el) =>
      el.textContent?.includes("Đổi tên")
    ) as HTMLElement;
    await act(async () => {
      renameItem.click();
    });

    const renameInput = container.querySelector<HTMLInputElement>("#rename-c1")!;
    act(() => {
      const setter = Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, "value")!.set!;
      setter.call(renameInput, "Tên mới bị lỗi");
      renameInput.dispatchEvent(new Event("input", { bubbles: true }));
    });
    await act(async () => {
      renameInput.closest("form")!.requestSubmit();
    });

    await vi.waitFor(() => expect(mockNotifyError).toHaveBeenCalled());
    expect(container.querySelector("header")?.textContent).toBe("Tên ban đầu");
    expect(container.querySelector("aside")?.textContent).toContain("Tên ban đầu");
    expect(container.textContent).not.toContain("Tên mới bị lỗi");
  });

  it("thu gọn và mở lại thanh bên lịch sử trên web, nhớ trạng thái", async () => {
    const prevSkip = MotionGlobalConfig.skipAnimations;
    MotionGlobalConfig.skipAnimations = true;
    window.localStorage.removeItem("ptit.chat.sidebar");
    try {
      await act(async () => {
        root.render(<ChatPage user={STUDENT} embed={false} onSignedOut={vi.fn()} />);
      });
      expect(container.querySelector('aside[aria-label="Lịch sử hội thoại"]')).not.toBeNull();

      await act(async () => {
        container.querySelector<HTMLButtonElement>('button[aria-label="Thu gọn thanh bên"]')!.click();
      });
      await act(async () => {
        await vi.runAllTimersAsync();
      });
      expect(container.querySelector('aside[aria-label="Lịch sử hội thoại"]')).toBeNull();
      expect(window.localStorage.getItem("ptit.chat.sidebar")).toBe("closed");

      await act(async () => {
        container.querySelector<HTMLButtonElement>('button[aria-label="Mở thanh bên"]')!.click();
      });
      expect(container.querySelector('aside[aria-label="Lịch sử hội thoại"]')).not.toBeNull();
      expect(window.localStorage.getItem("ptit.chat.sidebar")).toBe("open");
    } finally {
      MotionGlobalConfig.skipAnimations = prevSkip;
      window.localStorage.removeItem("ptit.chat.sidebar");
    }
  });

  it("?q= điền sẵn câu hỏi vào ô nhập, giữ embed=1, không tự gửi", async () => {
    window.history.replaceState(null, "", "/chat?q=h%E1%BB%8Dc%20ph%C3%AD&embed=1");
    try {
      await act(async () => {
        root.render(<ChatPage user={STUDENT} embed={true} onSignedOut={vi.fn()} />);
      });

      expect(container.querySelector<HTMLTextAreaElement>("#q")!.value).toBe("học phí");
      expect(window.location.search).toBe("?embed=1");
      expect(mockStreamChat).not.toHaveBeenCalled();
    } finally {
      window.history.replaceState(null, "", "/");
    }
  });

  it("Ctrl+B thu gọn/mở thanh bên; có link bỏ qua tới vùng nội dung chính", async () => {
    const prevSkip = MotionGlobalConfig.skipAnimations;
    MotionGlobalConfig.skipAnimations = true;
    window.localStorage.removeItem("ptit.chat.sidebar");
    try {
      await act(async () => {
        root.render(<ChatPage user={STUDENT} embed={false} onSignedOut={vi.fn()} />);
      });
      const skip = container.querySelector<HTMLAnchorElement>('a[href="#noi-dung-chinh"]')!;
      expect(skip.textContent).toBe("Tới nội dung chính");
      expect(container.querySelectorAll("#noi-dung-chinh")).toHaveLength(1);

      await act(async () => {
        window.dispatchEvent(new KeyboardEvent("keydown", { key: "b", ctrlKey: true, bubbles: true }));
        await vi.runAllTimersAsync();
      });
      expect(container.querySelector('aside[aria-label="Lịch sử hội thoại"]')).toBeNull();

      await act(async () => {
        window.dispatchEvent(new KeyboardEvent("keydown", { key: "B", ctrlKey: true, bubbles: true }));
      });
      expect(container.querySelector('aside[aria-label="Lịch sử hội thoại"]')).not.toBeNull();
    } finally {
      MotionGlobalConfig.skipAnimations = prevSkip;
      window.localStorage.removeItem("ptit.chat.sidebar");
    }
  });

  it("nút Dừng thay nút Gửi khi đang trả lời, bấm hoặc nhấn Esc gọi onStop", () => {
    const onStop = vi.fn();
    act(() => {
      root.render(<Composer busy placeholder="Hỏi tiếp…" onSend={vi.fn()} onStop={onStop} />);
    });

    expect(container.querySelector('button[aria-label="Gửi"]')).toBeNull();
    const stopBtn = container.querySelector<HTMLButtonElement>('button[aria-label="Dừng"]')!;
    expect(stopBtn.disabled).toBe(false);
    act(() => stopBtn.click());
    expect(onStop).toHaveBeenCalledTimes(1);

    const textarea = container.querySelector<HTMLTextAreaElement>("#q")!;
    act(() => {
      textarea.dispatchEvent(new KeyboardEvent("keydown", { key: "Escape", bubbles: true }));
    });
    expect(onStop).toHaveBeenCalledTimes(2);
  });

  it("AnswerCard đã dừng: không chữ hiện thẻ Đã dừng + Hỏi lại, có chữ giữ phần đã hiện không có đánh giá", () => {
    const onRetry = vi.fn();
    act(() => {
      root.render(
        <div>
          <AnswerCard turn={makeTurn({ phase: "stopped" })} latest onCite={vi.fn()} onRate={vi.fn()} onRetry={onRetry} />
          <AnswerCard
            turn={makeTurn({ key: "t2", phase: "stopped", answer: "Học phí là 650.000", messageId: "m1" })}
            latest
            onCite={vi.fn()}
            onRate={vi.fn()}
            onRetry={vi.fn()}
          />
        </div>
      );
    });

    expect(container.textContent).toContain("Đã dừng");
    expect(container.textContent).toContain("Câu trả lời chưa hoàn tất nên không được lưu.");
    expect(container.textContent).toContain("Học phí là 650.000");
    expect(container.textContent).toContain("chưa được kiểm tra nguồn nên không được lưu vào lịch sử");
    expect(container.querySelector('button[aria-label="Hữu ích"]')).toBeNull();
    const askAgain = Array.from(container.querySelectorAll("button")).find((b) => b.textContent?.includes("Hỏi lại"))!;
    act(() => askAgain.click());
    expect(onRetry).toHaveBeenCalledTimes(1);
  });

  it("AnswerCard có nút Sao chép khi câu trả lời xong và chép nguyên văn", async () => {
    const writeText = vi.fn().mockResolvedValue(undefined);
    Object.defineProperty(navigator, "clipboard", { configurable: true, value: { writeText } });
    Object.defineProperty(window, "isSecureContext", { configurable: true, value: true });
    await act(async () => {
      root.render(
        <AnswerCard
          turn={makeTurn({ answer: "Học phí là **650.000** [1]", answerStatus: "answered" })}
          onCite={vi.fn()}
          onRate={vi.fn()}
          onRetry={vi.fn()}
        />
      );
    });

    const copyBtn = container.querySelector<HTMLButtonElement>('button[aria-label="Sao chép câu trả lời"]')!;
    await act(async () => {
      copyBtn.click();
    });

    expect(writeText).toHaveBeenCalledWith("Học phí là **650.000** [1]");
    expect(copyBtn.querySelector("svg")).not.toBeNull();
  });
});
