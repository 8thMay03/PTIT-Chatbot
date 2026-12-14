import { act } from "react";
import { createRoot, type Root } from "react-dom/client";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { ApiError } from "@/api/errors";

const mockDocuments = {
  parsers: vi.fn(),
  upload: vi.fn(),
  store: vi.fn(),
  parse: vi.fn(),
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

async function chooseFiles(scope: Element, picked: File[]) {
  const fileInput = scope.querySelector<HTMLInputElement>('input[type="file"]')!;
  await act(async () => {
    Object.defineProperty(fileInput, "files", { value: picked, configurable: true });
    fileInput.dispatchEvent(new Event("change", { bubbles: true }));
  });
  // Effect hỏi bộ trích xuất rồi setState ở microtask sau.
  await act(async () => {
    await Promise.resolve();
    await Promise.resolve();
  });
}

async function submit(scope: Element) {
  await act(async () => {
    scope.querySelector("form")!.requestSubmit();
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
    mockDocuments.parse.mockResolvedValue({ id: "job-1", status: "succeeded" });
    mockDocuments.metadata.mockResolvedValue({ is_scanned: false });
    mockDocuments.parsers.mockImplementation(async (fileName: string) => {
      const lower = fileName.toLowerCase();
      if (lower.endsWith(".md") || lower.endsWith(".txt")) {
        return { parsers: [{ name: "text", is_default: true }] };
      }
      return { parsers: [{ name: "docling", is_default: true }] };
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

  async function renderPage(props: { group?: string | null } = {}, expectedGroup = "Đào tạo") {
    await act(async () => {
      root.render(<UploadPage {...props} />);
    });
    await vi.waitFor(() =>
      expect(container.querySelector('[aria-label="Nhóm tri thức"]')?.textContent).toContain(expectedGroup)
    );
  }

  it("dòng hướng dẫn không nói bản scan dừng ở bước kiểm tra", async () => {
    await renderPage();
    const intro = container.querySelector("h1")!.nextElementSibling!;
    expect(intro.textContent).toContain("trích xuất nội dung và lập chỉ mục");
    expect(intro.textContent).not.toMatch(/dừng ở bước kiểm tra/);
  });

  it("tải lên lưu tệp rồi tự trích xuất, không cần bấm Trích xuất", async () => {
    mockDocuments.store.mockResolvedValue({ id: "doc-1", dataset_id: "g1", status: "processing" });

    await renderPage();
    expect(container.querySelector('[aria-label="Bộ trích xuất"]')).toBeNull();

    const file = new File(["pdf"], "quy-che.pdf");
    await chooseFiles(container, [file]);
    await pickIssuedDate(container);
    await submit(container);

    await vi.waitFor(() => expect(window.location.pathname).toBe("/admin/groups/g1"));
    expect(mockDocuments.store).toHaveBeenCalledWith(
      file,
      "g1",
      expect.objectContaining({
        title: "quy-che",
        is_official: true,
        issued_date: expect.stringMatching(/^\d{4}-\d{2}-\d{2}$/),
        audiences: [],
      }),
      undefined
    );
    expect(mockDocuments.parse).toHaveBeenCalledWith("doc-1", "docling");
    expect(mockDocuments.upload).not.toHaveBeenCalled();
    expect(mockDocuments.chunk).not.toHaveBeenCalled();
    expect(mockNotify.success).toHaveBeenCalledWith("Đã tải lên tài liệu");
  });

  it("bản scan sau khi trích xuất kết thúc ở trạng thái xong và không sang trang kiểm tra", async () => {
    mockDocuments.store.mockResolvedValue({ id: "doc-scan", dataset_id: "g1", status: "processing" });
    mockDocuments.metadata.mockResolvedValue({ is_scanned: true });

    await renderPage();
    await chooseFiles(container, [new File(["pdf"], "scan.pdf")]);
    await pickIssuedDate(container);
    await submit(container);

    await vi.waitFor(() => {
      expect(window.location.pathname).toBe("/admin/groups/g1");
      const row = [...container.querySelectorAll("li")].find((li) => li.textContent?.includes("scan.pdf"));
      expect(row?.textContent).toContain("Đã xong");
    });
    expect(window.location.pathname).not.toContain("/review");
    expect(mockNotify.success).toHaveBeenCalledWith("Đã tải lên tài liệu");
  });

  it("lô nhiều tệp có bản scan không rẽ sang trang kiểm tra giữa chừng", async () => {
    mockDocuments.store
      .mockResolvedValueOnce({ id: "doc-scan", dataset_id: "g1", status: "processing" })
      .mockResolvedValueOnce({ id: "doc-text", dataset_id: "g1", status: "processing" });
    mockDocuments.metadata
      .mockResolvedValueOnce({ is_scanned: true })
      .mockResolvedValueOnce({ is_scanned: false });

    await renderPage();
    const scan = new File(["pdf"], "scan.pdf");
    const text = new File(["pdf"], "quy-che.pdf");
    await chooseFiles(container, [scan, text]);
    await pickIssuedDate(container);
    await submit(container);

    await vi.waitFor(() => expect(window.location.pathname).toBe("/admin/groups/g1"));
    expect(window.location.pathname).not.toContain("/review");
    expect(mockDocuments.parse).toHaveBeenNthCalledWith(1, "doc-scan", "docling");
    expect(mockDocuments.parse).toHaveBeenNthCalledWith(2, "doc-text", "docling");
    expect(mockNotify.success).toHaveBeenCalledWith("Đã tải lên 2/2 tệp");
    for (const name of ["scan.pdf", "quy-che.pdf"]) {
      const row = [...container.querySelectorAll("li")].find((li) => li.textContent?.includes(name));
      expect(row?.textContent).toContain("Đã xong");
      expect(row?.textContent).not.toContain("Cần kiểm tra nội dung");
    }
  });

  it("để trống cờ bản scan thì không gửi, để bước trích xuất tự nhận diện", async () => {
    mockDocuments.store.mockResolvedValue({ id: "doc-1", dataset_id: "g1", status: "processing" });

    await renderPage();
    await chooseFiles(container, [new File(["pdf"], "quy-che.pdf")]);
    await pickIssuedDate(container);
    await submit(container);

    await vi.waitFor(() => {
      const metadata = mockDocuments.store.mock.calls[0][2] as Record<string, unknown>;
      expect(metadata).not.toHaveProperty("is_scanned");
    });
  });

  it("bật cờ bản scan thì gửi lựa chọn đặt tay khi tải lên", async () => {
    mockDocuments.store.mockResolvedValue({ id: "doc-1", dataset_id: "g1", status: "processing" });

    await renderPage();
    await chooseFiles(container, [new File(["pdf"], "quy-che.pdf")]);
    await pickIssuedDate(container);
    const toggle = container.querySelector<HTMLButtonElement>('[aria-label="Bản scan (cần OCR)"]')!;
    await act(async () => {
      toggle.click();
    });
    await submit(container);

    await vi.waitFor(() =>
      expect(mockDocuments.store).toHaveBeenCalledWith(
        expect.any(File),
        "g1",
        expect.objectContaining({ is_scanned: true }),
        undefined
      )
    );
  });

  it("lỗi lưu tệp hiện trên form và không chuyển trang", async () => {
    mockDocuments.store.mockRejectedValue(new ApiError({ status: 409, detail: "Nhóm đã có tài liệu “quy-che.pdf”." }));

    await renderPage();
    await chooseFiles(container, [new File(["pdf"], "quy-che.pdf")]);
    await pickIssuedDate(container);
    await submit(container);

    const alert = await vi.waitFor(() => {
      const el = container.querySelector('[role="alert"]');
      expect(el).not.toBeNull();
      return el!;
    });
    expect(alert.textContent).toContain("Nhóm đã có tài liệu");
    expect(window.location.pathname).toBe("/admin/documents/new");
    expect(mockDocuments.parse).not.toHaveBeenCalled();
    expect(buttonByText(container, "Tải lên")).toBeTruthy();
  });

  it("trích xuất lỗi thì tệp đã lưu và quay về danh sách nhóm kèm hướng dẫn thử lại", async () => {
    mockDocuments.store.mockResolvedValue({ id: "doc-1", dataset_id: "g1", status: "processing" });
    mockDocuments.parse.mockResolvedValue({ id: "job-1", status: "failed", error: "Không đọc được tệp." });

    await renderPage();
    await chooseFiles(container, [new File(["pdf"], "quy-che.pdf")]);
    await pickIssuedDate(container);
    await submit(container);

    await vi.waitFor(() => expect(window.location.pathname).toBe("/admin/groups/g1"));
    expect(mockNotify.error).toHaveBeenCalledWith(
      "Đã lưu tệp nhưng trích xuất lỗi",
      expect.stringContaining("Không đọc được tệp.")
    );
  });

  it("mở từ trong một nhóm thì chọn sẵn nhóm đó", async () => {
    mockGroups.list.mockResolvedValue([
      { id: "g1", name: "Đào tạo", department: "Phòng Đào tạo", contact: null, is_default: true, is_enabled: true },
      { id: "g2", name: "Học phí", department: "Phòng Tài chính", contact: null, is_default: false, is_enabled: true },
    ]);
    mockDocuments.store.mockResolvedValue({ id: "doc-g2", dataset_id: "g2", status: "processing" });

    await renderPage({ group: "g2" }, "Học phí");

    const file = new File(["pdf"], "bieu-phi.pdf");
    await chooseFiles(container, [file]);
    await pickIssuedDate(container);
    await submit(container);

    await vi.waitFor(() => expect(mockDocuments.store).toHaveBeenCalledWith(file, "g2", expect.anything(), undefined));
    expect(window.location.pathname).toBe("/admin/groups/g2");
  });

  it("?group= trỏ tới nhóm đã xóa thì không giữ ID cũ mà chọn nhóm còn tồn tại", async () => {
    mockDocuments.store.mockResolvedValue({ id: "doc-g1", dataset_id: "g1", status: "processing" });

    await renderPage({ group: "nhom-da-xoa" });

    const file = new File(["pdf"], "quy-che.pdf");
    await chooseFiles(container, [file]);
    await pickIssuedDate(container);
    await submit(container);

    await vi.waitFor(() => expect(mockDocuments.store).toHaveBeenCalledWith(file, "g1", expect.anything(), undefined));
  });

  it("nhận tệp Markdown (.md) và văn bản (.txt), gửi đi như PDF/DOCX", async () => {
    mockDocuments.store
      .mockResolvedValueOnce({ id: "doc-md", dataset_id: "g1", status: "processing" })
      .mockResolvedValueOnce({ id: "doc-txt", dataset_id: "g1", status: "processing" });

    await renderPage();
    const md = new File(["# Quy chế"], "quy-che.md");
    const txt = new File(["Ghi chú"], "ghi-chu.txt");
    await chooseFiles(container, [md, txt]);
    expect(container.textContent).not.toContain("Không hỗ trợ");

    await pickIssuedDate(container);
    await submit(container);

    await vi.waitFor(() => expect(mockDocuments.store).toHaveBeenCalledTimes(2));
    expect(mockDocuments.store).toHaveBeenNthCalledWith(1, md, "g1", expect.anything(), undefined);
    expect(mockDocuments.store).toHaveBeenNthCalledWith(2, txt, "g1", expect.anything(), undefined);
    expect(mockDocuments.parse).toHaveBeenNthCalledWith(1, "doc-md", "text");
    expect(mockDocuments.parse).toHaveBeenNthCalledWith(2, "doc-txt", "text");
    expect(container.querySelector('[aria-label="Bộ trích xuất"]')).toBeNull();
  });

  it("PDF có LlamaParse thì hiện bộ trích xuất và gửi lựa chọn mặc định", async () => {
    mockDocuments.parsers.mockResolvedValue({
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
    mockDocuments.store.mockResolvedValue({ id: "doc-1", dataset_id: "g1", status: "processing" });

    await renderPage();
    await chooseFiles(container, [new File(["pdf"], "quy-che.pdf")]);

    const picker = await vi.waitFor(() => container.querySelector('[aria-label="Bộ trích xuất"]'));
    expect(picker?.textContent).toContain("Docling");
    expect(mockDocuments.parsers).toHaveBeenCalledWith("quy-che.pdf", expect.anything());

    await pickIssuedDate(container);
    await submit(container);

    await vi.waitFor(() => expect(mockDocuments.parse).toHaveBeenCalledWith("doc-1", "docling"));
  });

  it("bộ mặc định là LlamaParse thì tải lên gửi kèm chế độ", async () => {
    mockDocuments.parsers.mockResolvedValue({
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
    mockDocuments.store.mockResolvedValue({ id: "doc-1", dataset_id: "g1", status: "processing" });

    await renderPage();
    await chooseFiles(container, [new File(["pdf"], "quy-che.pdf")]);

    const tier = await vi.waitFor(() => container.querySelector('[aria-label="Chế độ trích xuất"]'));
    expect(tier?.textContent).toContain("Agentic");

    await pickIssuedDate(container);
    await submit(container);

    await vi.waitFor(() => expect(mockDocuments.parse).toHaveBeenCalledWith("doc-1", "llamaparse:agentic"));
  });

  it("cùng lượt có Markdown thì tệp đó vẫn đọc trực tiếp", async () => {
    mockDocuments.parsers.mockImplementation(async (fileName: string) => {
      if (fileName.toLowerCase().endsWith(".pdf")) {
        return {
          parsers: [
            {
              name: "llamaparse",
              is_default: true,
              variants: ["fast", "cost_effective"],
              default_variant: "cost_effective",
            },
            { name: "docling", is_default: false },
          ],
        };
      }
      return { parsers: [{ name: "text", is_default: true }] };
    });
    mockDocuments.store
      .mockResolvedValueOnce({ id: "doc-pdf", dataset_id: "g1", status: "processing" })
      .mockResolvedValueOnce({ id: "doc-md", dataset_id: "g1", status: "processing" });

    await renderPage();
    const pdf = new File(["pdf"], "quy-che.pdf");
    const md = new File(["# Quy chế"], "ghi-chu.md");
    await chooseFiles(container, [pdf, md]);

    await vi.waitFor(() => expect(container.textContent).toContain("không dùng bộ trích xuất đang chọn"));
    expect(container.textContent).toContain("ghi-chu.md");

    await pickIssuedDate(container);
    await submit(container);

    await vi.waitFor(() => expect(mockDocuments.parse).toHaveBeenCalledTimes(2));
    expect(mockDocuments.parse).toHaveBeenNthCalledWith(1, "doc-pdf", "llamaparse:cost_effective");
    expect(mockDocuments.parse).toHaveBeenNthCalledWith(2, "doc-md", "text");
  });

  it("nhiều tệp: tệp sai định dạng bị đánh dấu và không gửi, mỗi tệp một tài liệu theo tên tệp", async () => {
    mockDocuments.store
      .mockResolvedValueOnce({ id: "doc-a", dataset_id: "g1", status: "processing" })
      .mockResolvedValueOnce({ id: "doc-b", dataset_id: "g1", status: "processing" });

    await renderPage();
    const a = new File(["pdf"], "quy-che.pdf");
    const bad = new File(["xlsx"], "bang-diem.xlsx");
    const b = new File(["docx"], "hoc-bong.docx");
    await chooseFiles(container, [a, bad, b]);

    expect(container.querySelector('input[placeholder^="Ví dụ"]')).toBeNull();
    expect(container.textContent).toContain("Mỗi tệp lấy tên văn bản theo tên tệp.");
    expect(container.textContent).toContain("bang-diem.xlsx");
    expect(container.textContent).toContain("Không hỗ trợ");

    await pickIssuedDate(container);
    await submit(container);

    await vi.waitFor(() => expect(window.location.pathname).toBe("/admin/groups/g1"));
    expect(mockDocuments.store).toHaveBeenCalledTimes(2);
    expect(mockDocuments.store).toHaveBeenNthCalledWith(1, a, "g1", expect.objectContaining({ title: "quy-che" }), undefined);
    expect(mockDocuments.store).toHaveBeenNthCalledWith(2, b, "g1", expect.objectContaining({ title: "hoc-bong" }), undefined);
    expect(mockNotify.success).toHaveBeenCalledWith("Đã tải lên 2/2 tệp");
  });

  it("nhiều tệp: một tệp lỗi hiện lỗi đúng dòng, ở lại trang và chỉ còn tệp lỗi để thử lại", async () => {
    mockDocuments.store
      .mockResolvedValueOnce({ id: "doc-a", dataset_id: "g1", status: "processing" })
      .mockRejectedValueOnce(new ApiError({ status: 409, detail: "Nhóm đã có tài liệu “hoc-bong.pdf”." }));

    await renderPage();
    await chooseFiles(container, [new File(["pdf"], "quy-che.pdf"), new File(["pdf"], "hoc-bong.pdf")]);
    await pickIssuedDate(container);
    await submit(container);

    await vi.waitFor(() => expect(container.textContent).toContain("hoc-bong.pdf: Nhóm đã có tài liệu"));
    expect(window.location.pathname).toBe("/admin/documents/new");
    expect(mockNotify.error).toHaveBeenCalledWith("Một số tệp chưa tải lên được", "Đã tải lên 1/2 tệp.");
    expect(container.textContent).not.toContain("quy-che.pdf");
  });
});
