import { act } from "react";
import { createRoot, type Root } from "react-dom/client";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { ApiError } from "@/api/errors";
import type { DocumentMetadata } from "@/api/types";

const mockDocuments = { store: vi.fn(), parse: vi.fn(), job: vi.fn(), metadata: vi.fn() };
const mockNotify = { success: vi.fn(), error: vi.fn(), info: vi.fn(), loading: vi.fn(), dismiss: vi.fn() };

vi.mock("@/api/admin", () => ({ documents: mockDocuments }));
vi.mock("@/lib/notify", () => ({ notify: mockNotify }));

const { VersionDialog } = await import("./VersionDialog");

(globalThis as typeof globalThis & { IS_REACT_ACT_ENVIRONMENT?: boolean }).IS_REACT_ACT_ENVIRONMENT = true;

const META: DocumentMetadata = {
  id: "doc-v1",
  group_id: "g1",
  title: "Quy chế đào tạo",
  file_name: "quy-che.pdf",
  source: "Phòng Đào tạo",
  is_official: true,
  is_scanned: false,
  is_scanned_source: "auto",
  issued_date: "2025-09-01",
  expiry_date: null,
  version: 1,
  supersedes_id: null,
  superseded_by_id: null,
  status: "active",
  audiences: [],
};

const GROUPS = [{ id: "g1", name: "Đào tạo", department: "Phòng Đào tạo", contact: null, is_default: true, is_enabled: true }];

describe("VersionDialog", () => {
  let container: HTMLDivElement;
  let root: Root;

  beforeEach(async () => {
    vi.clearAllMocks();
    if (typeof globalThis.ResizeObserver === "undefined") {
      globalThis.ResizeObserver = class {
        observe() {}
        unobserve() {}
        disconnect() {}
      };
    }
    window.history.replaceState(null, "", "/admin/groups/g1");
    mockDocuments.parse.mockResolvedValue({ id: "job-1", status: "succeeded" });
    mockDocuments.metadata.mockResolvedValue({ is_scanned: false });
    container = document.createElement("div");
    document.body.appendChild(container);
    root = createRoot(container);
    await act(async () => {
      root.render(<VersionDialog open meta={META} groups={GROUPS} onOpenChange={vi.fn()} />);
    });
  });

  afterEach(() => {
    act(() => root.unmount());
    container.remove();
    window.history.replaceState(null, "", "/");
  });

  async function fillAndSubmit(file: File) {
    const input = document.body.querySelector<HTMLInputElement>('input[type="file"]')!;
    await act(async () => {
      Object.defineProperty(input, "files", { value: [file], configurable: true });
      input.dispatchEvent(new Event("change", { bubbles: true }));
    });
    await act(async () => {
      document.body.querySelector<HTMLButtonElement>('button[aria-label="Ngày ban hành"]')!.click();
    });
    await act(async () => {
      document.body.querySelector<HTMLButtonElement>('[data-slot="calendar"] button[data-day]')!.click();
    });
    await act(async () => {
      document.body.querySelector("form")!.requestSubmit();
    });
  }

  it("tải bản mới trỏ bản cũ, tự trích xuất rồi mở bản mới; không gọi API thay thế riêng", async () => {
    mockDocuments.store.mockResolvedValue({ id: "doc-v2", status: "processing" });
    const file = new File(["pdf"], "quy-che-moi.pdf");

    await fillAndSubmit(file);

    await vi.waitFor(() => expect(window.location.pathname).toBe("/admin/documents/doc-v2"));
    expect(mockDocuments.store).toHaveBeenCalledWith(file, "g1", expect.objectContaining({ title: "Quy chế đào tạo" }), "doc-v1");
    expect(mockDocuments.parse).toHaveBeenCalledWith("doc-v2", undefined);
    expect(mockNotify.success).toHaveBeenCalledWith("Đã cập nhật phiên bản mới");
  });

  it("bản scan làm phiên bản mới thì báo đã cập nhật và mở trang chi tiết", async () => {
    mockDocuments.store.mockResolvedValue({ id: "doc-scan", status: "processing" });
    mockDocuments.metadata.mockResolvedValue({ is_scanned: true });

    await fillAndSubmit(new File(["pdf"], "scan-moi.pdf"));

    await vi.waitFor(() => expect(window.location.pathname).toBe("/admin/documents/doc-scan"));
    expect(window.location.pathname).not.toContain("/review");
    expect(mockNotify.success).toHaveBeenCalledWith("Đã cập nhật phiên bản mới");
    expect(mockNotify.info).not.toHaveBeenCalled();
  });

  it("đã có bản thay đang xử lý (409) hiện đúng thông điệp 3b của máy chủ", async () => {
    mockDocuments.store.mockRejectedValue(
      new ApiError({ status: 409, detail: "Văn bản này đã có một bản thay đang xử lý. Mỗi lần chỉ một bản thay." })
    );

    await fillAndSubmit(new File(["pdf"], "quy-che-moi.pdf"));

    await vi.waitFor(() => expect(document.body.textContent).toContain("Mỗi lần chỉ một bản thay"));
    expect(window.location.pathname).toBe("/admin/groups/g1");
    expect(mockDocuments.parse).not.toHaveBeenCalled();
  });

  it("trích xuất lỗi sau khi đã lưu: thử lại chỉ chạy lại trích xuất, không tải lại tệp", async () => {
    mockDocuments.store.mockResolvedValue({ id: "doc-v2", status: "processing" });
    mockDocuments.parse
      .mockResolvedValueOnce({ id: "job-1", status: "failed", error: "Không đọc được tệp." })
      .mockResolvedValueOnce({ id: "job-2", status: "succeeded" });

    await fillAndSubmit(new File(["pdf"], "quy-che-moi.pdf"));
    await vi.waitFor(() => expect(document.body.textContent).toContain("Không đọc được tệp."));

    const retry = [...document.body.querySelectorAll("button")].find((b) => b.textContent?.trim() === "Thử lại")!;
    await act(async () => {
      retry.click();
    });

    await vi.waitFor(() => expect(window.location.pathname).toBe("/admin/documents/doc-v2"));
    expect(mockDocuments.store).toHaveBeenCalledTimes(1);
    expect(mockDocuments.parse).toHaveBeenCalledTimes(2);
  });
});
