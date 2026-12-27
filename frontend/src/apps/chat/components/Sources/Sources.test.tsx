import { act } from "react";
import { createRoot, type Root } from "react-dom/client";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import type { Source, SourceDetail } from "@/api/types";
import {
  groupClauseBlocks,
  knownClauseNumbers,
  normalizeCitationMarkdown,
  parseClauses,
  prepareCitationMarkdown,
  stripMarkdownSyntax,
} from "@/apps/chat/lib/sources";

const mockGetSource = vi.fn();

vi.mock("@/api/student", () => ({
  sources: {
    get: mockGetSource,
    fileUrl: (id: string) => `/api/sources/${id}/file`,
  },
}));

const { SourceView, SourcesSheet } = await import("./index");

(globalThis as typeof globalThis & { IS_REACT_ACT_ENVIRONMENT?: boolean }).IS_REACT_ACT_ENVIRONMENT = true;

const BASE_SOURCE: Source = {
  citation_id: 1,
  chunk_id: "c1",
  document_id: "d1",
  document_title: "Sổ tay sinh viên khóa D24",
  issued_date: "2026-11-01",
  is_official: true,
  audiences: [{ cohort: "D24", major: null }],
  excerpt: "##### Điều 6. Học phí\n1. **Học phí năm học 2026–2027** là 650.000 đồng.\n2. Sinh viên nộp trong 4 tuần đầu.",
  source_name: "so-tay-d24.docx",
  section_path: "Chương III · Học phí > Điều 6. Học phí",
  article: "Điều 6",
  clauses: ["1"],
  points: [],
  locator: "Điều 6. Học phí · Khoản 1",
};

describe("C5 & C6 Sources drawer, clean markdown, P3 highlight & SourceView", () => {
  let container: HTMLDivElement;
  let root: Root;

  beforeEach(() => {
    vi.clearAllMocks();
    Object.defineProperty(window, "matchMedia", {
      configurable: true,
      writable: true,
      value: vi.fn().mockImplementation((query: string) => ({
        matches: false,
        media: query,
        addEventListener: vi.fn(),
        removeEventListener: vi.fn(),
        addListener: vi.fn(),
        removeListener: vi.fn(),
      })),
    });
    mockGetSource.mockResolvedValue({
      chunk_id: "c1",
      document_id: "d1",
      document_title: "Sổ tay sinh viên khóa D24",
      issued_date: "2026-11-01",
      expiry_date: "2028-02-01",
      source: "Phòng Giáo vụ",
      is_official: true,
      status: "active",
      section_path: "Chương III · Học phí > Điều 6. Học phí",
      content: "1. Học phí năm học 2026–2027 là 650.000 đồng.\n2. Nộp trong 4 tuần đầu.",
    } satisfies SourceDetail);

    container = document.createElement("div");
    document.body.appendChild(container);
    root = createRoot(container);
  });

  afterEach(() => {
    act(() => {
      root.unmount();
    });
    container.remove();
  });

  it("bỏ ký hiệu Markdown ở trích đoạn và chỉ tô vàng Khoản được chỉ ra (P3)", () => {
    const clean = stripMarkdownSyntax("##### Điều 6\n1. **Học phí** `650k`");
    expect(clean).not.toContain("#");
    expect(clean).not.toContain("**");
    expect(clean).not.toContain("`");

    const parsed = parseClauses(BASE_SOURCE.excerpt!);
    expect(parsed.some((c) => c.num === "1" && c.text.includes("Học phí năm học 2026–2027"))).toBe(true);
    expect(parsed.some((c) => c.num === "2")).toBe(true);

    expect([...knownClauseNumbers(BASE_SOURCE)]).toEqual(["1"]);
    expect(knownClauseNumbers({ clauses: [], locator: "Điều 6" }).size).toBe(0);
  });

  it("mở/đóng Vaul SourcesSheet, tô vàng đúng Khoản 1 và mở SourceView khi bấm Xem cả Điều", async () => {
    const onClose = vi.fn();
    const onOpen = vi.fn();

    await act(async () => {
      root.render(
        <SourcesSheet
          open={true}
          items={[BASE_SOURCE]}
          activeId={1}
          onOpen={onOpen}
          onClose={onClose}
        />
      );
    });

    const sheet = document.body.querySelector('[aria-label="Nguồn trích dẫn"]');
    expect(sheet).not.toBeNull();
    expect(sheet?.textContent).toContain("Sổ tay sinh viên khóa D24");
    expect(sheet?.textContent).not.toContain("#####");
    expect(sheet?.textContent).toContain("Văn bản chính thức");
    // Tiêu đề lặp "Điều 6. Học phí" ở đầu excerpt được ẩn vì header đã hiển thị.
    expect(sheet?.querySelector("h5")).toBeNull();
    // In đậm Markdown được render thành thẻ <strong> thật.
    expect(sheet?.querySelector("strong")?.textContent).toBe("Học phí năm học 2026–2027");

    const highlightedBlocks = sheet?.querySelectorAll('[data-clause-highlighted="true"]');
    expect(highlightedBlocks).toHaveLength(1);
    expect(highlightedBlocks?.[0].getAttribute("role")).toBe("mark");
    expect(highlightedBlocks?.[0].textContent).toContain("Học phí năm học 2026–2027");
    expect(highlightedBlocks?.[0].textContent).not.toContain("4 tuần đầu");

    const seeAllBtn = Array.from(sheet?.querySelectorAll("button") ?? []).find((b) =>
      b.textContent?.includes("Xem cả Điều")
    );
    act(() => {
      seeAllBtn?.click();
    });
    expect(onOpen).toHaveBeenCalledWith(BASE_SOURCE);

    const closeBtn = sheet?.querySelector<HTMLButtonElement>('button[aria-label="Đóng"]');
    act(() => {
      closeBtn?.click();
    });
    expect(onClose).toHaveBeenCalledTimes(1);
  });

  it("SourceView hiển thị cả Chương + Điều, banner đã thay thế khi superseded và ẩn mark nếu không rõ Khoản", async () => {
    mockGetSource.mockResolvedValueOnce({
      chunk_id: "c1",
      document_id: "d1",
      document_title: "Sổ tay sinh viên khóa D24",
      issued_date: "2026-11-01",
      expiry_date: "2028-02-01",
      source: "Phòng Giáo vụ",
      is_official: true,
      status: "superseded",
      section_path: "Chương III · Học phí > Điều 6. Học phí",
      content: "1. Học phí năm học 2026–2027 là 650.000 đồng.\n2. Nộp trong 4 tuần đầu.",
    } satisfies SourceDetail);

    const noClauseSource: Source = { ...BASE_SOURCE, clauses: [], locator: "Điều 6. Học phí" };

    await act(async () => {
      root.render(<SourceView source={noClauseSource} onBack={vi.fn()} onClose={vi.fn()} />);
    });

    expect(container.textContent).toContain("Văn bản này đã được thay thế");
    expect(container.textContent).toContain("Chương III · Học phí");
    expect(container.textContent).toContain("Điều 6. Học phí");
    expect(container.textContent).toContain("Hết hạn 01/02/2028");
    expect(container.querySelectorAll('[data-clause-highlighted="true"]')).toHaveLength(0);
    expect(container.querySelector('a[href="/api/sources/c1/file"]')?.textContent).toContain("Mở tệp gốc");
  });

  it("render đầy đủ bảng Markdown, list con, link trần và highlight trọn khối Khoản đa block", async () => {
    const richSource: Source = {
      ...BASE_SOURCE,
      clauses: ["2"],
      locator: "Điều 25. Đánh giá học phần · Khoản 2",
      section_path: "Chương IV > Điều 25. Đánh giá học phần",
      article: "Điều 25",
      excerpt: [
        "##### Điều 25. Đánh giá học phần",
        "",
        "1. Điểm thành phần [1] xem tại https://qldt.ptit.edu.vn.",
        "2. **Điểm I** áp dụng khi:",
        "- a) Có *lý do chính đáng* &amp; đơn xác nhận.",
        "- b) Bảng quy đổi:",
        "",
        "| Thang 10 | Thang chữ |",
        "| --- | --- |",
        "| 8.5 - 10 | A |",
        "",
        "3. Điểm bảo lưu giữ nguyên.",
      ].join("\n"),
    };

    await act(async () => {
      root.render(
        <SourcesSheet
          open={true}
          items={[richSource]}
          activeId={1}
          onOpen={vi.fn()}
          onClose={vi.fn()}
        />
      );
    });

    const sheet = document.body.querySelector('[aria-label="Nguồn trích dẫn"]');
    expect(sheet).not.toBeNull();
    // Không biến [1] trong văn bản gốc thành chip citation giả.
    expect(sheet?.querySelector("button.citation-chip")).toBeNull();
    expect(sheet?.textContent).toContain("[1]");
    // Link trần được linkify mở tab mới.
    const urlLink = sheet?.querySelector<HTMLAnchorElement>('a[href="https://qldt.ptit.edu.vn"]');
    expect(urlLink?.getAttribute("target")).toBe("_blank");
    expect(urlLink?.getAttribute("rel")).toBe("noopener noreferrer");

    // Khoản 2 được highlight trọn khối gồm cả list con và bảng bên trong.
    const highlighted = sheet?.querySelectorAll('[data-clause-highlighted="true"]');
    expect(highlighted).toHaveLength(1);
    const hl = highlighted?.[0];
    expect(hl?.querySelector("strong")?.textContent).toBe("Điểm I");
    expect(hl?.querySelector("em")?.textContent).toBe("lý do chính đáng");
    expect(hl?.textContent).toContain("lý do chính đáng & đơn xác nhận");
    expect(hl?.querySelector("div.doc-table-wrapper > table.doc-table")).not.toBeNull();
    expect(hl?.querySelectorAll("tbody tr")).toHaveLength(1);
    // Khoản 3 không bị highlight và giữ nguyên số thứ tự start="3".
    expect(hl?.textContent).not.toContain("Điểm bảo lưu");
    expect(sheet?.querySelector('ol[start="3"]')?.textContent).toContain("Điểm bảo lưu");
  });

  it("vá nhẹ Markdown lỗi ranh giới chunk và giữ nguyên code block", () => {
    expect(normalizeCitationMarkdown('**"** ***Niên khóa kết thúc"*** &amp; `a &amp; b`')).toBe(
      '" ***Niên khóa kết thúc"*** & `a &amp; b`'
    );
    expect(normalizeCitationMarkdown("học phí** năm 2026 và **tín chỉ**")).toBe(
      "học phí năm 2026 và **tín chỉ**"
    );
    expect(normalizeCitationMarkdown("**học phí** và **tín chỉ")).toBe(
      "**học phí** và tín chỉ"
    );

    const prepared = prepareCitationMarkdown(
      "##### Điều 6. Học phí\n\n#### Biểu mức thu\n1. Mức thu.",
      ["Điều 6. Học phí · Khoản 1"]
    );
    expect(prepared).toBe("#### Biểu mức thu\n1. Mức thu.");

    const blocks = groupClauseBlocks("1. A\n2. B\n3. C", new Set(["2"]));
    expect(blocks).toHaveLength(3);
    expect(blocks[1]).toMatchObject({ highlighted: true, clauseNum: "2" });
  });

  it("hiển thị nút Xem thêm / Thu gọn khi trích đoạn trong card vượt ngưỡng 260px", async () => {
    const desc = Object.getOwnPropertyDescriptor(HTMLElement.prototype, "scrollHeight");
    Object.defineProperty(HTMLElement.prototype, "scrollHeight", {
      configurable: true,
      get: () => 420,
    });

    try {
      await act(async () => {
        root.render(
          <SourcesSheet
            open={true}
            items={[BASE_SOURCE]}
            activeId={1}
            onOpen={vi.fn()}
            onClose={vi.fn()}
          />
        );
      });

      const sheet = document.body.querySelector('[aria-label="Nguồn trích dẫn"]');
      const toggleBtn = Array.from(sheet?.querySelectorAll("button") ?? []).find((b) =>
        b.textContent?.includes("Xem thêm")
      );
      expect(toggleBtn).toBeDefined();
      expect(toggleBtn?.getAttribute("aria-expanded")).toBe("false");

      act(() => {
        toggleBtn?.click();
      });

      expect(toggleBtn?.getAttribute("aria-expanded")).toBe("true");
      expect(toggleBtn?.textContent).toContain("Thu gọn");
    } finally {
      if (desc) Object.defineProperty(HTMLElement.prototype, "scrollHeight", desc);
      else delete (HTMLElement.prototype as { scrollHeight?: number }).scrollHeight;
    }
  });
});
