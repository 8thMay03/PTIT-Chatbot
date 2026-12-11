import { act } from "react";
import { createRoot, type Root } from "react-dom/client";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { ApiError } from "@/api/errors";
import type { RetrievalTestResult } from "@/api/types";

const mockRetrieval = { test: vi.fn() };
const mockGroups = { list: vi.fn() };

vi.mock("@/api/admin", () => ({ retrieval: mockRetrieval, groups: mockGroups }));

const { RetrievalTestTab } = await import("./RetrievalTestTab");

(globalThis as typeof globalThis & { IS_REACT_ACT_ENVIRONMENT?: boolean }).IS_REACT_ACT_ENVIRONMENT = true;

const THRESHOLDS = {
  min_bm25_norm_score: 0.25,
  min_bm25_folded_norm_score: null,
  min_vector_score: 0.37,
  min_rerank_score: null,
};

function result(overrides: Partial<RetrievalTestResult> = {}): RetrievalTestResult {
  return {
    query: "học phí",
    strong_context: true,
    retrieval_debug: {
      rewritten_query: "học phí một tín chỉ",
      retrieval_queries: ["học phí một tín chỉ"],
      selected_chunks: [
        {
          rank: 1,
          document_id: "d1",
          source_name: "Quy định học phí",
          section_path: "Điều 3",
          evidence_text: "Học phí một tín chỉ là 650.000 đồng.",
          vector_score: 0.61,
          bm25_norm_score: 0.8,
        },
      ],
      confidence: {
        reason: "passed",
        signals: { bm25_norm: 0.8, bm25_folded_norm: null, vector: 0.61, rerank: null },
        thresholds: THRESHOLDS,
      },
      guardrail: { allowed: true },
    },
    ...overrides,
  };
}

function setValue(el: HTMLTextAreaElement, value: string) {
  act(() => {
    Object.getOwnPropertyDescriptor(HTMLTextAreaElement.prototype, "value")!.set!.call(el, value);
    el.dispatchEvent(new Event("input", { bubbles: true }));
  });
}

describe("RetrievalTestTab", () => {
  let container: HTMLDivElement;
  let root: Root;

  const run = async () => {
    const button = [...container.querySelectorAll("button")].find((b) => b.textContent?.includes("Chạy thử"))!;
    await act(async () => {
      button.click();
    });
  };

  beforeEach(async () => {
    vi.clearAllMocks();
    window.history.replaceState(null, "", "/admin/config/test");
    mockGroups.list.mockResolvedValue([
      { id: "g1", name: "Học phí", department: "Phòng Tài chính", contact: null, is_default: true, is_enabled: true },
    ]);
    container = document.createElement("div");
    document.body.appendChild(container);
    root = createRoot(container);
    await act(async () => {
      root.render(<RetrievalTestTab />);
    });
    await vi.waitFor(() => expect(mockGroups.list).toHaveBeenCalled());
    setValue(container.querySelector("textarea")!, "học phí");
  });

  afterEach(() => {
    act(() => root.unmount());
    container.remove();
    window.history.replaceState(null, "", "/");
  });

  it("chạy thành công hiện Sẽ trả lời, bảng tín hiệu có ngưỡng, câu viết lại và đoạn được chọn", async () => {
    mockRetrieval.test.mockResolvedValue(result());

    await run();

    await vi.waitFor(() => expect(container.querySelector('[data-verdict="answer"]')?.textContent).toBe("Sẽ trả lời"));
    expect(mockRetrieval.test).toHaveBeenCalledWith("học phí", undefined, expect.any(AbortSignal));
    expect(container.textContent).toContain("Mọi tín hiệu đang dùng đều đạt ngưỡng");
    const bm25Row = container.querySelector('[data-signal="bm25_norm"]')!;
    expect(bm25Row.textContent).toContain("0.80");
    expect(bm25Row.textContent).toContain("0.25");
    expect(bm25Row.textContent).toContain("đạt");
    expect(container.querySelector('[data-signal="rerank"]')!.textContent).toContain("không áp dụng");
    expect(container.textContent).toContain("học phí một tín chỉ");
    expect(container.textContent).toContain("Quy định học phí");
    expect(container.textContent).toContain("Học phí một tín chỉ là 650.000 đồng.");

    const link = container.querySelector<HTMLAnchorElement>('a[href="/admin/documents/d1"]')!;
    act(() => link.click());
    expect(window.location.pathname).toBe("/admin/documents/d1");
  });

  it("strong_context=false kèm below_vector hiện Sẽ từ chối và câu lý do", async () => {
    mockRetrieval.test.mockResolvedValue(
      result({
        strong_context: false,
        retrieval_debug: {
          ...result().retrieval_debug,
          confidence: {
            reason: "below_vector",
            signals: { bm25_norm: 0.9, bm25_folded_norm: null, vector: 0.2, rerank: null },
            thresholds: THRESHOLDS,
          },
        },
      })
    );

    await run();

    await vi.waitFor(() => expect(container.querySelector('[data-verdict="refuse"]')?.textContent).toBe("Sẽ từ chối"));
    expect(container.textContent).toContain("Độ tương đồng ngữ nghĩa của đoạn tốt nhất thấp hơn ngưỡng");
    expect(container.querySelector('[data-signal="vector"]')!.textContent).toContain("không đạt");
  });

  it("guardrail chặn hiện bước bị chặn và lý do, không có bảng tín hiệu", async () => {
    mockRetrieval.test.mockResolvedValue({
      query: "thời tiết hôm nay",
      strong_context: false,
      retrieval_debug: { guardrail: { allowed: false, reason: "out_of_scope" }, selected_chunks: [] },
    });

    await run();

    await vi.waitFor(() => expect(container.textContent).toContain("Bị chặn ở bước kiểm tra phạm vi/chèn lệnh: out_of_scope"));
    expect(container.querySelector("table")).toBeNull();
  });

  it("lỗi 503 hiện nguyên văn thông điệp của backend", async () => {
    mockRetrieval.test.mockRejectedValue(
      new ApiError({ status: 503, detail: "Mô hình nhúng chưa sẵn sàng: thiếu khóa API." })
    );

    await run();

    const alert = await vi.waitFor(() => {
      const el = container.querySelector('[role="alert"]');
      expect(el).not.toBeNull();
      return el!;
    });
    expect(alert.textContent).toContain("Mô hình nhúng chưa sẵn sàng: thiếu khóa API.");
    expect(alert.textContent).not.toContain("quá tải");
  });

  it("chọn một nhóm thì gửi dataset_ids của nhóm đó", async () => {
    mockRetrieval.test.mockResolvedValue(result());
    const trigger = container.querySelector<HTMLButtonElement>('button[aria-label="Nhóm tri thức"]')!;
    await act(async () => {
      trigger.focus();
      trigger.dispatchEvent(new KeyboardEvent("keydown", { key: "ArrowDown", bubbles: true }));
    });
    const option = await vi.waitFor(() => {
      const found = [...document.body.querySelectorAll<HTMLElement>('[role="option"]')].find(
        (el) => el.textContent?.trim() === "Học phí"
      );
      expect(found).toBeTruthy();
      return found!;
    });
    await act(async () => {
      option.click();
    });

    await run();

    await vi.waitFor(() => expect(mockRetrieval.test).toHaveBeenCalled());
    expect(mockRetrieval.test).toHaveBeenCalledWith("học phí", ["g1"], expect.any(AbortSignal));
  });
});
