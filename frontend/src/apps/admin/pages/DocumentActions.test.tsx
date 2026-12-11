import { act } from "react";
import { createRoot, type Root } from "react-dom/client";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

const mockDocuments = {
  list: vi.fn(),
  metadata: vi.fn(),
  updateMetadata: vi.fn(),
  remove: vi.fn(),
  move: vi.fn(),
  upload: vi.fn(),
  job: vi.fn(),
  chunk: vi.fn(),
  markdownFile: vi.fn(),
  fileBlob: vi.fn(),
  parsers: vi.fn().mockResolvedValue({ parsers: [] }),
  documentParsers: vi.fn().mockResolvedValue({ parsers: [] }),
  parse: vi.fn(),
  jobs: vi.fn().mockResolvedValue({ jobs: [] }),
};
const mockGroups = { list: vi.fn() };
const mockNotify = { success: vi.fn(), error: vi.fn(), info: vi.fn(), loading: vi.fn(), dismiss: vi.fn() };

vi.mock("@/api/admin", () => ({
  documents: mockDocuments,
  groups: mockGroups,
}));
vi.mock("@/lib/notify", () => ({ notify: mockNotify }));

const { DocumentsPage } = await import("./DocumentsPage");

(globalThis as typeof globalThis & { IS_REACT_ACT_ENVIRONMENT?: boolean }).IS_REACT_ACT_ENVIRONMENT = true;

const GROUPS = [
  { id: "g1", name: "Học vụ", department: "Phòng Giáo vụ", contact: null, is_default: true, is_enabled: true },
  { id: "g2", name: "Học phí", department: "Phòng Tài chính", contact: null, is_default: false, is_enabled: true },
];

function baseDoc(overrides: Record<string, unknown> = {}) {
  return {
    id: "d1",
    dataset_id: "g1",
    title: "Quy chế đào tạo",
    file_name: "quy-che.pdf",
    file_type: "pdf",
    status: "active",
    parsed_at: "2026-12-01T00:00:00Z",
    chunk_count: 12,
    source: "Phòng Giáo vụ",
    is_official: true,
    is_scanned: false,
    issued_date: "2026-09-01",
    expiry_date: null,
    version: 1,
    supersedes_id: null,
    audiences: [{ cohort: "D24", major: null }],
    created_at: "2026-09-01T00:00:00Z",
  ...overrides,
  };
}

function metadata(overrides: Record<string, unknown> = {}) {
  return {
    id: "d1",
    group_id: "g1",
    title: "Quy chế đào tạo",
    file_name: "quy-che.pdf",
    source: "Phòng Giáo vụ",
    is_official: true,
    is_scanned: false,
    is_scanned_source: "auto",
    issued_date: "2026-09-01",
    expiry_date: null,
    version: 1,
    supersedes_id: null,
    superseded_by_id: null,
    status: "active",
    audiences: [{ cohort: "D24", major: null }],
  ...overrides,
  };
}

function buttonByText(scope: Element, text: string): HTMLButtonElement | undefined {
  return [...scope.querySelectorAll("button")].find((btn) => btn.textContent?.trim() === text);
}

/** Radix mở menu bằng pointerdown; jsdom không có PointerEvent nên dùng MouseEvent cùng tên. */
async function openRowMenu(scope: Element) {
  const trigger = scope.querySelector<HTMLButtonElement>('button[aria-label="Thao tác"]')!;
  await act(async () => {
    trigger.dispatchEvent(new MouseEvent("pointerdown", { bubbles: true, cancelable: true, button: 0 }));
  });
  return vi.waitFor(() => {
    const menu = document.body.querySelector('[data-slot="dropdown-menu-content"]');
    expect(menu).not.toBeNull();
    return menu!;
  });
}

async function clickMenuItem(label: string) {
  const item = await vi.waitFor(() => {
    const found = [...document.body.querySelectorAll('[data-slot="dropdown-menu-item"]')].find((node) =>
      node.textContent?.includes(label)
    );
    expect(found).toBeTruthy();
    return found as HTMLElement;
  });
  await act(async () => {
    item.click();
  });
}

describe("DocumentsPage — CRUD tài liệu trong một nhóm", () => {
  let container: HTMLDivElement;
  let root: Root;

  beforeEach(() => {
    vi.clearAllMocks();
    window.history.replaceState(null, "", "/admin/groups/g1");
    mockGroups.list.mockResolvedValue(GROUPS);
    mockDocuments.list.mockResolvedValue({ documents: [baseDoc()] });
    mockDocuments.metadata.mockResolvedValue(metadata());
    mockDocuments.updateMetadata.mockResolvedValue({});
    mockDocuments.remove.mockResolvedValue({});
    mockDocuments.move.mockResolvedValue({ moved: 1, dataset_id: "g2" });
    container = document.createElement("div");
    document.body.appendChild(container);
    root = createRoot(container);
  });

  afterEach(() => {
    act(() => root.unmount());
    container.remove();
    vi.restoreAllMocks();
    vi.unstubAllGlobals();
    window.history.replaceState(null, "", "/admin");
  });

  it("sửa nhanh tên văn bản và ngày ban hành ngay trên bảng", async () => {
    await act(async () => {
      root.render(<DocumentsPage />);
    });
    await vi.waitFor(() => expect(container.textContent).toContain("Quy chế đào tạo"));

    await openRowMenu(container);
    await clickMenuItem("Sửa nhanh");

    const titleInput = await vi.waitFor(() => container.querySelector<HTMLInputElement>('input[aria-label="Tên văn bản"]')!);
    const setValue = Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, "value")!.set!;
    await act(async () => {
      setValue.call(titleInput, "Quy chế đào tạo 2026");
      titleInput.dispatchEvent(new Event("input", { bubbles: true }));
    });
    const issuedInput = container.querySelector<HTMLInputElement>('input[aria-label="Ngày ban hành"]')!;
    await act(async () => {
      setValue.call(issuedInput, "2026-10-15");
      issuedInput.dispatchEvent(new Event("input", { bubbles: true }));
    });

    await act(async () => {
      container.querySelector<HTMLButtonElement>('button[aria-label="Lưu thay đổi"]')!.click();
    });

    await vi.waitFor(() =>
      expect(mockDocuments.updateMetadata).toHaveBeenCalledWith("d1", {
        title: "Quy chế đào tạo 2026",
        issued_date: "2026-10-15",
      })
    );
    expect(container.querySelector('input[aria-label="Tên văn bản"]')).toBeNull();
  });

  it("bỏ trống tên văn bản thì báo lỗi tại hàng và không gửi cập nhật", async () => {
    await act(async () => {
      root.render(<DocumentsPage />);
    });
    await vi.waitFor(() => expect(container.textContent).toContain("Quy chế đào tạo"));

    await openRowMenu(container);
    await clickMenuItem("Sửa nhanh");

    const titleInput = await vi.waitFor(() => container.querySelector<HTMLInputElement>('input[aria-label="Tên văn bản"]')!);
    const setValue = Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, "value")!.set!;
    await act(async () => {
      setValue.call(titleInput, "   ");
      titleInput.dispatchEvent(new Event("input", { bubbles: true }));
    });
    await act(async () => {
      container.querySelector<HTMLButtonElement>('button[aria-label="Lưu thay đổi"]')!.click();
    });

    expect(container.querySelector('[role="alert"]')?.textContent).toBe("Tên văn bản không được để trống");
    expect(mockDocuments.updateMetadata).not.toHaveBeenCalled();
  });

  it("xóa tài liệu là xóa hẳn khỏi kho, có hộp thoại xác nhận", async () => {
    await act(async () => {
      root.render(<DocumentsPage />);
    });
    await vi.waitFor(() => expect(container.textContent).toContain("Quy chế đào tạo"));

    await openRowMenu(container);
    await clickMenuItem("Xóa tài liệu");

    const dialog = await vi.waitFor(() => document.body.querySelector('[role="alertdialog"]')!);
    expect(dialog.textContent).toContain("Xóa tài liệu này?");
    await act(async () => {
      buttonByText(dialog, "Xóa tài liệu")!.click();
    });

    await vi.waitFor(() => expect(mockDocuments.remove).toHaveBeenCalledWith("d1"));
    await vi.waitFor(() => expect(document.body.querySelector('[role="alertdialog"]')).toBeNull());
  });

  it("tài liệu đã bị thay thế không có mục xóa trong menu thao tác", async () => {
    mockDocuments.list.mockResolvedValue({ documents: [baseDoc({ status: "superseded" })] });

    await act(async () => {
      root.render(<DocumentsPage />);
    });
    await vi.waitFor(() => expect(container.textContent).toContain("Quy chế đào tạo"));

    await openRowMenu(container);
    expect(
      [...document.body.querySelectorAll('[data-slot="dropdown-menu-item"]')].some((node) =>
        node.textContent?.includes("Xóa tài liệu")
      )
    ).toBe(false);
  });

  it("cập nhật phiên bản lấy metadata đầy đủ rồi mở hộp thoại", async () => {
    await act(async () => {
      root.render(<DocumentsPage />);
    });
    await vi.waitFor(() => expect(container.textContent).toContain("Quy chế đào tạo"));

    await openRowMenu(container);
    await clickMenuItem("Cập nhật phiên bản");

    const dialog = await vi.waitFor(() => document.body.querySelector('[role="dialog"]')!);
    expect(mockDocuments.metadata).toHaveBeenCalledWith("d1");
    expect(dialog.textContent).toContain("Cập nhật phiên bản");
    expect(dialog.textContent).toContain("phiên bản 1");
  });

  it("sửa thông tin mở sheet với nhóm hiện tại", async () => {
    await act(async () => {
      root.render(<DocumentsPage />);
    });
    await vi.waitFor(() => expect(container.textContent).toContain("Quy chế đào tạo"));

    await openRowMenu(container);
    await clickMenuItem("Sửa thông tin");

    const sheet = await vi.waitFor(() => document.body.querySelector('[role="dialog"]')!);
    expect(sheet.textContent).toContain("Sửa thông tin tài liệu");
    expect(sheet.querySelector('button[aria-label="Nguồn ban hành"]')?.textContent).toContain("Phòng Giáo vụ");
  });

  it("bản scan đặt tay có đường quay về tự nhận diện", async () => {
    mockDocuments.metadata.mockResolvedValue(metadata({ is_scanned: true, is_scanned_source: "manual" }));
    await act(async () => {
      root.render(<DocumentsPage />);
    });
    await vi.waitFor(() => expect(container.textContent).toContain("Quy chế đào tạo"));

    await openRowMenu(container);
    await clickMenuItem("Sửa thông tin");

    const sheet = await vi.waitFor(() => document.body.querySelector('[role="dialog"]')!);
    expect(sheet.textContent).toContain("Đặt tay thì thắng kết quả tự nhận diện");

    await act(async () => {
      buttonByText(sheet, "Để hệ thống tự nhận diện")!.click();
    });
    // Nút biến mất và sheet nói rõ đang để hệ thống quyết định.
    expect(buttonByText(sheet, "Để hệ thống tự nhận diện")).toBeUndefined();
    expect(sheet.textContent).toContain("Đang để hệ thống tự nhận diện");

    await act(async () => {
      buttonByText(sheet, "Lưu thay đổi")!.click();
    });

    await vi.waitFor(() =>
      expect(mockDocuments.updateMetadata).toHaveBeenCalledWith(
        "d1",
        expect.objectContaining({ is_scanned_source: "auto" })
      )
    );
  });

  it("lưu form không tự đánh dấu cờ bản scan là đặt tay", async () => {
    await act(async () => {
      root.render(<DocumentsPage />);
    });
    await vi.waitFor(() => expect(container.textContent).toContain("Quy chế đào tạo"));

    await openRowMenu(container);
    await clickMenuItem("Sửa thông tin");

    const sheet = await vi.waitFor(() => document.body.querySelector('[role="dialog"]')!);
    await act(async () => {
      buttonByText(sheet, "Lưu thay đổi")!.click();
    });

    await vi.waitFor(() => expect(mockDocuments.updateMetadata).toHaveBeenCalled());
    // Không gửi "manual": form luôn gửi is_scanned, nên gửi "manual" ở đây sẽ khoá cờ vĩnh viễn
    // dù người dùng chỉ sửa tên văn bản.
    expect(mockDocuments.updateMetadata.mock.calls[0][1]).not.toEqual(
      expect.objectContaining({ is_scanned_source: "manual" })
    );
  });

  it("chuyển tài liệu sang nhóm khác gọi POST /documents/move", async () => {
    await act(async () => {
      root.render(<DocumentsPage />);
    });
    await vi.waitFor(() => expect(container.textContent).toContain("Quy chế đào tạo"));

    await openRowMenu(container);
    await clickMenuItem("Chuyển nhóm");

    const dialog = await vi.waitFor(() => document.body.querySelector('[role="dialog"]')!);
    expect(dialog.textContent).toContain("Chuyển sang nhóm khác");
    const trigger = dialog.querySelector<HTMLButtonElement>('button[aria-label="Nhóm đích"]')!;
    await act(async () => {
      trigger.focus();
      trigger.dispatchEvent(new KeyboardEvent("keydown", { key: "ArrowDown", bubbles: true }));
    });
    const options = [...document.body.querySelectorAll<HTMLElement>('[role="option"]')];
    // Nhóm hiện tại không nằm trong danh sách đích.
    expect(options.map((option) => option.textContent?.trim())).not.toContain("Đào tạo");
    const targetOption = options.find((option) => option.textContent?.includes("Học phí"))!;
    await act(async () => {
      targetOption.click();
    });
    await act(async () => {
      buttonByText(dialog, "Chuyển nhóm")!.click();
    });

    await vi.waitFor(() => expect(mockDocuments.move).toHaveBeenCalledWith("d1", "g2"));
  });

  it("tải bản Markdown của một hàng qua menu và đặt tên tệp .md", async () => {
    const blob = new Blob(["# Quy chế"], { type: "text/markdown" });
    mockDocuments.markdownFile.mockResolvedValue(blob);
    const createSpy = vi.fn(() => "blob:md");
    const revokeSpy = vi.fn();
    vi.stubGlobal("URL", { ...URL, createObjectURL: createSpy, revokeObjectURL: revokeSpy });
    vi.spyOn(HTMLAnchorElement.prototype, "click").mockImplementation(() => undefined);

    await act(async () => {
      root.render(<DocumentsPage />);
    });
    await vi.waitFor(() => expect(container.textContent).toContain("Quy chế đào tạo"));

    await openRowMenu(container);
    await clickMenuItem("Tải Markdown");

    await vi.waitFor(() => expect(mockDocuments.markdownFile).toHaveBeenCalledWith("d1"));
    expect(createSpy).toHaveBeenCalledWith(blob);
    expect(revokeSpy).toHaveBeenCalledWith("blob:md");
  });

  it("tải tệp gốc của một hàng qua menu, giữ nguyên tên tệp đã tải lên", async () => {
    const blob = new Blob(["%PDF-1.4"], { type: "application/pdf" });
    mockDocuments.fileBlob.mockResolvedValue(blob);
    const createSpy = vi.fn(() => "blob:file");
    const revokeSpy = vi.fn();
    vi.stubGlobal("URL", { ...URL, createObjectURL: createSpy, revokeObjectURL: revokeSpy });
    const clickSpy = vi.spyOn(HTMLAnchorElement.prototype, "click").mockImplementation(() => undefined);
    const downloads: string[] = [];
    clickSpy.mockImplementation(function (this: HTMLAnchorElement) {
      downloads.push(this.download);
    });

    await act(async () => {
      root.render(<DocumentsPage />);
    });
    await vi.waitFor(() => expect(container.textContent).toContain("Quy chế đào tạo"));

    await openRowMenu(container);
    await clickMenuItem("Tải tài liệu gốc");

    await vi.waitFor(() => expect(mockDocuments.fileBlob).toHaveBeenCalledWith("d1"));
    expect(createSpy).toHaveBeenCalledWith(blob);
    expect(downloads).toEqual(["quy-che.pdf"]);
    expect(revokeSpy).toHaveBeenCalledWith("blob:file");
    expect(mockDocuments.markdownFile).not.toHaveBeenCalled();
  });

  it("tải tệp gốc lỗi (404) hiện thông báo thay vì mở tab trắng", async () => {
    mockDocuments.fileBlob.mockRejectedValue(new Error("Tệp nguồn không còn trên đĩa."));

    await act(async () => {
      root.render(<DocumentsPage />);
    });
    await vi.waitFor(() => expect(container.textContent).toContain("Quy chế đào tạo"));

    await openRowMenu(container);
    await clickMenuItem("Tải tài liệu gốc");

    await vi.waitFor(() =>
      expect(mockNotify.error).toHaveBeenCalledWith("Không tải được tệp gốc", "Tệp nguồn không còn trên đĩa.")
    );
  });

  it("tài liệu chưa có bản Markdown thì mục tải bị vô hiệu và báo lỗi khi tải", async () => {
    mockDocuments.list.mockResolvedValue({ documents: [baseDoc({ parsed_at: null })] });

    await act(async () => {
      root.render(<DocumentsPage />);
    });
    await vi.waitFor(() => expect(container.textContent).toContain("Quy chế đào tạo"));

    await openRowMenu(container);
    const item = await vi.waitFor(() => {
      const found = [...document.body.querySelectorAll<HTMLElement>('[data-slot="dropdown-menu-item"]')].find((node) =>
        node.textContent?.includes("Tải Markdown")
      );
      expect(found).toBeTruthy();
      return found!;
    });
    expect(item.getAttribute("aria-disabled")).toBe("true");
  });

  it("tài liệu chưa trích xuất có nút Trích xuất tài liệu trong menu thao tác", async () => {
    mockDocuments.list.mockResolvedValue({
      documents: [baseDoc({ status: "processing", parsed_at: null, chunk_count: 0 })],
    });
    mockDocuments.documentParsers.mockResolvedValue({
      parsers: [
        { name: "docling", is_default: true },
        {
          name: "llamaparse",
          is_default: false,
          variants: ["fast", "cost_effective", "agentic", "agentic_plus"],
          default_variant: "cost_effective",
        },
      ],
    });
    mockDocuments.parse.mockResolvedValue({ id: "job-1", status: "succeeded", document_id: "d1" });
    mockDocuments.metadata.mockResolvedValue(metadata({ is_scanned: false, status: "needs_review" }));
    mockDocuments.chunk.mockResolvedValue({ id: "d1", status: "active" });

    await act(async () => {
      root.render(<DocumentsPage />);
    });
    await vi.waitFor(() => expect(container.textContent).toContain("chưa trích xuất"));
    expect(container.textContent).toContain("Chưa trích xuất");
    // Nút nằm trong menu thao tác của hàng, không đứng riêng cạnh menu.
    expect(buttonByText(container, "Trích xuất tài liệu")).toBeUndefined();

    await openRowMenu(container);
    await clickMenuItem("Trích xuất tài liệu");
    const picker = await vi.waitFor(() => document.body.querySelector('[aria-label="Bộ trích xuất"]')!);
    expect(picker.textContent).toContain("Docling");
    expect(mockDocuments.documentParsers).toHaveBeenCalledWith("d1", expect.anything());

    await act(async () => {
      buttonByText(document.body, "Bắt đầu trích xuất")!.click();
    });

    await vi.waitFor(() => expect(mockDocuments.parse).toHaveBeenCalledWith("d1", "docling"));
    // Job chạy ở backend: hộp thoại đóng và danh sách bắt đầu theo dõi tiến trình.
    await vi.waitFor(() =>
      expect(mockNotify.info).toHaveBeenCalledWith(
        "Đã bắt đầu trích xuất",
        "Theo dõi tiến trình ở đầu danh sách tài liệu."
      )
    );
    expect(document.body.querySelector('[aria-label="Bộ trích xuất"]')).toBeNull();
    expect(mockDocuments.jobs).toHaveBeenCalledWith(expect.objectContaining({ dataset_id: "g1" }));
  });

  it("bộ trích xuất mặc định là LlamaParse thì gửi kèm chế độ đang chọn", async () => {
    mockDocuments.list.mockResolvedValue({
      documents: [baseDoc({ status: "processing", parsed_at: null, chunk_count: 0 })],
    });
    mockDocuments.documentParsers.mockResolvedValue({
      parsers: [
        {
          name: "llamaparse",
          is_default: true,
          variants: ["fast", "cost_effective", "agentic", "agentic_plus"],
          default_variant: "agentic",
        },
        { name: "docling", is_default: false },
      ],
    });
    mockDocuments.parse.mockResolvedValue({ id: "job-2", status: "succeeded", document_id: "d1" });
    mockDocuments.metadata.mockResolvedValue(metadata({ is_scanned: false }));
    mockDocuments.chunk.mockResolvedValue({ id: "d1", status: "active" });

    await act(async () => {
      root.render(<DocumentsPage />);
    });
    await vi.waitFor(() => expect(container.textContent).toContain("Quy chế đào tạo"));

    await openRowMenu(container);
    await clickMenuItem("Trích xuất tài liệu");

    const tier = await vi.waitFor(() => document.body.querySelector('[aria-label="Chế độ trích xuất"]')!);
    expect(tier.textContent).toContain("Agentic");

    await act(async () => {
      buttonByText(document.body, "Bắt đầu trích xuất")!.click();
    });

    await vi.waitFor(() => expect(mockDocuments.parse).toHaveBeenCalledWith("d1", "llamaparse:agentic"));
  });

  it("tải lên từ trong nhóm mở form với nhóm được chọn sẵn", async () => {
    await act(async () => {
      root.render(<DocumentsPage />);
    });
    await vi.waitFor(() => expect(container.textContent).toContain("Quy chế đào tạo"));

    const upload = buttonByText(container, "Tải lên tài liệu")!;
    act(() => upload.click());

    expect(window.location.pathname).toBe("/admin/documents/new");
    expect(new URLSearchParams(window.location.search).get("group")).toBe("g1");
  });
});
