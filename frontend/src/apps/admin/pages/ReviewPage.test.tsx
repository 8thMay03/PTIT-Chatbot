import { act } from "react";
import { createRoot, type Root } from "react-dom/client";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { ApiError } from "@/api/errors";

const mockDocuments = {
  metadata: vi.fn(),
  markdown: vi.fn(),
  saveMarkdown: vi.fn(),
  chunk: vi.fn(),
  fileUrl: (id: string) => `/api/documents/${id}/file?inline=true`,
  downloadUrl: (id: string) => `/api/documents/${id}/file`,
};

vi.mock("@/api/admin", () => ({
  documents: mockDocuments,
}));

const { ReviewPage } = await import("./ReviewPage");

(globalThis as typeof globalThis & { IS_REACT_ACT_ENVIRONMENT?: boolean }).IS_REACT_ACT_ENVIRONMENT = true;

function changeTextarea(textarea: HTMLTextAreaElement, value: string) {
  act(() => {
    const setter = Object.getOwnPropertyDescriptor(HTMLTextAreaElement.prototype, "value")!.set!;
    setter.call(textarea, value);
    textarea.dispatchEvent(new Event("input", { bubbles: true }));
  });
}

describe("ReviewPage", () => {
  let container: HTMLDivElement;
  let root: Root;

  beforeEach(() => {
    vi.clearAllMocks();
    window.history.replaceState(null, "", "/admin/documents/doc1/review");
    mockDocuments.metadata.mockResolvedValue({
      id: "doc1",
      group_id: "g1",
      title: "Sổ tay D21",
      file_name: "so-tay-d21.pdf",
      source: null,
      is_official: true,
      is_scanned: false,
      issued_date: "2026-09-01",
      expiry_date: null,
      version: 1,
      supersedes_id: null,
      superseded_by_id: null,
      status: "needs_review",
      audiences: [],
    });
    mockDocuments.markdown.mockResolvedValue({
      document_id: "doc1",
      text: "Nội dung gốc",
      content_hash: "h1",
      status: "needs_review",
    });
    container = document.createElement("div");
    document.body.appendChild(container);
    root = createRoot(container);
  });

  afterEach(() => {
    act(() => root.unmount());
    container.remove();
    window.history.replaceState(null, "", "/");
  });

  it("hiện spinner, banner chờ và khóa textarea khi đang chia đoạn; lỗi 503 hiện banner đỏ + nút Thử lại", async () => {
    let rejectChunk!: (err: unknown) => void;
    mockDocuments.chunk
      .mockImplementationOnce(
        () =>
          new Promise((_resolve, reject) => {
            rejectChunk = reject;
          })
      )
      .mockResolvedValueOnce({ id: "doc1", status: "active" });
    mockDocuments.saveMarkdown.mockResolvedValue({
      document_id: "doc1",
      text: "Nội dung đã sửa",
      content_hash: "h2",
      status: "needs_review",
    });

    await act(async () => {
      root.render(<ReviewPage id="doc1" />);
    });
    const textarea = await vi.waitFor(() => {
      const el = container.querySelector<HTMLTextAreaElement>("#review-text")!;
      expect(el.value).toBe("Nội dung gốc");
      return el;
    });

    changeTextarea(textarea, "Nội dung đã sửa");
    const confirmBtn = [...container.querySelectorAll("button")].find((b) => b.textContent?.includes("Xác nhận nội dung"))!;

    await act(async () => {
      confirmBtn.click();
      await Promise.resolve();
    });

    expect(confirmBtn.textContent).toContain("Đang chia đoạn và lập chỉ mục…");
    expect(confirmBtn.disabled).toBe(true);
    expect(confirmBtn.querySelector("svg.animate-spin")).toBeTruthy();
    expect(container.querySelector('[role="status"]')?.textContent).toContain("Có thể mất vài phút với tài liệu dài. Đừng đóng trang.");
    expect(textarea.disabled).toBe(true);

    await act(async () => {
      rejectChunk(
        new ApiError({
          status: 503,
          detail: "Mô hình nhúng chưa sẵn sàng: Mô hình nhúng trả vector 1024 chiều nhưng VECTOR_DIM=1536.",
        })
      );
    });

    const errBanner = await vi.waitFor(() => {
      const el = container.querySelector('[role="alert"]');
      expect(el).not.toBeNull();
      return el!;
    });
    expect(errBanner.textContent).toContain(
      "Mô hình nhúng chưa sẵn sàng: Mô hình nhúng trả vector 1024 chiều nhưng VECTOR_DIM=1536."
    );
    expect(errBanner.textContent).toContain("Tài liệu đã được lưu ở trạng thái Chờ kiểm tra. Có thể thử lại sau khi khắc phục.");
    expect(errBanner.textContent).not.toContain("quá tải");
    expect(errBanner.textContent).not.toContain("hết thời gian chờ");
    expect(confirmBtn.textContent?.trim()).toBe("Thử lại");
    expect(textarea.disabled).toBe(false);

    // Thử lại lần 2 không gửi hash cũ và chuyển trang khi thành công.
    await act(async () => {
      confirmBtn.click();
    });
    await vi.waitFor(() => expect(window.location.pathname).toBe("/admin/documents/doc1"));
    expect(mockDocuments.saveMarkdown).toHaveBeenCalledTimes(1);
    expect(mockDocuments.chunk).toHaveBeenCalledTimes(2);
  });

  it("bản scan hiện nhắc đây là kết quả OCR cần soát", async () => {
    mockDocuments.metadata.mockResolvedValue({
      id: "doc1",
      group_id: "g1",
      title: "Bản scan",
      file_name: "scan.pdf",
      source: null,
      is_official: true,
      is_scanned: true,
      issued_date: "2026-09-01",
      expiry_date: null,
      version: 1,
      supersedes_id: null,
      superseded_by_id: null,
      status: "needs_review",
      audiences: [],
    });

    await act(async () => {
      root.render(<ReviewPage id="doc1" />);
    });

    await vi.waitFor(() =>
      expect(container.textContent).toContain("do OCR sinh ra và có thể sai chữ")
    );
  });

  it("văn bản thường không có nhắc OCR", async () => {
    await act(async () => {
      root.render(<ReviewPage id="doc1" />);
    });
    await vi.waitFor(() => expect(container.querySelector<HTMLTextAreaElement>("#review-text")!.value).toBe("Nội dung gốc"));

    expect(container.textContent).not.toContain("do OCR sinh ra");
  });

  it("F4: bản thay xác nhận nội dung chỉ gọi chunk, việc thay bản cũ nằm trong giao dịch chia đoạn", async () => {
    mockDocuments.metadata.mockResolvedValue({
      id: "doc1",
      group_id: "g1",
      title: "Sổ tay D21 (bản mới)",
      file_name: "so-tay-d21-v2.pdf",
      source: null,
      is_official: true,
      is_scanned: true,
      issued_date: "2026-09-01",
      expiry_date: null,
      version: 2,
      supersedes_id: "doc0",
      superseded_by_id: null,
      status: "needs_review",
      audiences: [],
    });
    mockDocuments.chunk.mockResolvedValue({ id: "doc1", status: "active" });

    await act(async () => {
      root.render(<ReviewPage id="doc1" />);
    });
    await vi.waitFor(() => expect(container.querySelector<HTMLTextAreaElement>("#review-text")!.value).toBe("Nội dung gốc"));

    const confirmBtn = [...container.querySelectorAll("button")].find((b) => b.textContent?.includes("Xác nhận nội dung"))!;
    await act(async () => {
      confirmBtn.click();
    });

    await vi.waitFor(() => expect(window.location.pathname).toBe("/admin/documents/doc1"));
    expect(mockDocuments.saveMarkdown).not.toHaveBeenCalled();
    expect(mockDocuments.chunk).toHaveBeenCalledTimes(1);
  });
});
