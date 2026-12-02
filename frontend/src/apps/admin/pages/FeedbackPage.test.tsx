import { act } from "react";
import { createRoot, type Root } from "react-dom/client";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

const mockAdminFeedback = {
  list: vi.fn(),
};

vi.mock("@/api/admin", () => ({
  adminFeedback: mockAdminFeedback,
  groups: { list: vi.fn(() => Promise.resolve([])) },
}));

const { audienceText } = await import("@/apps/admin/lib/format");
const { FeedbackPage } = await import("./FeedbackPage");

(globalThis as typeof globalThis & { IS_REACT_ACT_ENVIRONMENT?: boolean }).IS_REACT_ACT_ENVIRONMENT = true;

describe("FeedbackPage & audienceText", () => {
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

  it("audienceText hiển thị tên ngành chuẩn và giữ nguyên mã lạ", () => {
    expect(audienceText([{ cohort: "D24", major: "CN" }], true)).toBe("D24 · Công nghệ thông tin");
    expect(audienceText([{ cohort: "D24", major: "VT" }], true)).toBe("D24 · VT");
    expect(audienceText([{ cohort: "D24", major: "CN" }], false)).toBe("D24");
  });

  it("FeedbackPage hiển thị tên ngành cho sinh viên và giữ fallback khi mã lạ", async () => {
    mockAdminFeedback.list.mockResolvedValue({
      total: 2,
      items: [
        {
          message_id: "m1",
          conversation_id: "c1",
          question: "Học phí thế nào?",
          answer: "Theo tín chỉ.",
          answer_status: "answered",
          from_cache: false,
          rating: "not_helpful",
          comment: "Thiếu bảng",
          student_code: "B24DCCN001",
          cohort: "D24",
          major: "CN",
          sources: [],
          created_at: new Date().toISOString(),
        },
        {
          message_id: "m2",
          conversation_id: "c2",
          question: "Môn VT?",
          answer: "Chưa rõ.",
          answer_status: "answered",
          from_cache: false,
          rating: "not_helpful",
          comment: null,
          student_code: "B22DCVT001",
          cohort: "D22",
          major: "VT",
          sources: [],
          created_at: new Date().toISOString(),
        },
      ],
    });

    await act(async () => {
      root.render(<FeedbackPage />);
    });

    await vi.waitFor(() => expect(container.querySelector(".fb-detail")).not.toBeNull());
    expect(container.querySelector(".fb-detail")?.textContent).toContain("khóa D24, ngành Công nghệ thông tin");

    const rows = container.querySelectorAll<HTMLButtonElement>(".fb-row");
    await act(async () => {
      rows[1].click();
    });
    expect(container.querySelector(".fb-detail")?.textContent).toContain("khóa D22, ngành VT");

    const uploadBtn = [...container.querySelectorAll("button")].find((b) => b.textContent?.includes("Tải lên tài liệu bổ sung"))!;
    expect(uploadBtn).toBeTruthy();
    await act(async () => {
      uploadBtn.click();
    });
    expect(window.location.pathname).toBe("/admin/documents/new");
  });
});
