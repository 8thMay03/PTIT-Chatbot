import { act } from "react";
import { createRoot, type Root } from "react-dom/client";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import type { Source, SourceDetail } from "@/api/types";
import { knownClauseNumbers, parseClauses, stripMarkdownSyntax } from "@/apps/chat/lib/sources";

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

    const marks = sheet?.querySelectorAll("mark");
    expect(marks).toHaveLength(1);
    expect(marks?.[0].textContent).toContain("Học phí năm học 2026–2027");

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
    expect(container.querySelectorAll("mark")).toHaveLength(0);
    expect(container.querySelector('a[href="/api/sources/c1/file"]')?.textContent).toContain("Mở tệp gốc");
  });
});
