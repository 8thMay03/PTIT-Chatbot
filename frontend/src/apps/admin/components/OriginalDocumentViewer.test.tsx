import { act } from "react";
import { createRoot, type Root } from "react-dom/client";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

const mockDocuments = {
  fileUrl: (docId: string) => `/api/documents/${docId}/file?inline=true`,
  downloadUrl: (docId: string) => `/api/documents/${docId}/file`,
};

vi.mock("@/api/admin", () => ({ documents: mockDocuments }));

const { OriginalDocumentViewer } = await import("./OriginalDocumentViewer");

(globalThis as typeof globalThis & { IS_REACT_ACT_ENVIRONMENT?: boolean }).IS_REACT_ACT_ENVIRONMENT = true;

function mockFetch(body: BodyInit | null, init: { ok?: boolean; status?: number } = {}) {
  const response = new Response(body, {
    status: init.status ?? 200,
    headers: { "content-type": "application/octet-stream" },
  });
  const fn = vi.fn().mockResolvedValue(response);
  vi.stubGlobal("fetch", fn);
  return fn;
}

describe("OriginalDocumentViewer", () => {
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
    vi.unstubAllGlobals();
  });

  it("PDF nhúng bằng iframe (trình duyệt hiển thị được)", async () => {
    mockFetch(null);
    await act(async () => {
      root.render(<OriginalDocumentViewer documentId="d1" fileName="quy-che.pdf" />);
    });

    const frame = await vi.waitFor(() => {
      const el = container.querySelector("iframe");
      expect(el).not.toBeNull();
      return el!;
    });
    expect(frame.getAttribute("src")).toBe("/api/documents/d1/file?inline=true");
  });

  it("DOCX không dùng iframe (trình duyệt sẽ tải tệp về) mà render thành trang", async () => {
    mockFetch(new Uint8Array([0x50, 0x4b]).buffer);

    await act(async () => {
      root.render(<OriginalDocumentViewer documentId="d1" fileName="quy-dinh.docx" />);
    });

    // Không có iframe nào trỏ tới URL tệp: đây chính là lỗi "nhấn Kiểm tra lại tải tài liệu về".
    await vi.waitFor(() => expect(container.querySelector('[data-testid="original-loading"]')).toBeNull());
    expect(container.querySelector("iframe")).toBeNull();
    expect(fetch).toHaveBeenCalledWith("/api/documents/d1/file?inline=true", expect.anything());
  });

  it("MD/TXT hiện văn bản thô, không nhúng iframe", async () => {
    mockFetch("Điều 1. Phạm vi áp dụng");

    await act(async () => {
      root.render(<OriginalDocumentViewer documentId="d1" fileName="ghi-chu.md" />);
    });

    const pre = await vi.waitFor(() => {
      const el = container.querySelector("pre");
      expect(el).not.toBeNull();
      return el!;
    });
    expect(pre.textContent).toContain("Điều 1. Phạm vi áp dụng");
    expect(container.querySelector("iframe")).toBeNull();
  });

  it("tệp nguồn mất (404) hiện lỗi kèm nút tải xuống", async () => {
    mockFetch(JSON.stringify({ detail: "File nguồn không còn trên đĩa." }), { ok: false, status: 404 });

    await act(async () => {
      root.render(<OriginalDocumentViewer documentId="d1" fileName="mat.pdf" />);
    });

    await vi.waitFor(() => expect(container.textContent).toContain("Không mở được bản gốc"));
    expect(container.textContent).toContain("Tệp nguồn không còn trên máy chủ.");
    expect(container.querySelector('a[href="/api/documents/d1/file"]')).not.toBeNull();
  });
});
