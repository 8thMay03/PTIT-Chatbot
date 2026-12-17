import { act } from "react";
import { createRoot, type Root } from "react-dom/client";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

const mockDocuments = {
  metadata: vi.fn(),
  chunks: vi.fn(),
  markdown: vi.fn(),
  saveMarkdown: vi.fn(),
  documentParsers: vi.fn().mockResolvedValue({ parsers: [] }),
  parse: vi.fn(),
  jobs: vi.fn().mockResolvedValue({ jobs: [] }),
  job: vi.fn(),
  chunk: vi.fn(),
  fileUrl: (docId: string) => `/api/documents/${docId}/file?inline=true`,
  downloadUrl: (docId: string) => `/api/documents/${docId}/file`,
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

describe("DocumentPage", () => {
  let container: HTMLDivElement;
  let root: Root;

  beforeEach(() => {
    vi.clearAllMocks();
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
    mockDocuments.markdown.mockResolvedValue({
      document_id: "doc1",
      text: "# Quy chế đào tạo\n\nĐiều 1. **Phạm vi** áp dụng.",
      content_hash: "h1",
      status: "active",
    });
    // Khung "Bản gốc" tải tệp qua fetch: chặn mạng thật trong test.
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(new Response(null, { status: 200 })));
    container = document.createElement("div");
    document.body.appendChild(container);
    root = createRoot(container);
  });

  afterEach(() => {
    act(() => root.unmount());
    container.remove();
    vi.unstubAllGlobals();
    window.history.replaceState(null, "", "/");
  });

  it("chia màn chi tiết thành 2 phần: bản gốc bên trái, các đoạn render markdown bên phải", async () => {
    await act(async () => {
      root.render(<DocumentPage id="doc1" />);
    });

    const panels = await vi.waitFor(() => {
      const el = container.querySelector(".grid.xl\\:grid-cols-2");
      expect(el).not.toBeNull();
      return el!;
    });
    const [rawPanel, chunkPanel] = [...panels.children];

    // Nửa trái: bản gốc PDF nhúng bằng iframe tới URL inline của tài liệu.
    expect(rawPanel.textContent).toContain("Bản gốc");
    const frame = rawPanel.querySelector("iframe")!;
    expect(frame.getAttribute("src")).toBe("/api/documents/doc1/file?inline=true");

    // Nửa phải: danh sách đoạn, mỗi đoạn render markdown (không phải text thô).
    expect(chunkPanel.textContent).toContain("Theo Điều, Khoản (1)");
    expect(chunkPanel.querySelector("h5")?.textContent).toContain("Điều 1. Phạm vi");
    expect(chunkPanel.querySelector("strong")?.textContent).toBe("sinh viên chính quy");
    expect(chunkPanel.textContent).not.toContain("#####");
  });

  it("nửa trái chuyển giữa Bản gốc và Markdown, render markdown đã trích xuất", async () => {
    await act(async () => {
      root.render(<DocumentPage id="doc1" />);
    });

    const panel = await vi.waitFor(() => {
      const el = container.querySelector(".grid.xl\\:grid-cols-2");
      expect(el).not.toBeNull();
      return el!;
    });
    const rawPanel = panel.children[0];

    // Mặc định xem bản gốc: có iframe, chưa gọi API markdown.
    expect(rawPanel.querySelector("iframe")).not.toBeNull();
    expect(mockDocuments.markdown).not.toHaveBeenCalled();

    const markdownTab = [...rawPanel.querySelectorAll("button")].find((btn) => btn.textContent?.trim() === "Markdown")!;
    expect(markdownTab).toBeTruthy();
    await act(async () => {
      markdownTab.dispatchEvent(new MouseEvent("mousedown", { bubbles: true, cancelable: true, button: 0 }));
    });

    await vi.waitFor(() => expect(rawPanel.querySelector('[data-testid="markdown-body"]')).not.toBeNull());
    expect(mockDocuments.markdown).toHaveBeenCalledWith("doc1", expect.anything());
    // Markdown render thành thẻ, không lộ cú pháp; iframe bản gốc đã bị gỡ.
    const body = rawPanel.querySelector('[data-testid="markdown-body"]')!;
    expect(body.querySelector("h1")?.textContent).toBe("Quy chế đào tạo");
    expect(body.querySelector("strong")?.textContent).toBe("Phạm vi");
    expect(body.textContent).not.toContain("# Quy chế");
    expect(rawPanel.querySelector("iframe")).toBeNull();
    expect(rawPanel.textContent).toContain("Markdown trích xuất");
    expect(rawPanel.textContent).toContain("đây là nội dung bước chia đoạn đọc");
    // Nút tải Markdown chỉ nằm ở menu hàng của danh sách, không có ở trang chi tiết.
    expect(rawPanel.querySelector('a[href*="/markdown/download"]')).toBeNull();

    // Quay lại bản gốc: iframe trở lại, không gọi lại API.
    const originalTab = [...rawPanel.querySelectorAll("button")].find((btn) => btn.textContent?.trim() === "Bản gốc")!;
    await act(async () => {
      originalTab.dispatchEvent(new MouseEvent("mousedown", { bubbles: true, cancelable: true, button: 0 }));
    });
    await vi.waitFor(() => expect(rawPanel.querySelector("iframe")).not.toBeNull());
    expect(mockDocuments.markdown).toHaveBeenCalledTimes(1);
  });

  async function openMarkdown() {
    await act(async () => {
      root.render(<DocumentPage id="doc1" />);
    });
    const markdownTab = await vi.waitFor(() => {
      const el = [...container.querySelectorAll("button")].find((btn) => btn.textContent?.trim() === "Markdown");
      expect(el).toBeTruthy();
      return el!;
    });
    await act(async () => {
      markdownTab.dispatchEvent(new MouseEvent("mousedown", { bubbles: true, cancelable: true, button: 0 }));
    });
    await vi.waitFor(() => expect(container.querySelector('[data-testid="markdown-body"]')).not.toBeNull());
  }

  const buttonText = (scope: ParentNode, text: string) =>
    [...scope.querySelectorAll("button")].find((btn) => btn.textContent?.trim() === text);

  async function startEditing(newText: string) {
    await act(async () => {
      buttonText(container, "Sửa nội dung")!.click();
    });
    const textarea = container.querySelector<HTMLTextAreaElement>('textarea[aria-label="Nội dung Markdown"]')!;
    act(() => {
      Object.getOwnPropertyDescriptor(HTMLTextAreaElement.prototype, "value")!.set!.call(textarea, newText);
      textarea.dispatchEvent(new Event("input", { bubbles: true }));
    });
    await act(async () => {
      buttonText(container, "Lưu và lập chỉ mục lại")!.click();
    });
  }

  it("sửa Markdown: xác nhận hệ quả rồi lưu và chia đoạn lại, tải lại trạng thái", async () => {
    mockDocuments.saveMarkdown.mockResolvedValue({ document_id: "doc1", text: "Nội dung mới", content_hash: "h2", status: "needs_review" });
    mockDocuments.chunk.mockResolvedValue({ id: "doc1", status: "active" });
    await openMarkdown();

    await startEditing("Nội dung mới");
    expect(document.body.textContent).toContain("các đoạn cũ vẫn phục vụ sinh viên");
    expect(document.body.textContent).toContain("hủy");
    expect(mockDocuments.saveMarkdown).not.toHaveBeenCalled();

    const confirm = [...document.body.querySelectorAll('[role="dialog"] button')].find(
      (btn) => btn.textContent?.trim() === "Lưu và lập chỉ mục lại"
    ) as HTMLButtonElement;
    await act(async () => {
      confirm.click();
    });

    await vi.waitFor(() => expect(mockDocuments.chunk).toHaveBeenCalledWith("doc1"));
    expect(mockDocuments.saveMarkdown).toHaveBeenCalledWith("doc1", "Nội dung mới", "h1");
    await vi.waitFor(() => expect(mockDocuments.metadata).toHaveBeenCalledTimes(2));
    expect(buttonText(container, "Sửa nội dung")).toBeTruthy();
  });

  it("sửa Markdown: chia đoạn lỗi thì báo đã lưu nhưng chưa lập chỉ mục và thử lại chỉ gọi chunk", async () => {
    mockDocuments.saveMarkdown.mockResolvedValue({ document_id: "doc1", text: "Nội dung mới", content_hash: "h2", status: "needs_review" });
    mockDocuments.chunk.mockRejectedValueOnce(new Error("Mô hình nhúng chưa sẵn sàng.")).mockResolvedValueOnce({ id: "doc1" });
    await openMarkdown();

    await startEditing("Nội dung mới");
    const confirm = [...document.body.querySelectorAll('[role="dialog"] button')].find(
      (btn) => btn.textContent?.trim() === "Lưu và lập chỉ mục lại"
    ) as HTMLButtonElement;
    await act(async () => {
      confirm.click();
    });

    await vi.waitFor(() => expect(container.textContent).toContain("Đã lưu nội dung nhưng chưa lập chỉ mục"));
    expect(container.textContent).toContain("các đoạn cũ vẫn đang dùng");
    expect(container.textContent).toContain("Mô hình nhúng chưa sẵn sàng.");

    await act(async () => {
      buttonText(container, "Thử lập chỉ mục")!.click();
    });
    await vi.waitFor(() => expect(mockDocuments.chunk).toHaveBeenCalledTimes(2));
    expect(mockDocuments.saveMarkdown).toHaveBeenCalledTimes(1);
    await vi.waitFor(() => expect(container.textContent).not.toContain("Đã lưu nội dung nhưng chưa lập chỉ mục"));
  });

  it("sửa Markdown: xung đột hash hiện thông điệp của máy chủ kèm đề nghị tải lại, không chia đoạn", async () => {
    const { ApiError } = await import("@/api/errors");
    mockDocuments.saveMarkdown.mockRejectedValue(new ApiError({ status: 409, detail: "Nội dung đã thay đổi." }));
    await openMarkdown();

    await startEditing("Nội dung mới");
    const confirm = [...document.body.querySelectorAll('[role="dialog"] button')].find(
      (btn) => btn.textContent?.trim() === "Lưu và lập chỉ mục lại"
    ) as HTMLButtonElement;
    await act(async () => {
      confirm.click();
    });

    await vi.waitFor(() => expect(container.textContent).toContain("Nội dung đã thay đổi. Hãy tải lại trang"));
    expect(mockDocuments.chunk).not.toHaveBeenCalled();
  });

  it("tài liệu đã bị thay thế không có nút Sửa nội dung", async () => {
    mockDocuments.metadata.mockResolvedValue({
      id: "doc1",
      group_id: "g1",
      title: "Quy chế cũ",
      file_name: "quy-che.pdf",
      source: null,
      is_official: true,
      is_scanned: false,
      issued_date: "2025-09-01",
      expiry_date: null,
      version: 1,
      supersedes_id: null,
      superseded_by_id: "doc2",
      status: "superseded",
      audiences: [],
    });
    await openMarkdown();

    expect(buttonText(container, "Sửa nội dung")).toBeUndefined();
  });

  it("tài liệu chưa có bản Markdown (409) hiện lỗi kèm hướng dẫn parse lại", async () => {
    mockDocuments.markdown.mockRejectedValue(new Error("Tài liệu chưa có bản parse đã lưu; hãy parse lại trước khi sửa Markdown."));

    await act(async () => {
      root.render(<DocumentPage id="doc1" />);
    });

    const markdownTab = await vi.waitFor(() => {
      const el = [...container.querySelectorAll("button")].find((btn) => btn.textContent?.trim() === "Markdown");
      expect(el).toBeTruthy();
      return el!;
    });
    await act(async () => {
      markdownTab.dispatchEvent(new MouseEvent("mousedown", { bubbles: true, cancelable: true, button: 0 }));
    });

    await vi.waitFor(() => expect(container.textContent).toContain("Không tải được bản Markdown"));
    expect(container.textContent).toContain("hãy parse lại trước");
  });

  it("hiển thị siêu dữ liệu và tên ngành, không còn nút thao tác ghi", async () => {
    await act(async () => {
      root.render(<DocumentPage id="doc1" />);
    });

    await vi.waitFor(() => expect(container.querySelector(".meta-grid")).not.toBeNull());
    expect(container.querySelector(".meta-grid")?.textContent).toContain("D24 · Công nghệ thông tin");
    expect(container.querySelector(".meta-grid")?.textContent).toContain("Không thời hạn");

    // Sửa thông tin / cập nhật phiên bản / xóa chỉ còn ở menu từng hàng trong danh sách.
    const labels = [...container.querySelectorAll("button")].map((btn) => btn.getAttribute("aria-label") ?? btn.textContent?.trim());
    expect(labels).not.toContain("Sửa thông tin");
    expect(labels).not.toContain("Cập nhật phiên bản");
    expect(labels).not.toContain("Xóa tài liệu");
  });

  it.each([
    ["bằng 0", { legal: 1, fixed: 0 }],
    ["vắng", { legal: 1 }],
  ])("không có tab Chia cố định khi số đoạn fixed %s", async (_label, counts) => {
    mockDocuments.chunks.mockResolvedValue({
      total: 1,
      chunks: [{ id: "ck1", chunk_index: 0, section_path: "Điều 1", text: "Đoạn theo điều", chunk_strategy: "legal" }],
      strategy_counts: counts,
    });

    await act(async () => {
      root.render(<DocumentPage id="doc1" />);
    });

    await vi.waitFor(() => expect(container.textContent).toContain("Đoạn theo điều"));
    expect(container.textContent).toContain("Theo Điều, Khoản (1)");
    expect(container.textContent).not.toContain("Chia cố định");
  });

  it("chọn chiến lược chia cố định thì tải bộ đoạn đó từ API và đếm theo strategy_counts", async () => {
    const byStrategy = {
      legal: { id: "ck1", chunk_index: 0, section_path: "Chương I > Điều 1", text: "Đoạn theo điều", chunk_strategy: "legal" },
      fixed: { id: "ck2", chunk_index: 0, section_path: null, text: "Đoạn chia cố định", chunk_strategy: "fixed" },
    };
    mockDocuments.chunks.mockImplementation((_docId: string, strategy: "legal" | "fixed") =>
      Promise.resolve({ total: 1, chunks: [byStrategy[strategy]], strategy_counts: { legal: 1, fixed: 1 } }),
    );

    await act(async () => {
      root.render(<DocumentPage id="doc1" />);
    });

    const fixedTab = await vi.waitFor(() => {
      const el = [...container.querySelectorAll("button")].find((btn) => btn.textContent?.includes("Chia cố định"))!;
      expect(el).toBeTruthy();
      return el;
    });
    expect(fixedTab.textContent).toContain("(1)");
    // Radix TabsTrigger kích hoạt ở mousedown, không phải click.
    await act(async () => {
      fixedTab.dispatchEvent(new MouseEvent("mousedown", { bubbles: true, cancelable: true, button: 0 }));
    });

    await vi.waitFor(() => expect(container.textContent).toContain("Đoạn chia cố định"));
    expect(container.textContent).not.toContain("Đoạn theo điều");
    expect(mockDocuments.chunks).toHaveBeenNthCalledWith(1, "doc1", "legal", expect.any(AbortSignal));
    expect(mockDocuments.chunks).toHaveBeenLastCalledWith("doc1", "fixed", expect.any(AbortSignal));
    // Đổi tab chỉ tải lại đoạn, không tải lại thông tin tài liệu.
    expect(mockDocuments.metadata).toHaveBeenCalledTimes(1);
  });

  it("trỏ vào đoạn thì tô đúng phần đó trong bản Markdown, rời chuột thì bỏ tô", async () => {
    mockDocuments.markdown.mockResolvedValue({
      document_id: "doc1",
      text: [
        "# Quy chế đào tạo",
        "",
        "Điều 1. Phạm vi áp dụng cho toàn Học viện.",
        "",
        "Điều 2. Học phí thu theo tín chỉ đã đăng ký.",
        "",
        "Điều 3. Miễn giảm học phí theo quy định hiện hành.",
      ].join("\n"),
      content_hash: "h2",
      status: "active",
    });
    mockDocuments.chunks.mockResolvedValue({
      total: 2,
      chunks: [
        { id: "ck1", chunk_index: 0, section_path: "Điều 1", text: "Điều 1. Phạm vi áp dụng cho toàn Học viện.", chunk_strategy: "legal" },
        { id: "ck2", chunk_index: 1, section_path: "Điều 2", text: "Điều 2. **Học phí** thu theo tín chỉ đã đăng ký.", chunk_strategy: "legal" },
      ],
      strategy_counts: { legal: 2, fixed: 0 },
    });

    await act(async () => {
      root.render(<DocumentPage id="doc1" />);
    });

    const panel = await vi.waitFor(() => {
      const el = container.querySelector(".grid.xl\\:grid-cols-2");
      expect(el).not.toBeNull();
      return el!;
    });
    const [rawPanel, chunkPanel] = [...panel.children];

    // Đang xem bản gốc: danh sách đoạn nhắc chuyển sang Markdown, không có dấu nào.
    await vi.waitFor(() => expect(chunkPanel.textContent).toContain("Điều 2."));
    expect(chunkPanel.textContent).toContain("tab Markdown");
    const firstRow = chunkPanel.querySelector('[data-chunk-id="ck1"]')!;
    await act(async () => {
      firstRow.dispatchEvent(new MouseEvent("mouseover", { bubbles: true }));
    });
    expect(container.querySelector("mark.chunk-highlight-mark")).toBeNull();

    const markdownTab = [...rawPanel.querySelectorAll("button")].find((btn) => btn.textContent?.trim() === "Markdown")!;
    await act(async () => {
      markdownTab.dispatchEvent(new MouseEvent("mousedown", { bubbles: true, cancelable: true, button: 0 }));
    });
    await vi.waitFor(() => expect(rawPanel.querySelector('[data-testid="markdown-body"]')).not.toBeNull());
    expect(chunkPanel.textContent).not.toContain("tab Markdown");

    // Trỏ vào đoạn thứ hai: tô đúng câu của đoạn đó, không tô đoạn khác.
    const secondRow = chunkPanel.querySelector('[data-chunk-id="ck2"]')!;
    await act(async () => {
      secondRow.dispatchEvent(new MouseEvent("mouseover", { bubbles: true }));
    });
    const marks = () => [...rawPanel.querySelectorAll("mark.chunk-highlight-mark")];
    await vi.waitFor(() => expect(marks()).toHaveLength(1));
    expect(marks()[0].textContent).toBe("Điều 2. Học phí thu theo tín chỉ đã đăng ký");
    expect(secondRow.className).toContain("border-[#ecd3d1]");

    // Rời chuột: dấu được gỡ, nội dung Markdown trở lại nguyên bản.
    await act(async () => {
      secondRow.dispatchEvent(new MouseEvent("mouseout", { bubbles: true }));
    });
    await vi.waitFor(() => expect(marks()).toHaveLength(0));
    expect(rawPanel.querySelector('[data-testid="markdown-body"]')?.textContent).toContain("Điều 2. Học phí thu theo tín chỉ đã đăng ký.");
  });

  it("lỗi tải metadata hiện banner lỗi thay vì trang trắng", async () => {
    mockDocuments.metadata.mockRejectedValue(new Error("Máy chủ không phản hồi"));

    await act(async () => {
      root.render(<DocumentPage id="doc1" />);
    });

    await vi.waitFor(() => expect(container.textContent).toContain("Máy chủ không phản hồi"));
    expect(container.querySelector(".meta-grid")).toBeNull();
  });

  it("bản scan hiện ghi chú nội dung do OCR sinh ra, có thể sai chữ hoặc mất dấu, và sửa được tại trang này", async () => {
    mockDocuments.metadata.mockResolvedValue({
      id: "doc1",
      group_id: "g1",
      title: "Quy chế đào tạo",
      file_name: "quy-che.pdf",
      source: "Nguồn ngoài danh mục",
      is_official: true,
      is_scanned: true,
      issued_date: "2025-09-01",
      expiry_date: null,
      version: 1,
      supersedes_id: null,
      superseded_by_id: null,
      status: "active",
      audiences: [{ cohort: "D24", major: "CN" }],
    });

    await act(async () => {
      root.render(<DocumentPage id="doc1" />);
    });

    await vi.waitFor(() =>
      expect(container.textContent).toContain(
        "Nội dung do OCR sinh ra, có thể sai chữ hoặc mất dấu, và có thể sửa ngay tại trang này."
      )
    );
    expect(container.textContent).not.toContain("trước khi xác nhận");
  });

  it("tài liệu không phải bản scan không hiện ghi chú OCR", async () => {
    await act(async () => {
      root.render(<DocumentPage id="doc1" />);
    });

    await vi.waitFor(() => expect(container.textContent).toContain("Quy chế đào tạo"));
    expect(container.textContent).not.toContain("do OCR sinh ra");
    expect(container.textContent).not.toContain("sai chữ hoặc mất dấu");
  });
});
