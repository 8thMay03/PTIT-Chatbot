import { act } from "react";
import { createRoot, type Root } from "react-dom/client";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { ApiError } from "@/api/errors";

const mockDocuments = {
  parsers: vi.fn(),
  upload: vi.fn(),
  job: vi.fn(),
  metadata: vi.fn(),
  updateMetadata: vi.fn(),
  chunk: vi.fn(),
  remove: vi.fn(),
};
const mockGroups = {
  list: vi.fn(),
};

vi.mock("@/api/admin", () => ({
  documents: mockDocuments,
  groups: mockGroups,
}));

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
    mockDocuments.metadata.mockResolvedValue({ is_scanned: false });
    mockDocuments.parsers.mockResolvedValue({ parsers: [{ name: "docling", is_default: true }] });
    container = document.createElement("div");
    document.body.appendChild(container);
    root = createRoot(container);
  });

  afterEach(() => {
    act(() => root.unmount());
    container.remove();
    window.history.replaceState(null, "", "/");
  });

  it("chunk lỗi 503 hiện khung đỏ trong tiến trình, dừng spinner và cho phép thử lại lập chỉ mục", async () => {
    mockDocuments.upload.mockResolvedValue({ id: "j1", status: "succeeded", document_id: "doc-503" });
    mockDocuments.updateMetadata.mockResolvedValue({});
    mockDocuments.chunk
      .mockRejectedValueOnce(
        new ApiError({
          status: 503,
          detail: "Mô hình nhúng chưa sẵn sàng: Mô hình nhúng trả vector 1024 chiều nhưng VECTOR_DIM=1536.",
        })
      )
      .mockResolvedValueOnce({ id: "doc-503", status: "active" });

    await act(async () => {
      root.render(<UploadPage />);
    });
    await vi.waitFor(() =>
      expect(container.querySelector('[aria-label="Nhóm tri thức"]')?.textContent).toContain("Đào tạo")
    );

    const fileInput = container.querySelector<HTMLInputElement>('input[type="file"]')!;
    const file = new File(["docx"], "so-tay.docx");
    await act(async () => {
      Object.defineProperty(fileInput, "files", { value: [file], configurable: true });
      fileInput.dispatchEvent(new Event("change", { bubbles: true }));
    });

    await pickIssuedDate(container);

    await act(async () => {
      container.querySelector("form")!.requestSubmit();
    });

    const alert = await vi.waitFor(() => {
      const el = container.querySelector('.steps [role="alert"]');
      expect(el).not.toBeNull();
      return el!;
    });
    expect(alert.textContent).toContain(
      "Mô hình nhúng chưa sẵn sàng: Mô hình nhúng trả vector 1024 chiều nhưng VECTOR_DIM=1536."
    );
    expect(alert.textContent).toContain("Tài liệu đã được lưu ở trạng thái Chờ kiểm tra. Có thể thử lại sau khi khắc phục.");
    expect(alert.textContent).not.toContain("quá tải");
    expect(alert.textContent).not.toContain("hết thời gian chờ");
    expect(container.textContent).not.toContain("đang nhúng lô");
    expect(container.textContent).not.toContain("Có thể rời trang");
    expect(container.querySelectorAll('.steps [data-step-badge="running"]')).toHaveLength(0);
    expect(container.querySelectorAll('.steps [data-step-badge="failed"]')).toHaveLength(2);
    expect(buttonByText(container, "Xóa tài liệu")).toBeTruthy();

    const retryBtn = buttonByText(container, "Thử lại lập chỉ mục")!;
    await act(async () => {
      retryBtn.click();
    });

    await vi.waitFor(() => expect(window.location.pathname).toBe("/admin/documents/doc-503"));
    expect(mockDocuments.chunk).toHaveBeenCalledTimes(2);
    expect(mockDocuments.chunk).toHaveBeenLastCalledWith("doc-503");
  });

  it("nút Xóa tài liệu ở lỗi lập chỉ mục xóa tài liệu và reset bảng tiến trình", async () => {
    mockDocuments.upload.mockResolvedValue({ id: "j1", status: "succeeded", document_id: "doc-del" });
    mockDocuments.updateMetadata.mockResolvedValue({});
    mockDocuments.chunk.mockRejectedValueOnce(new ApiError({ status: 500, detail: "Lỗi server" }));
    mockDocuments.remove.mockResolvedValue({});

    await act(async () => {
      root.render(<UploadPage />);
    });
    await vi.waitFor(() =>
      expect(container.querySelector('[aria-label="Nhóm tri thức"]')?.textContent).toContain("Đào tạo")
    );

    const fileInput = container.querySelector<HTMLInputElement>('input[type="file"]')!;
    await act(async () => {
      Object.defineProperty(fileInput, "files", { value: [new File(["x"], "a.pdf")], configurable: true });
      fileInput.dispatchEvent(new Event("change", { bubbles: true }));
    });
    await pickIssuedDate(container);

    await act(async () => {
      container.querySelector("form")!.requestSubmit();
    });

    await vi.waitFor(() => expect(container.querySelector('.steps [role="alert"]')).not.toBeNull());
    await act(async () => {
      buttonByText(container, "Xóa tài liệu")!.click();
    });

    await vi.waitFor(() => expect(mockDocuments.remove).toHaveBeenCalledWith("doc-del"));
    await vi.waitFor(() => expect(container.querySelector(".steps")).toBeNull());
  });

  it("F3: lỗi lưu thông tin đánh dấu bước lỗi và cho Thử lại chỉ gửi lại metadata rồi lập chỉ mục", async () => {
    mockDocuments.upload.mockResolvedValue({ id: "j1", status: "succeeded", document_id: "doc-meta" });
    mockDocuments.updateMetadata
      .mockRejectedValueOnce(new ApiError({ status: 500, detail: "Lỗi ghi siêu dữ liệu" }))
      .mockResolvedValueOnce({ id: "doc-meta", is_scanned: false });
    mockDocuments.chunk.mockResolvedValue({ id: "doc-meta", status: "active" });

    await act(async () => {
      root.render(<UploadPage />);
    });
    await vi.waitFor(() =>
      expect(container.querySelector('[aria-label="Nhóm tri thức"]')?.textContent).toContain("Đào tạo")
    );

    const fileInput = container.querySelector<HTMLInputElement>('input[type="file"]')!;
    await act(async () => {
      Object.defineProperty(fileInput, "files", { value: [new File(["x"], "quy-dinh.pdf")], configurable: true });
      fileInput.dispatchEvent(new Event("change", { bubbles: true }));
    });
    await pickIssuedDate(container);

    await act(async () => {
      container.querySelector("form")!.requestSubmit();
    });

    const alert = await vi.waitFor(() => {
      const el = container.querySelector('.steps [role="alert"]');
      expect(el).not.toBeNull();
      return el!;
    });
    expect(alert.textContent).toContain("Lỗi ghi siêu dữ liệu");
    expect(container.querySelector('.steps [data-step-badge="failed"]')).not.toBeNull();
    expect(buttonByText(container, "Xóa tài liệu")).toBeTruthy();

    const retryBtn = buttonByText(container, "Thử lại")!;
    await act(async () => {
      retryBtn.click();
    });

    await vi.waitFor(() => expect(window.location.pathname).toBe("/admin/documents/doc-meta"));
    expect(mockDocuments.upload).toHaveBeenCalledTimes(1);
    expect(mockDocuments.updateMetadata).toHaveBeenCalledTimes(2);
    expect(mockDocuments.chunk).toHaveBeenCalledTimes(1);
    expect(mockDocuments.chunk).toHaveBeenCalledWith("doc-meta");
  });

  it("có từ hai bộ trích xuất thì hiện ô chọn, tải lên gửi kèm bộ đang chọn (mặc định Docling)", async () => {    mockDocuments.parsers.mockResolvedValue({
      parsers: [
        { name: "docling", is_default: true },
        { name: "llamaparse", is_default: false, variants: ["fast", "cost_effective"], default_variant: "cost_effective" },
      ],
    });
    mockDocuments.upload.mockResolvedValue({ id: "j1", status: "succeeded", document_id: "doc-1" });
    mockDocuments.updateMetadata.mockResolvedValue({});
    mockDocuments.chunk.mockResolvedValue({ id: "doc-1", status: "active" });

    await act(async () => {
      root.render(<UploadPage />);
    });
    await vi.waitFor(() =>
      expect(container.querySelector('[aria-label="Nhóm tri thức"]')?.textContent).toContain("Đào tạo")
    );
    expect(container.querySelector('[aria-label="Bộ trích xuất"]')).toBeNull();

    const fileInput = container.querySelector<HTMLInputElement>('input[type="file"]')!;
    const file = new File(["pdf"], "quy-che.pdf");
    await act(async () => {
      Object.defineProperty(fileInput, "files", { value: [file], configurable: true });
      fileInput.dispatchEvent(new Event("change", { bubbles: true }));
    });

    const picker = await vi.waitFor(() => container.querySelector('[aria-label="Bộ trích xuất"]')!);
    expect(mockDocuments.parsers).toHaveBeenCalledWith("quy-che.pdf", expect.anything());
    expect(picker.textContent).toContain("Docling");
    expect(container.textContent).toContain("Chạy trên máy chủ, miễn phí");

    await pickIssuedDate(container);
    await act(async () => {
      container.querySelector("form")!.requestSubmit();
    });
    await vi.waitFor(() => expect(mockDocuments.upload).toHaveBeenCalledWith(file, "g1", "docling"));
  });

  it("mở từ trong một nhóm thì chọn sẵn nhóm đó thay cho nhóm mặc định", async () => {
    mockGroups.list.mockResolvedValue([
      { id: "g1", name: "Đào tạo", department: "Phòng Đào tạo", contact: null, is_default: true, is_enabled: true },
      { id: "g2", name: "Học phí", department: "Phòng Tài chính", contact: null, is_default: false, is_enabled: true },
    ]);
    mockDocuments.upload.mockResolvedValue({ id: "j1", status: "succeeded", document_id: "doc-g2" });
    mockDocuments.updateMetadata.mockResolvedValue({});
    mockDocuments.chunk.mockResolvedValue({ id: "doc-g2", status: "active" });

    await act(async () => {
      root.render(<UploadPage group="g2" />);
    });
    await vi.waitFor(() =>
      expect(container.querySelector('[aria-label="Nhóm tri thức"]')?.textContent).toContain("Học phí")
    );

    const fileInput = container.querySelector<HTMLInputElement>('input[type="file"]')!;
    const file = new File(["pdf"], "bieu-phi.pdf");
    act(() => {
      Object.defineProperty(fileInput, "files", { value: [file], configurable: true });
      fileInput.dispatchEvent(new Event("change", { bubbles: true }));
    });
    await pickIssuedDate(container);
    await act(async () => {
      container.querySelector("form")!.requestSubmit();
    });

    await vi.waitFor(() => expect(mockDocuments.upload).toHaveBeenCalledWith(file, "g2", "docling"));
  });
});
