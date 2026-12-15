import { act } from "react";
import { createRoot, type Root } from "react-dom/client";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import type { Source } from "@/api/types";

const mockReducedMotion = vi.fn(() => false);
const mockToast = Object.assign(vi.fn(), {
  success: vi.fn(),
  error: vi.fn(),
  info: vi.fn(),
  loading: vi.fn(),
  dismiss: vi.fn(),
  promise: vi.fn(),
});

vi.mock("sonner", async () => {
  const actual = await vi.importActual<typeof import("sonner")>("sonner");
  return { ...actual, toast: mockToast };
});

vi.mock("motion/react", async () => {
  const actual = await vi.importActual<typeof import("motion/react")>("motion/react");
  return { ...actual, useReducedMotion: () => mockReducedMotion() };
});

const { notify } = await import("@/lib/notify");
const {
  CiteChip,
  EmptyState,
  ErrorAlert,
  GroupBadge,
  REDUCED_FADE,
  StatusBadge,
  Toaster,
  reducedBentoItem,
  resolveGroupTone,
  useMotionPresets,
} = await import("./index");

(globalThis as typeof globalThis & { IS_REACT_ACT_ENVIRONMENT?: boolean }).IS_REACT_ACT_ENVIRONMENT = true;

function mockMatchMedia(matches: boolean) {
  const spy = vi.fn().mockImplementation((query: string) => ({
    matches,
    media: query,
    onchange: null,
    addEventListener: vi.fn(),
    removeEventListener: vi.fn(),
    addListener: vi.fn(),
    removeListener: vi.fn(),
    dispatchEvent: vi.fn(),
  }));
  Object.defineProperty(window, "matchMedia", {
    configurable: true,
    writable: true,
    value: spy,
  });
  return spy;
}

describe("N3 shared UI primitives", () => {
  let container: HTMLDivElement;
  let root: Root;

  beforeEach(() => {
    vi.clearAllMocks();
    mockReducedMotion.mockReturnValue(false);
    mockMatchMedia(true);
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

  it("notify áp dụng thời lượng 4000ms cho thành công và Infinity cho lỗi", () => {
    notify.success("Đã lưu thay đổi", "Bản nháp đã cập nhật");
    expect(mockToast.success).toHaveBeenCalledWith(
      "Đã lưu thay đổi",
      expect.objectContaining({ description: "Bản nháp đã cập nhật", duration: 4000 })
    );

    notify.error("HTTP 500: Lỗi kết nối", "Vui lòng thử lại.");
    expect(mockToast.error).toHaveBeenCalledWith(
      "HTTP 500: Lỗi kết nối",
      expect.objectContaining({ description: "Vui lòng thử lại.", duration: Infinity })
    );

    notify.info("Đang đồng bộ");
    expect(mockToast.info).toHaveBeenCalledWith(
      "Đang đồng bộ",
      expect.objectContaining({ duration: 4000 })
    );
  });

  it("StatusBadge hiển thị đúng nhãn tiếng Việt cho mọi trạng thái", () => {
    act(() => {
      root.render(
        <div>
          <StatusBadge status="active" />
          <StatusBadge status="needs_review" />
          <StatusBadge status="processing" />
          <StatusBadge status="superseded" />
          <StatusBadge status="error" />
          <StatusBadge status="expired" />
        </div>
      );
    });

    const text = container.textContent ?? "";
    expect(text).toContain("Đang hiệu lực");
    expect(text).toContain("Chờ kiểm tra");
    expect(text).toContain("Chưa trích xuất");
    expect(text).toContain("Đã bị thay thế");
    expect(text).toContain("Lỗi");
    expect(text).toContain("Hết hạn");
  });

  it("GroupBadge phân nhóm màu PTIT và bỏ qua tên rỗng", () => {
    expect(resolveGroupTone("Học phí học kỳ 1")).toBe("hocphi");
    expect(resolveGroupTone("Lịch thi cuối kỳ")).toBe("lichthi");
    expect(resolveGroupTone("Chương trình đào tạo")).toBe("lichthi");
    expect(resolveGroupTone("Quy chế đào tạo")).toBe("quyche");
    expect(resolveGroupTone("Quy chế - Quy định")).toBe("quyche");
    expect(resolveGroupTone("Thủ tục học vụ")).toBe("hocvu");
    expect(resolveGroupTone("Thông báo học vụ")).toBe("hocvu");
    expect(resolveGroupTone("Đời sống ký túc xá")).toBe("doisong");
    expect(resolveGroupTone("Sổ tay sinh viên")).toBe("doisong");
    expect(resolveGroupTone("FAQ mặc định")).toBe("faq");

    act(() => {
      root.render(
        <div>
          <GroupBadge name="Học phí" />
          <GroupBadge name="" />
          <GroupBadge name={null} />
        </div>
      );
    });

    expect(container.textContent).toBe("Học phí");
  });

  it("CiteChip hỗ trợ nút đơn và popover chi tiết nguồn trên web", () => {
    const onDirectClick = vi.fn();
    const onDetailClick = vi.fn();
    const source: Source = {
      citation_id: 2,
      chunk_id: "c2",
      document_id: "d2",
      document_title: "Quy chế đào tạo đại học",
      issued_date: "2026-09-01",
      excerpt: "Sinh viên được đăng ký tối đa 24 tín chỉ mỗi học kỳ.",
      source_name: "quy-che.pdf",
      section_path: "Chương II > Điều 5",
      article: "Điều 5",
      clauses: ["1"],
      points: [],
      locator: "Điều 5, khoản 1",
    };

    act(() => {
      root.render(
        <div>
          <CiteChip id={1} onClick={onDirectClick} />
          <CiteChip id={2} source={source} showPopover active onClick={onDetailClick} />
        </div>
      );
    });

    const buttons = container.querySelectorAll("button");
    expect(buttons).toHaveLength(2);

    act(() => {
      buttons[0].click();
    });
    expect(onDirectClick).toHaveBeenCalledTimes(1);

    act(() => {
      buttons[1].click();
    });
    expect(document.body.textContent).toContain("Quy chế đào tạo đại học");
    expect(document.body.textContent).toContain("Điều 5, khoản 1");

    const detailBtn = Array.from(document.body.querySelectorAll("button")).find((b) =>
      b.textContent?.includes("Xem chi tiết nguồn")
    );
    expect(detailBtn).toBeTruthy();
    act(() => {
      detailBtn?.click();
    });
    expect(onDetailClick).toHaveBeenCalledTimes(1);
  });

  it("EmptyState và ErrorAlert hiển thị đúng nội dung và thông điệp backend nguyên văn", () => {
    act(() => {
      root.render(
        <div>
          <EmptyState title="Chưa có dữ liệu" description="Hãy tải lên tài liệu đầu tiên." />
          <ErrorAlert message="Không tìm thấy văn bản mã 99." />
        </div>
      );
    });

    expect(container.textContent).toContain("Chưa có dữ liệu");
    expect(container.textContent).toContain("Hãy tải lên tài liệu đầu tiên.");
    const alert = container.querySelector('[role="alert"]');
    expect(alert?.textContent).toContain("Không tìm thấy văn bản mã 99.");
    expect(alert?.textContent).toContain("Vui lòng thử lại sau khi khắc phục.");
  });

  it("useMotionPresets chuyển sang REDUCED_FADE 80ms khi người dùng bật reduced motion", () => {
    let latest: ReturnType<typeof useMotionPresets> | null = null;
    function Probe() {
      latest = useMotionPresets();
      return null;
    }

    act(() => {
      root.render(<Probe />);
    });
    expect(latest!.reduced).toBe(false);
    expect((latest!.rise.transition as { duration?: number }).duration).toBe(0.75);

    mockReducedMotion.mockReturnValue(true);
    act(() => {
      root.render(<Probe />);
    });
    expect(latest!.reduced).toBe(true);
    expect(latest!.rise).toBe(REDUCED_FADE);
    expect(latest!.bentoItem).toBe(reducedBentoItem);
    expect((latest!.spring as { duration?: number }).duration).toBe(0.08);
  });

  it("Toaster mount được trên cả màn hình desktop và điện thoại", () => {
    const desktopMedia = mockMatchMedia(true);
    act(() => {
      root.render(<Toaster key="desktop" />);
    });
    expect(desktopMedia).toHaveBeenCalledWith("(min-width: 1024px)");

    const mobileMedia = mockMatchMedia(false);
    act(() => {
      root.render(<Toaster key="mobile" />);
    });
    expect(mobileMedia).toHaveBeenCalledWith("(min-width: 1024px)");
  });
});
