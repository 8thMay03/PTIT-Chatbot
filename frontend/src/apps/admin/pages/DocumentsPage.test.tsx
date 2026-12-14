import { act } from "react";
import { createRoot, type Root } from "react-dom/client";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { ApiError } from "@/api/errors";

const mockSession = vi.fn();
const mockLogin = vi.fn();
const mockLogout = vi.fn();
const mockListDocs = vi.fn();
const mockListFeedback = vi.fn();
const mockListGroups = vi.fn();

vi.mock("@/api/admin", () => ({
  adminAuth: {
    session: mockSession,
    login: mockLogin,
    logout: mockLogout,
  },
  documents: {
    list: mockListDocs,
    jobs: vi.fn().mockResolvedValue({ jobs: [] }),
  },
  adminFeedback: {
    list: mockListFeedback,
  },
  groups: {
    list: mockListGroups,
  },
}));

const { LoginPage } = await import("./LoginPage");
const { AdminLayout } = await import("@/apps/admin/layout/AdminLayout");
const { DocumentsPage } = await import("./DocumentsPage");

(globalThis as typeof globalThis & { IS_REACT_ACT_ENVIRONMENT?: boolean }).IS_REACT_ACT_ENVIRONMENT = true;

function setInput(el: HTMLInputElement, value: string) {
  act(() => {
    const setter = Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, "value")!.set!;
    setter.call(el, value);
    el.dispatchEvent(new Event("input", { bubbles: true }));
  });
}

describe("A1–A3 Admin login, sidebar & documents list", () => {
  let container: HTMLDivElement;
  let root: Root;

  beforeEach(() => {
    vi.clearAllMocks();
    mockListGroups.mockResolvedValue([
      { id: "g1", name: "Học vụ", department: "Phòng Giáo vụ", contact: null, is_default: false, is_enabled: true },
    ]);
    mockListDocs.mockResolvedValue({
      documents: [
        {
          id: "d1",
          dataset_id: "g1",
          title: "Sổ tay sinh viên khóa D24",
          file_name: "so-tay-d24.docx",
          file_type: "docx",
          status: "active",
          parsed_at: "2026-12-01T00:00:00Z",
          chunk_count: 10,
          source: "Phòng Giáo vụ",
          is_official: true,
          is_scanned: false,
          issued_date: "2026-11-01",
          expiry_date: null,
          version: 1,
          supersedes_id: null,
          audiences: [{ cohort: "D24", major: null }],
          created_at: "2026-11-01T00:00:00Z",
        },
        {
          id: "d2",
          dataset_id: "g1",
          title: "Quy định khóa D21",
          file_name: "qd-d21.pdf",
          file_type: "pdf",
          status: "needs_review",
          parsed_at: null,
          chunk_count: 0,
          source: null,
          is_official: false,
          is_scanned: true,
          issued_date: "2026-11-04",
          expiry_date: null,
          version: 1,
          supersedes_id: null,
          audiences: [{ cohort: "D21", major: null }],
          created_at: "2026-11-04T00:00:00Z",
        },
      ],
    });
    mockListFeedback.mockResolvedValue({ total: 2, items: [] });

    container = document.createElement("div");
    document.body.appendChild(container);
    root = createRoot(container);
  });

  afterEach(() => {
    act(() => root.unmount());
    container.remove();
  });

  it("A1 LoginPage báo lỗi rõ ràng khi đăng nhập sai", async () => {
    mockLogin.mockRejectedValue(new ApiError({ detail: "Email hoặc mật khẩu không đúng.", status: 401 }));

    await act(async () => {
      root.render(<LoginPage onSignedIn={vi.fn()} />);
    });

    setInput(container.querySelector<HTMLInputElement>("#admin-email")!, "admin@ptit.edu.vn");
    setInput(container.querySelector<HTMLInputElement>("#admin-password")!, "sai");

    await act(async () => {
      container.querySelector("form")!.dispatchEvent(new Event("submit", { bubbles: true, cancelable: true }));
    });

    expect(container.querySelector('[role="alert"]')?.textContent).toContain("Email hoặc mật khẩu không đúng.");
  });

  it("A2 AdminLayout hiển thị số đếm tài liệu và badge phản hồi", async () => {
    await act(async () => {
      root.render(
        <AdminLayout route={{ page: "documents", groupId: null }} onLogout={vi.fn()}>
          <div>Nội dung</div>
        </AdminLayout>
      );
    });

    await vi.waitFor(() => expect(container.textContent).toContain("Tài liệu tri thức"));
    expect(container.textContent).toContain("2");
    expect(container.textContent).toContain("Phản hồi");
    expect(container.textContent).toContain("4");
  });

  it("A3 DocumentsPage chỉ hiện card, mở nhóm rồi lọc trạng thái tài liệu", async () => {
    await act(async () => {
      root.render(<DocumentsPage />);
    });

    await vi.waitFor(() => expect(container.textContent).toContain("Học vụ"));
    expect(container.textContent).toContain("Phòng Giáo vụ");
    expect(container.textContent).toContain("2 tài liệu");
    expect(container.textContent).toContain("1 chờ kiểm tra");
    expect(container.textContent).not.toContain("Sổ tay sinh viên khóa D24");
    expect(container.querySelector('[role="tab"]')).toBeNull();

    const card = Array.from(container.querySelectorAll("button")).find((node) =>
      node.textContent?.includes("Học vụ")
    ) as HTMLButtonElement;
    act(() => {
      card.click();
    });

    expect(container.textContent).toContain("Sổ tay sinh viên khóa D24");
    expect(container.textContent).toContain("so-tay-d24.docx · 10 đoạn");
    expect(container.textContent).toContain("qd-d21.pdf · bản scan");
    expect(container.textContent).toContain("1 tài liệu chờ kiểm tra.");

    const reviewTab = Array.from(container.querySelectorAll('[role="tab"]')).find((t) =>
      t.textContent?.includes("Chờ kiểm tra")
    ) as HTMLButtonElement;
    act(() => {
      reviewTab.click();
    });

    expect(container.textContent).toContain("Quy định khóa D21");
    expect(container.textContent).not.toContain("Sổ tay sinh viên khóa D24");

    const back = Array.from(container.querySelectorAll("button")).find((node) =>
      node.textContent?.includes("Tài liệu tri thức")
    ) as HTMLButtonElement;
    act(() => {
      back.click();
    });

    await vi.waitFor(() => expect(container.textContent).not.toContain("Quy định khóa D21"));
    expect(container.textContent).toContain("Học vụ");
    expect(container.textContent).not.toContain("Sổ tay sinh viên khóa D24");
  });

  it("A3 mở card chỉ hiện tài liệu của knowledge group đó", async () => {
    mockListGroups.mockResolvedValue([
      { id: "g1", name: "Học vụ", department: "Phòng Giáo vụ", contact: null, is_default: false, is_enabled: true },
      {
        id: "g2",
        name: "Học phí",
        department: "Phòng Tài chính",
        contact: "taichinh@ptit.edu.vn",
        is_default: true,
        is_enabled: false,
      },
    ]);
    mockListDocs.mockResolvedValue({
      documents: [
        {
          id: "d1",
          dataset_id: "g1",
          title: "Sổ tay sinh viên khóa D24",
          file_name: "so-tay-d24.docx",
          file_type: "docx",
          status: "active",
          parsed_at: "2026-12-01T00:00:00Z",
          chunk_count: 10,
          source: "Phòng Giáo vụ",
          is_official: true,
          is_scanned: false,
          issued_date: "2026-11-01",
          expiry_date: null,
          version: 1,
          supersedes_id: null,
          audiences: [{ cohort: "D24", major: null }],
          created_at: "2026-11-01T00:00:00Z",
        },
        {
          id: "d2",
          dataset_id: "g2",
          title: "Biểu học phí",
          file_name: "hoc-phi.pdf",
          file_type: "pdf",
          status: "active",
          parsed_at: "2026-12-01T00:00:00Z",
          chunk_count: 4,
          source: "Phòng Tài chính",
          is_official: true,
          is_scanned: false,
          issued_date: "2026-09-01",
          expiry_date: null,
          version: 1,
          supersedes_id: null,
          audiences: [],
          created_at: "2026-09-01T00:00:00Z",
        },
      ],
    });

    await act(async () => {
      root.render(<DocumentsPage />);
    });

    await vi.waitFor(() => expect(container.textContent).toContain("Phòng Tài chính"));
    expect(container.textContent).toContain("Mặc định");
    expect(container.textContent).toContain("Đang tắt");
    expect(container.textContent).toContain("taichinh@ptit.edu.vn");
    expect(container.textContent).not.toContain("Biểu học phí");
    expect(container.textContent).not.toContain("Sổ tay sinh viên khóa D24");

    const feeCard = Array.from(container.querySelectorAll("button")).find((node) =>
      node.textContent?.includes("Học phí")
    ) as HTMLButtonElement;
    act(() => {
      feeCard.click();
    });

    expect(container.textContent).toContain("Biểu học phí");
    expect(container.textContent).not.toContain("Sổ tay sinh viên khóa D24");
    expect(container.textContent).not.toContain("Học vụ");

    const back = Array.from(container.querySelectorAll("button")).find((node) =>
      node.textContent?.includes("Tài liệu tri thức")
    ) as HTMLButtonElement;
    act(() => {
      back.click();
    });

    await vi.waitFor(() => expect(container.textContent).toContain("Học vụ"));
    expect(container.textContent).toContain("Học phí");
    expect(container.textContent).not.toContain("Biểu học phí");
    expect(container.textContent).not.toContain("Sổ tay sinh viên khóa D24");
  });

  it("tìm không dấu và phân trang 20 dòng, đổi tab trạng thái về trang 1", async () => {
    const base = (await mockListDocs()).documents[0];
    const many = Array.from({ length: 25 }, (_, index) => ({
      ...base,
      id: `m${index}`,
      title: index === 24 ? "Học phí khóa D24" : `Văn bản số ${String(index).padStart(2, "0")}`,
      file_name: `van-ban-${index}.docx`,
      source: null,
      status: index < 3 ? "needs_review" : "active",
    }));
    mockListDocs.mockResolvedValue({ documents: many });

    await act(async () => {
      root.render(<DocumentsPage />);
    });
    await vi.waitFor(() => expect(container.textContent).toContain("Học vụ"));
    const card = Array.from(container.querySelectorAll("button")).find((node) =>
      node.textContent?.includes("Học vụ")
    ) as HTMLButtonElement;
    act(() => card.click());

    expect(container.textContent).toContain("Trang 1 / 2 · 25 tài liệu");
    expect(container.textContent).toContain("Văn bản số 00");
    expect(container.textContent).not.toContain("Học phí khóa D24");

    const next = Array.from(container.querySelectorAll("button")).find((node) => node.textContent?.trim() === "Sau")!;
    act(() => next.click());
    expect(container.textContent).toContain("Trang 2 / 2");
    expect(container.textContent).toContain("Học phí khóa D24");

    const reviewTab = Array.from(container.querySelectorAll('[role="tab"]')).find((t) =>
      t.textContent?.includes("Chờ kiểm tra")
    ) as HTMLButtonElement;
    act(() => reviewTab.click());
    expect(container.textContent).not.toContain("Trang 2");

    const allTab = Array.from(container.querySelectorAll('[role="tab"]')).find((t) =>
      t.textContent?.includes("Tất cả")
    ) as HTMLButtonElement;
    act(() => allTab.click());
    expect(container.textContent).toContain("Trang 1 / 2");

    setInput(container.querySelector<HTMLInputElement>('input[aria-label="Tìm tài liệu"]')!, "hoc phi");
    expect(container.textContent).toContain("Học phí khóa D24");
    expect(container.textContent).not.toContain("Văn bản số 00");
    expect(container.textContent).not.toContain("Trang 1 / 2");
  });

  it("bản scan đang hiệu lực và đã có đoạn vẫn hiện bản scan cùng số đoạn", async () => {
    mockListDocs.mockResolvedValue({
      documents: [
        {
          id: "d-scan",
          dataset_id: "g1",
          title: "Quy chế scan",
          file_name: "quy-che-scan.pdf",
          file_type: "pdf",
          status: "active",
          parsed_at: "2026-12-01T00:00:00Z",
          chunk_count: 8,
          source: null,
          is_official: true,
          is_scanned: true,
          issued_date: "2026-11-01",
          expiry_date: null,
          version: 1,
          supersedes_id: null,
          audiences: [],
          created_at: "2026-11-01T00:00:00Z",
        },
      ],
    });

    // Test trước có thể để URL đang mở một nhóm; về lưới card rồi mới mở nhóm.
    window.history.replaceState(null, "", "/admin");
    await act(async () => {
      root.render(<DocumentsPage />);
    });

    await vi.waitFor(() => expect(container.textContent).toContain("Học vụ"));
    const card = Array.from(container.querySelectorAll("button")).find((node) =>
      node.textContent?.includes("Học vụ")
    ) as HTMLButtonElement;
    act(() => {
      card.click();
    });

    expect(container.textContent).toContain("quy-che-scan.pdf · bản scan · 8 đoạn");
  });
});
