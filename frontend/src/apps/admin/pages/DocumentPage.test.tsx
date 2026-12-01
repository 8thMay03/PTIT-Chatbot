import { act } from "react";
import { createRoot, type Root } from "react-dom/client";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { ApiError } from "@/api/errors";

const mockDocuments = {
  metadata: vi.fn(),
  chunks: vi.fn(),
  parsers: vi.fn().mockResolvedValue({ parsers: [] }),
  upload: vi.fn(),
  job: vi.fn(),
  updateMetadata: vi.fn(),
  chunk: vi.fn(),
  supersede: vi.fn(),
  softDelete: vi.fn(),
};
const mockGroups = {
  list: vi.fn(),
};

vi.mock("@/api/admin", () => ({
  documents: mockDocuments,
  groups: mockGroups,
}));

const { DocumentPage } = await import("./DocumentPage");

(globalThis as typeof globalThis & { IS_REACT_ACT_ENVIRONMENT?: boolean }).IS_REACT_ACT_ENVIRONMENT = true;

function buttonByText(scope: Element, text: string): HTMLButtonElement | undefined {
  return [...scope.querySelectorAll("button")].find((btn) => btn.textContent?.trim() === text);
}

describe("DocumentPage", () => {
  let container: HTMLDivElement;
  let root: Root;

  beforeEach(() => {
    vi.clearAllMocks();
    if (typeof globalThis.ResizeObserver === "undefined") {
      globalThis.ResizeObserver = class {
        observe() {}
        unobserve() {}
        disconnect() {}
      };
    }
    mockGroups.list.mockResolvedValue([
      { id: "g1", name: "Đào tạo", department: "Phòng Đào tạo", contact: null, is_default: true, is_enabled: true },
    ]);
    mockDocuments.metadata.mockResolvedValue({
      id: "doc1",
      group_id: "g1",
      title: "Quy chế đào tạo",
      file_name: "quy-che.pdf",
      source: "Nguồn ngoài danh mục",
      is_official: true,
      is_scanned: false,
      issued_date: "2025-09-01",
      expiry_date: null,
      version: 1,
      supersedes_id: null,
      superseded_by_id: null,
      status: "active",
      audiences: [{ cohort: "D24", major: "CN" }],
    });
    mockDocuments.chunks.mockResolvedValue({
      total: 1,
      chunks: [
        {
          id: "ck1",
          chunk_index: 0,
          section_path: "Chương I > Điều 1",
          text: "##### Điều 1. Phạm vi\n\nÁp dụng cho **sinh viên chính quy**.",
          chunk_strategy: "legal",
        },
      ],
      strategy_counts: { legal: 1, fixed: 0 },
    });
    mockDocuments.updateMetadata.mockResolvedValue({});
    container = document.createElement("div");
    document.body.appendChild(container);
    root = createRoot(container);
  });

  afterEach(() => {
    act(() => root.unmount());
    container.remove();
    window.history.replaceState(null, "", "/");
  });

  it("hiển thị tên ngành ở metadata, render markdown trong đoạn và hộp thoại cập nhật phiên bản dùng SourceField và AudiencePicker compact", async () => {
    await act(async () => {
      root.render(<DocumentPage id="doc1" />);
    });

    const updateBtn = await vi.waitFor(() => buttonByText(container, "Cập nhật phiên bản")!);
    expect(container.querySelector(".meta-grid")?.textContent).toContain("D24 · Công nghệ thông tin");
    expect(container.querySelector("h5")?.textContent).toContain("Điều 1. Phạm vi");
    expect(container.textContent).not.toContain("#####");
    act(() => updateBtn.click());

    const dialog = await vi.waitFor(() => document.body.querySelector('[role="dialog"]')!);
    expect(dialog.textContent).toContain("Nguồn ban hành");
    expect(dialog.querySelector<HTMLSelectElement>("select")!.value).toBe("__other__");
    expect(dialog.querySelector<HTMLInputElement>('input[aria-label="Nguồn ban hành khác"]')!.value).toBe("Nguồn ngoài danh mục");
    expect(buttonByText(dialog, "+ chọn")).toBeUndefined();
    expect(buttonByText(dialog, "Tất cả khóa")).toBeTruthy();
    expect(buttonByText(dialog, "Công nghệ thông tin ×")).toBeTruthy();
    expect(dialog.querySelector('button[aria-label="Thêm ngành"]')).toBeTruthy();
  });

  it("mở Sheet Sửa thông tin và gọi API cập nhật siêu dữ liệu", async () => {
    await act(async () => {
      root.render(<DocumentPage id="doc1" />);
    });

    const editBtn = await vi.waitFor(() => buttonByText(container, "Sửa thông tin")!);
    act(() => editBtn.click());

    const sheet = await vi.waitFor(() => document.body.querySelector('[role="dialog"]')!);
    expect(sheet.textContent).toContain("Sửa thông tin tài liệu");
    const saveBtn = buttonByText(sheet, "Lưu thay đổi")!;
    await act(async () => {
      saveBtn.click();
    });

    await vi.waitFor(() => expect(mockDocuments.updateMetadata).toHaveBeenCalledTimes(1));
    expect(mockDocuments.updateMetadata).toHaveBeenCalledWith(
      "doc1",
      expect.objectContaining({
        title: "Quy chế đào tạo",
        source: "Nguồn ngoài danh mục",
        is_official: true,
        issued_date: "2025-09-01",
      })
    );
  });

  it("F2: xóa ngày hết hạn gửi clear_expiry=true và tải lại vẫn trống", async () => {
    const withExpiry = {
      id: "doc1",
      group_id: "g1",
      title: "Quy chế đào tạo",
      file_name: "quy-che.pdf",
      source: "Phòng Đào tạo",
      is_official: true,
      is_scanned: false,
      issued_date: "2025-09-01",
      expiry_date: "2027-01-15",
      version: 1,
      supersedes_id: null,
      superseded_by_id: null,
      status: "active",
      audiences: [],
    };
    const withoutExpiry = { ...withExpiry, expiry_date: null };
    mockDocuments.metadata.mockResolvedValueOnce(withExpiry).mockResolvedValueOnce(withoutExpiry);

    await act(async () => {
      root.render(<DocumentPage id="doc1" />);
    });

    const editBtn = await vi.waitFor(() => buttonByText(container, "Sửa thông tin")!);
    expect(container.querySelector(".meta-grid")?.textContent).toContain("15/01/2027");
    act(() => editBtn.click());

    const sheet = await vi.waitFor(() => document.body.querySelector('[role="dialog"]')!);
    const expiryTrigger = sheet.querySelector<HTMLButtonElement>('button[aria-label="Ngày hết hạn"]')!;
    await act(async () => {
      expiryTrigger.click();
    });
    const clearBtn = await vi.waitFor(() => buttonByText(document.body, "Xóa ngày")!);
    await act(async () => {
      clearBtn.click();
    });

    await act(async () => {
      buttonByText(sheet, "Lưu thay đổi")!.click();
    });

    await vi.waitFor(() => expect(mockDocuments.updateMetadata).toHaveBeenCalledTimes(1));
    expect(mockDocuments.updateMetadata).toHaveBeenCalledWith(
      "doc1",
      expect.objectContaining({
        clear_expiry: true,
        expiry_date: undefined,
      })
    );
    await vi.waitFor(() => expect(container.querySelector(".meta-grid")?.textContent).not.toContain("15/01/2027"));
  });

  it("L2: để trống ô Nguồn thì báo lỗi dưới ô và không gửi cập nhật", async () => {
    await act(async () => {
      root.render(<DocumentPage id="doc1" />);
    });

    const editBtn = await vi.waitFor(() => buttonByText(container, "Sửa thông tin")!);
    act(() => editBtn.click());

    const sheet = await vi.waitFor(() => document.body.querySelector('[role="dialog"]')!);
    const sourceInput = sheet.querySelector<HTMLInputElement>('input[aria-label="Nguồn ban hành khác"]')!;
    const setValue = Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, "value")!.set!;
    await act(async () => {
      setValue.call(sourceInput, "   ");
      sourceInput.dispatchEvent(new Event("input", { bubbles: true }));
    });
    await act(async () => {
      buttonByText(sheet, "Lưu thay đổi")!.click();
    });

    expect(sheet.querySelector('[role="alert"]')?.textContent).toBe("Nguồn không được để trống");
    expect(mockDocuments.updateMetadata).not.toHaveBeenCalled();
  });

  it("F4: supersede lỗi trong cập nhật phiên bản giữ bản mới, Thử lại chỉ gọi supersede", async () => {
    window.history.replaceState(null, "", "/admin/documents/doc1");
    mockDocuments.metadata.mockImplementation((docId: string) =>
      Promise.resolve(
        docId === "doc-v2"
          ? {
              id: "doc-v2",
              group_id: "g1",
              title: "Quy chế đào tạo",
              file_name: "quy-che-v2.pdf",
              source: "Nguồn ngoài danh mục",
              is_official: true,
              is_scanned: false,
              issued_date: "2026-09-01",
              expiry_date: null,
              version: 2,
              supersedes_id: null,
              superseded_by_id: null,
              status: "active",
              audiences: [{ cohort: "D24", major: "CN" }],
            }
          : {
              id: "doc1",
              group_id: "g1",
              title: "Quy chế đào tạo",
              file_name: "quy-che.pdf",
              source: "Nguồn ngoài danh mục",
              is_official: true,
              is_scanned: false,
              issued_date: "2025-09-01",
              expiry_date: null,
              version: 1,
              supersedes_id: null,
              superseded_by_id: null,
              status: "active",
              audiences: [{ cohort: "D24", major: "CN" }],
            }
      )
    );
    mockDocuments.upload.mockResolvedValue({ id: "j-v2", status: "succeeded", document_id: "doc-v2" });
    mockDocuments.chunk.mockResolvedValue({ id: "doc-v2", status: "active" });
    mockDocuments.supersede
      .mockRejectedValueOnce(new ApiError({ status: 500, detail: "Lỗi thay thế phiên bản" }))
      .mockResolvedValueOnce({ id: "doc-v2", status: "active" });

    await act(async () => {
      root.render(<DocumentPage id="doc1" />);
    });

    const updateBtn = await vi.waitFor(() => buttonByText(container, "Cập nhật phiên bản")!);
    act(() => updateBtn.click());

    const dialog = await vi.waitFor(() => document.body.querySelector('[role="dialog"]')!);
    const fileInput = dialog.querySelector<HTMLInputElement>('input[type="file"]')!;
    await act(async () => {
      Object.defineProperty(fileInput, "files", { value: [new File(["v2"], "quy-che-v2.pdf")], configurable: true });
      fileInput.dispatchEvent(new Event("change", { bubbles: true }));
    });
    const issuedTrigger = dialog.querySelector<HTMLButtonElement>('button[aria-label="Ngày ban hành"]')!;
    await act(async () => {
      issuedTrigger.click();
    });
    const dayBtn = await vi.waitFor(() => document.body.querySelector<HTMLButtonElement>('[data-slot="calendar"] button[data-day]')!);
    await act(async () => {
      dayBtn.click();
    });

    await act(async () => {
      dialog.querySelector("form")!.requestSubmit();
    });

    const retryBtn = await vi.waitFor(() => buttonByText(dialog, "Thử lại")!);
    expect(dialog.textContent).toContain("Lỗi thay thế phiên bản");

    await act(async () => {
      retryBtn.click();
    });

    await vi.waitFor(() => expect(window.location.pathname).toBe("/admin/documents/doc-v2"));
    expect(mockDocuments.upload).toHaveBeenCalledTimes(1);
    expect(mockDocuments.chunk).toHaveBeenCalledTimes(1);
    expect(mockDocuments.supersede).toHaveBeenCalledTimes(2);
    expect(mockDocuments.supersede).toHaveBeenLastCalledWith("doc1", "doc-v2");
  });

  it("F1: cập nhật phiên bản gặp bản scan chuyển sang trang kiểm tra kèm replaces", async () => {
    window.history.replaceState(null, "", "/admin/documents/doc1");
    mockDocuments.metadata.mockImplementation((docId: string) =>
      Promise.resolve({
        id: docId,
        group_id: "g1",
        title: "Quy chế đào tạo",
        file_name: `${docId}.pdf`,
        source: "Nguồn ngoài danh mục",
        is_official: true,
        is_scanned: docId === "doc-scan-v2",
        issued_date: "2025-09-01",
        expiry_date: null,
        version: 1,
        supersedes_id: null,
        superseded_by_id: null,
        status: docId === "doc-scan-v2" ? "needs_review" : "active",
        audiences: [{ cohort: "D24", major: "CN" }],
      })
    );
    mockDocuments.upload.mockResolvedValue({ id: "j-scan", status: "succeeded", document_id: "doc-scan-v2" });

    await act(async () => {
      root.render(<DocumentPage id="doc1" />);
    });

    const updateBtn = await vi.waitFor(() => buttonByText(container, "Cập nhật phiên bản")!);
    act(() => updateBtn.click());

    const dialog = await vi.waitFor(() => document.body.querySelector('[role="dialog"]')!);
    const fileInput = dialog.querySelector<HTMLInputElement>('input[type="file"]')!;
    await act(async () => {
      Object.defineProperty(fileInput, "files", { value: [new File(["scan"], "scan-v2.pdf")], configurable: true });
      fileInput.dispatchEvent(new Event("change", { bubbles: true }));
    });
    await act(async () => {
      dialog.querySelector<HTMLButtonElement>('button[aria-label="Ngày ban hành"]')!.click();
    });
    const dayBtn = await vi.waitFor(() => document.body.querySelector<HTMLButtonElement>('[data-slot="calendar"] button[data-day]')!);
    await act(async () => {
      dayBtn.click();
    });
    await act(async () => {
      dialog.querySelector("form")!.requestSubmit();
    });

    await vi.waitFor(() => expect(window.location.pathname).toBe("/admin/documents/doc-scan-v2/review"));
    expect(window.location.search).toBe("?replaces=doc1");
    expect(mockDocuments.chunk).not.toHaveBeenCalled();
    expect(mockDocuments.supersede).not.toHaveBeenCalled();
  });
});
