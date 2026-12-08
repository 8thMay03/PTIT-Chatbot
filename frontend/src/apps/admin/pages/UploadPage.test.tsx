import { act } from "react";
import { createRoot, type Root } from "react-dom/client";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { ApiError } from "@/api/errors";

const mockDocuments = {
  parsers: vi.fn(),
  upload: vi.fn(),
  store: vi.fn(),
  job: vi.fn(),
  metadata: vi.fn(),
  updateMetadata: vi.fn(),
  chunk: vi.fn(),
  remove: vi.fn(),
};
const mockGroups = {
  list: vi.fn(),
};
const mockNotify = { success: vi.fn(), error: vi.fn(), info: vi.fn(), loading: vi.fn(), dismiss: vi.fn() };

vi.mock("@/api/admin", () => ({
  documents: mockDocuments,
  groups: mockGroups,
}));
vi.mock("@/lib/notify", () => ({ notify: mockNotify }));

const { UploadPage } = await import("./UploadPage");

(globalThis as typeof globalThis & { IS_REACT_ACT_ENVIRONMENT?: boolean }).IS_REACT_ACT_ENVIRONMENT = true;

function buttonByText(scope: Element, text: string): HTMLButtonElement | undefined {
  return [...scope.querySelectorAll("button")].find((btn) => btn.textContent?.trim() === text);
}

async function pickIssuedDate(scope: Element) {
  const trigger = scope.querySelector<HTMLButtonElement>('button[aria-label="Ngày ban hành"]')!;
  await act(async () => {
    trigger.click();
  });
  const dayBtn = document.body.querySelector<HTMLButtonElement>('[data-slot="calendar"] button[data-day]')!;
  await act(async () => {
    dayBtn.click();
  });
}

async function chooseFile(scope: Element, file: File) {
  const fileInput = scope.querySelector<HTMLInputElement>('input[type="file"]')!;
  await act(async () => {
    Object.defineProperty(fileInput, "files", { value: [file], configurable: true });
    fileInput.dispatchEvent(new Event("change", { bubbles: true }));
  });
}

describe("UploadPage", () => {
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
    window.history.replaceState(null, "", "/admin/documents/new");
    mockGroups.list.mockResolvedValue([
      { id: "g1", name: "Đào tạo", department: "Phòng Đào tạo", contact: null, is_default: true, is_enabled: true },
    ]);
    container = document.createElement("div");
    document.body.appendChild(container);
    root = createRoot(container);
  });

  afterEach(() => {
    act(() => root.unmount());
    container.remove();
    window.history.replaceState(null, "", "/");
  });

  it("tải lên chỉ lưu tệp và thông tin, không trích xuất hay lập chỉ mục", async () => {
    mockDocuments.store.mockResolvedValue({ id: "doc-1", dataset_id: "g1", status: "processing" });

    await act(async () => {
      root.render(<UploadPage />);
    });
    await vi.waitFor(() =>
      expect(container.querySelector('[aria-label="Nhóm tri thức"]')?.textContent).toContain("Đào tạo")
    );
    expect(container.textContent).toContain("bấm Trích xuất tài liệu");
    expect(container.querySelector('[aria-label="Bộ trích xuất"]')).toBeNull();

    const file = new File(["pdf"], "quy-che.pdf");
    await chooseFile(container, file);
    await pickIssuedDate(container);
    await act(async () => {
      container.querySelector("form")!.requestSubmit();
    });

    await vi.waitFor(() => expect(window.location.pathname).toBe("/admin/groups/g1"));
    expect(mockDocuments.store).toHaveBeenCalledWith(
      file,
      "g1",
      expect.objectContaining({
        title: "quy-che",
        is_official: true,
        issued_date: expect.stringMatching(/^\d{4}-\d{2}-\d{2}$/),
        audiences: [],
      })
    );
    expect(mockDocuments.upload).not.toHaveBeenCalled();
    expect(mockDocuments.chunk).not.toHaveBeenCalled();
    expect(mockDocuments.parsers).not.toHaveBeenCalled();
    expect(mockNotify.success).toHaveBeenCalledWith(
      "Đã tải lên tài liệu",
      "Bấm Trích xuất tài liệu khi muốn trích xuất nội dung."
    );
  });

  it("lỗi lưu tệp hiện trên form và không chuyển trang", async () => {
    mockDocuments.store.mockRejectedValue(new ApiError({ status: 409, detail: "Nhóm đã có tài liệu “quy-che.pdf”." }));

    await act(async () => {
      root.render(<UploadPage />);
    });
    await vi.waitFor(() =>
      expect(container.querySelector('[aria-label="Nhóm tri thức"]')?.textContent).toContain("Đào tạo")
    );

    await chooseFile(container, new File(["pdf"], "quy-che.pdf"));
    await pickIssuedDate(container);
    await act(async () => {
      container.querySelector("form")!.requestSubmit();
    });

    const alert = await vi.waitFor(() => {
      const el = container.querySelector('[role="alert"]');
      expect(el).not.toBeNull();
      return el!;
    });
    expect(alert.textContent).toContain("Nhóm đã có tài liệu");
    expect(window.location.pathname).toBe("/admin/documents/new");
    expect(buttonByText(container, "Tải lên")).toBeTruthy();
  });

  it("mở từ trong một nhóm thì chọn sẵn nhóm đó", async () => {
    mockGroups.list.mockResolvedValue([
      { id: "g1", name: "Đào tạo", department: "Phòng Đào tạo", contact: null, is_default: true, is_enabled: true },
      { id: "g2", name: "Học phí", department: "Phòng Tài chính", contact: null, is_default: false, is_enabled: true },
    ]);
    mockDocuments.store.mockResolvedValue({ id: "doc-g2", dataset_id: "g2", status: "processing" });

    await act(async () => {
      root.render(<UploadPage group="g2" />);
    });
    await vi.waitFor(() =>
      expect(container.querySelector('[aria-label="Nhóm tri thức"]')?.textContent).toContain("Học phí")
    );

    const file = new File(["pdf"], "bieu-phi.pdf");
    await chooseFile(container, file);
    await pickIssuedDate(container);
    await act(async () => {
      container.querySelector("form")!.requestSubmit();
    });

    await vi.waitFor(() => expect(mockDocuments.store).toHaveBeenCalledWith(file, "g2", expect.anything()));
    expect(window.location.pathname).toBe("/admin/groups/g2");
  });

  it("?group= trỏ tới nhóm đã xóa thì không giữ ID cũ mà chọn nhóm còn tồn tại", async () => {
    mockGroups.list.mockResolvedValue([
      { id: "g1", name: "Đào tạo", department: "Phòng Đào tạo", contact: null, is_default: true, is_enabled: true },
    ]);
    mockDocuments.store.mockResolvedValue({ id: "doc-g1", dataset_id: "g1", status: "processing" });

    await act(async () => {
      root.render(<UploadPage group="nhom-da-xoa" />);
    });
    await vi.waitFor(() =>
      expect(container.querySelector('[aria-label="Nhóm tri thức"]')?.textContent).toContain("Đào tạo")
    );

    const file = new File(["pdf"], "quy-che.pdf");
    await chooseFile(container, file);
    await pickIssuedDate(container);
    await act(async () => {
      container.querySelector("form")!.requestSubmit();
    });

    await vi.waitFor(() => expect(mockDocuments.store).toHaveBeenCalledWith(file, "g1", expect.anything()));
  });
});
