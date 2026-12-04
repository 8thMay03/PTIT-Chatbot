import { act } from "react";
import { createRoot, type Root } from "react-dom/client";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

const mockDocuments = {
  list: vi.fn(),
  metadata: vi.fn(),
  updateMetadata: vi.fn(),
  softDelete: vi.fn(),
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
  bulkDelete: vi.fn(),
  bulkParse: vi.fn(),
  bulkEmbed: vi.fn(),
  bulkDownload: vi.fn(),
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

function doc(id: string, overrides: Record<string, unknown> = {}) {
  return {
    id,
    dataset_id: "g1",
    title: `Tài liệu ${id}`,
    file_name: `${id}.pdf`,
    file_type: "pdf",
    status: "active",
    parsed_at: "2026-12-01T00:00:00Z",
    chunk_count: 10,
    source: "Phòng Giáo vụ",
    is_official: true,
    is_scanned: false,
    issued_date: "2026-09-01",
    expiry_date: null,
    version: 1,
    supersedes_id: null,
    audiences: [],
    created_at: "2026-09-01T00:00:00Z",
    ...overrides,
  };
}

function buttonByText(scope: Element, text: string): HTMLButtonElement | undefined {
  return [...scope.querySelectorAll("button")].find((btn) => btn.textContent?.trim() === text);
}

function checkboxByLabel(scope: Element, label: string): HTMLInputElement {
  const found = scope.querySelector<HTMLInputElement>(`input[aria-label="${label}"]`);
  expect(found).toBeTruthy();
  return found!;
}

async function click(node: HTMLElement) {
  await act(async () => {
    node.click();
  });
}

describe("DocumentsPage — chọn và thao tác hàng loạt", () => {
  let container: HTMLDivElement;
  let root: Root;

  beforeEach(() => {
    vi.clearAllMocks();
    window.history.replaceState(null, "", "/admin/groups/g1");
    mockGroups.list.mockResolvedValue(GROUPS);
    mockDocuments.list.mockResolvedValue({ documents: [doc("d1"), doc("d2"), doc("d3")] });
    mockDocuments.updateMetadata.mockResolvedValue({});
    mockDocuments.bulkDelete.mockResolvedValue({ soft_deleted: ["d1"], purged: ["d3"], skipped: [] });
    mockDocuments.bulkParse.mockResolvedValue({ jobs: [{ id: "job-1" }], skipped: [] });
    mockDocuments.bulkEmbed.mockResolvedValue({
      job: { id: "job-embed", kind: "embed", status: "queued", file_name: "2 tài liệu đã chọn" },
      skipped: [],
    });
    mockDocuments.bulkDownload.mockResolvedValue({ blob: new Blob(["zip"]), skipped: 1 });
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

  async function render() {
    await act(async () => {
      root.render(<DocumentsPage />);
    });
    await vi.waitFor(() => expect(container.textContent).toContain("Tài liệu d1"));
  }

  it("ô chọn tất cả ở header chọn hết các hàng và hiện thanh thao tác", async () => {
    await render();
    // Chưa chọn gì: không có thanh thao tác, ô header bật nhưng chưa tích.
    expect(container.querySelector('[aria-label="Thao tác hàng loạt"]')).toBeNull();
    const header = checkboxByLabel(container, "Chọn tất cả tài liệu đang hiển thị");
    expect(header.disabled).toBe(false);
    expect(header.checked).toBe(false);

    await click(header);

    expect(container.querySelector('[aria-label="Thao tác hàng loạt"]')?.textContent).toContain("Đã chọn 3 tài liệu");
    expect(header.checked).toBe(true);
    expect(header.indeterminate).toBe(false);
    for (const id of ["d1", "d2", "d3"]) {
      expect(checkboxByLabel(container, `Chọn tài liệu Tài liệu ${id}`).checked).toBe(true);
    }

    await click(header);
    expect(container.querySelector('[aria-label="Thao tác hàng loạt"]')).toBeNull();
    expect(checkboxByLabel(container, "Chọn tài liệu Tài liệu d1").checked).toBe(false);
  });

  it("chọn một phần hiện trạng thái chập chờn và nút bỏ chọn xóa lựa chọn", async () => {
    await render();
    await click(checkboxByLabel(container, "Chọn tài liệu Tài liệu d2"));

    const header = checkboxByLabel(container, "Chọn tất cả tài liệu đang hiển thị");
    expect(header.indeterminate).toBe(true);
    expect(header.getAttribute("aria-checked")).toBe("mixed");
    expect(container.textContent).toContain("Đã chọn 1 tài liệu");

    await click(buttonByText(container, "Bỏ chọn")!);

    expect(container.querySelector('[aria-label="Thao tác hàng loạt"]')).toBeNull();
    expect(header.indeterminate).toBe(false);
  });

  it("đổi bộ lọc trạng thái thì bỏ lựa chọn cũ", async () => {
    mockDocuments.list.mockResolvedValue({
      documents: [doc("d1"), doc("d2", { status: "needs_review", parsed_at: null })],
    });
    await render();
    await click(checkboxByLabel(container, "Chọn tài liệu Tài liệu d1"));
    expect(container.textContent).toContain("Đã chọn 1 tài liệu");

    const reviewTab = [...container.querySelectorAll<HTMLElement>('[role="tab"]')].find((tab) =>
      tab.textContent?.includes("Chờ kiểm tra")
    )!;
    await click(reviewTab);

    expect(container.querySelector('[aria-label="Thao tác hàng loạt"]')).toBeNull();
  });

  it("bảng rỗng thì ô chọn tất cả bị vô hiệu", async () => {
    mockDocuments.list.mockResolvedValue({ documents: [] });
    await act(async () => {
      root.render(<DocumentsPage />);
    });
    await vi.waitFor(() => expect(container.textContent).toContain("Chưa có tài liệu"));
    const header = checkboxByLabel(container, "Chọn tất cả tài liệu đang hiển thị");
    expect(header.disabled).toBe(true);
    expect(header.checked).toBe(false);
  });

  it("tải lại danh sách thì bỏ lựa chọn", async () => {
    await render();
    await click(checkboxByLabel(container, "Chọn tài liệu Tài liệu d1"));
    expect(container.textContent).toContain("Đã chọn 1 tài liệu");

    // Sửa nhanh xong sẽ tải lại danh sách; lựa chọn phải không sống qua dữ liệu mới.
    await act(async () => {
      const trigger = container.querySelector<HTMLButtonElement>('button[aria-label="Thao tác"]')!;
      trigger.dispatchEvent(new MouseEvent("pointerdown", { bubbles: true, cancelable: true, button: 0 }));
    });
    await vi.waitFor(() => expect(document.body.querySelector('[data-slot="dropdown-menu-content"]')).not.toBeNull());
    const edit = [...document.body.querySelectorAll<HTMLElement>('[data-slot="dropdown-menu-item"]')].find((node) =>
      node.textContent?.includes("Sửa nhanh")
    )!;
    await click(edit);
    const titleInput = await vi.waitFor(() =>
      container.querySelector<HTMLInputElement>('input[aria-label="Tên văn bản"]')!
    );
    const setValue = Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, "value")!.set!;
    await act(async () => {
      setValue.call(titleInput, "Tên mới");
      titleInput.dispatchEvent(new Event("input", { bubbles: true }));
    });
    await click(container.querySelector<HTMLButtonElement>('button[aria-label="Lưu thay đổi"]')!);

    await vi.waitFor(() => expect(mockDocuments.updateMetadata).toHaveBeenCalled());
    await vi.waitFor(() => expect(container.querySelector('[aria-label="Thao tác hàng loạt"]')).toBeNull());
  });

  it("xóa hàng loạt nêu số xóa mềm, xóa vĩnh viễn, bỏ qua rồi gọi bulk-delete", async () => {
    mockDocuments.bulkDelete.mockResolvedValue({ soft_deleted: ["d1", "d4"], purged: ["d3"], skipped: [] });
    mockDocuments.list.mockResolvedValue({
      documents: [
        doc("d1"),
        doc("d2", { status: "superseded" }),
        doc("d3", { status: "deleted", parsed_at: null, chunk_count: 0 }),
        doc("d4", { status: "needs_review" }),
      ],
    });
    await render();
    await click(checkboxByLabel(container, "Chọn tất cả tài liệu đang hiển thị"));
    await click(buttonByText(container.querySelector('[aria-label="Thao tác hàng loạt"]')!, "Xóa")!);

    const dialog = await vi.waitFor(() => {
      const found = document.body.querySelector('[role="alertdialog"]');
      expect(found).toBeTruthy();
      return found!;
    });
    expect(dialog.textContent).toContain("Xóa 3 tài liệu đã chọn?");
    expect(dialog.textContent).toContain("2 tài liệu đang dùng");
    expect(dialog.textContent).toContain("1 tài liệu đã xóa/chưa trích xuất");
    expect(dialog.textContent).toContain("1 tài liệu đã bị thay thế");

    await click(buttonByText(dialog, "Xóa tài liệu")!);

    await vi.waitFor(() =>
      expect(mockDocuments.bulkDelete).toHaveBeenCalledWith(["d1", "d2", "d3", "d4"])
    );
    await vi.waitFor(() => expect(mockNotify.success).toHaveBeenCalledWith("Đã xóa 3 tài liệu", undefined));
    await vi.waitFor(() => expect(document.body.querySelector('[role="alertdialog"]')).toBeNull());
    // Danh sách tải lại và lựa chọn được xóa.
    expect(mockDocuments.list).toHaveBeenCalledTimes(2);
    expect(container.querySelector('[aria-label="Thao tác hàng loạt"]')).toBeNull();
  });

  it("hủy hộp thoại xóa thì không gọi API", async () => {
    await render();
    await click(checkboxByLabel(container, "Chọn tài liệu Tài liệu d1"));
    await click(buttonByText(container.querySelector('[aria-label="Thao tác hàng loạt"]')!, "Xóa")!);

    const dialog = await vi.waitFor(() => {
      const found = document.body.querySelector('[role="alertdialog"]');
      expect(found).toBeTruthy();
      return found!;
    });
    await click(buttonByText(dialog, "Hủy")!);

    expect(mockDocuments.bulkDelete).not.toHaveBeenCalled();
    expect(container.textContent).toContain("Đã chọn 1 tài liệu");
  });

  it("trích xuất hàng loạt gọi bulk-parse với bộ trích xuất đang chọn", async () => {
    mockDocuments.parsers.mockResolvedValue({
      parsers: [
        { name: "docling", is_default: true },
        { name: "llamaparse", is_default: false, variants: ["fast", "agentic"], default_variant: "fast" },
      ],
    });
    await render();
    await click(checkboxByLabel(container, "Chọn tài liệu Tài liệu d1"));
    await click(checkboxByLabel(container, "Chọn tài liệu Tài liệu d2"));
    await click(buttonByText(container.querySelector('[aria-label="Thao tác hàng loạt"]')!, "Trích xuất")!);

    const dialog = await vi.waitFor(() => {
      const found = document.body.querySelector('[role="dialog"]');
      expect(found?.textContent).toContain("Trích xuất 2 tài liệu đã chọn");
      return found!;
    });
    // Danh sách bộ trích xuất đọc theo tệp của hàng đầu tiên.
    expect(mockDocuments.parsers).toHaveBeenCalledWith("d1.pdf", expect.anything());
    await vi.waitFor(() => expect(document.body.querySelector('[aria-label="Bộ trích xuất"]')).not.toBeNull());

    await click(buttonByText(dialog, "Bắt đầu trích xuất")!);

    await vi.waitFor(() => expect(mockDocuments.bulkParse).toHaveBeenCalledWith(["d1", "d2"], "docling"));
    await vi.waitFor(() =>
      expect(mockNotify.info).toHaveBeenCalledWith(
        "Đã bắt đầu trích xuất 1 tài liệu",
        "Theo dõi tiến trình ở đầu danh sách."
      )
    );
  });

  it("nhúng lại hàng loạt báo lỗi API bằng toast và giữ lựa chọn", async () => {
    mockDocuments.bulkEmbed.mockRejectedValue(new Error("Các tài liệu đã chọn chưa có đoạn nào cần nhúng lại."));
    await render();
    await click(checkboxByLabel(container, "Chọn tài liệu Tài liệu d1"));
    await click(buttonByText(container.querySelector('[aria-label="Thao tác hàng loạt"]')!, "Nhúng lại")!);

    await vi.waitFor(() => expect(mockDocuments.bulkEmbed).toHaveBeenCalledWith(["d1"]));
    await vi.waitFor(() =>
      expect(mockNotify.error).toHaveBeenCalledWith(
        "Không nhúng lại được",
        "Các tài liệu đã chọn chưa có đoạn nào cần nhúng lại."
      )
    );
    expect(container.textContent).toContain("Đã chọn 1 tài liệu");
  });

  it("nhúng lại hàng loạt thành công gọi bulk-embed rồi bỏ lựa chọn", async () => {
    await render();
    await click(checkboxByLabel(container, "Chọn tài liệu Tài liệu d1"));
    await click(buttonByText(container.querySelector('[aria-label="Thao tác hàng loạt"]')!, "Nhúng lại")!);

    await vi.waitFor(() => expect(mockDocuments.bulkEmbed).toHaveBeenCalledWith(["d1"]));
    await vi.waitFor(() => expect(mockNotify.info).toHaveBeenCalledWith("Đã bắt đầu nhúng lại", expect.any(String)));
    await vi.waitFor(() => expect(container.querySelector('[aria-label="Thao tác hàng loạt"]')).toBeNull());
  });

  it("tải xuống hàng loạt lưu một tệp ZIP và báo số tài liệu bị bỏ qua", async () => {
    const blob = new Blob(["zip"], { type: "application/zip" });
    mockDocuments.bulkDownload.mockResolvedValue({ blob, skipped: 1 });
    const createSpy = vi.fn(() => "blob:zip");
    const revokeSpy = vi.fn();
    vi.stubGlobal("URL", { ...URL, createObjectURL: createSpy, revokeObjectURL: revokeSpy });
    const downloads: string[] = [];
    vi.spyOn(HTMLAnchorElement.prototype, "click").mockImplementation(function (this: HTMLAnchorElement) {
      downloads.push(this.download);
    });

    await render();
    await click(checkboxByLabel(container, "Chọn tài liệu Tài liệu d1"));
    const toolbar = container.querySelector('[aria-label="Thao tác hàng loạt"]')!;
    const trigger = [...toolbar.querySelectorAll("button")].find((btn) => btn.textContent?.includes("Tải xuống"))!;
    await act(async () => {
      trigger.dispatchEvent(new MouseEvent("pointerdown", { bubbles: true, cancelable: true, button: 0 }));
    });
    const item = await vi.waitFor(() => {
      const found = [...document.body.querySelectorAll<HTMLElement>('[data-slot="dropdown-menu-item"]')].find(
        (node) => node.textContent?.includes("Bản Markdown")
      );
      expect(found).toBeTruthy();
      return found!;
    });
    await click(item);

    await vi.waitFor(() => expect(mockDocuments.bulkDownload).toHaveBeenCalledWith(["d1"], "markdown"));
    expect(createSpy).toHaveBeenCalledWith(blob);
    expect(downloads).toEqual(["tai-lieu-markdown.zip"]);
    expect(revokeSpy).toHaveBeenCalledWith("blob:zip");
    await vi.waitFor(() =>
      expect(mockNotify.success).toHaveBeenCalledWith("Đã tải bản Markdown", "1 tài liệu bị bỏ qua vì thiếu tệp.")
    );
  });
});
