import { act } from "react";
import { createRoot, type Root } from "react-dom/client";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { ApiError } from "@/api/errors";
import type { DatasetItem, KnowledgeGroup } from "@/api/types";

const mockDocuments = {
  list: vi.fn(),
  metadata: vi.fn(),
  move: vi.fn(),
  parsers: vi.fn().mockResolvedValue({ parsers: [] }),
  documentParsers: vi.fn().mockResolvedValue({ parsers: [] }),
  jobs: vi.fn().mockResolvedValue({ jobs: [] }),
};
const mockGroups = { list: vi.fn(), get: vi.fn(), create: vi.fn(), update: vi.fn(), remove: vi.fn() };
const mockNotify = { success: vi.fn(), error: vi.fn(), info: vi.fn(), loading: vi.fn(), dismiss: vi.fn() };

vi.mock("@/api/admin", () => ({ documents: mockDocuments, groups: mockGroups }));
vi.mock("@/lib/notify", () => ({ notify: mockNotify }));

const { DocumentsPage } = await import("./DocumentsPage");

(globalThis as typeof globalThis & { IS_REACT_ACT_ENVIRONMENT?: boolean }).IS_REACT_ACT_ENVIRONMENT = true;

const G1: KnowledgeGroup = {
  id: "g1",
  name: "Học vụ",
  department: "Phòng Giáo vụ",
  contact: null,
  is_default: true,
  is_enabled: true,
};
const G2: KnowledgeGroup = {
  id: "g2",
  name: "Học phí",
  department: "Phòng Tài chính",
  contact: "taichinh@ptit.edu.vn",
  is_default: false,
  is_enabled: true,
};

function dataset(group: KnowledgeGroup, overrides: Partial<DatasetItem> = {}): DatasetItem {
  return {
    id: group.id,
    name: group.name,
    description: null,
    enabled: group.is_enabled,
    department: group.department,
    contact: group.contact,
    is_default: group.is_default,
    document_count: 2,
    chunk_count: 40,
    pending_count: 0,
    stale_document_count: 0,
    stale_chunk_count: 0,
    size_bytes: null,
    created_at: null,
    updated_at: null,
    ...overrides,
  };
}

function doc(id: string, groupId: string, title: string) {
  return {
    id,
    dataset_id: groupId,
    title,
    file_name: `${id}.pdf`,
    file_type: "pdf",
    status: "active",
    parsed_at: "2026-12-01T00:00:00Z",
    chunk_count: 20,
    source: null,
    is_official: true,
    is_scanned: false,
    issued_date: "2026-09-01",
    expiry_date: null,
    version: 1,
    supersedes_id: null,
    audiences: [],
    created_at: "2026-09-01T00:00:00Z",
  };
}

const body = () => document.body;

function buttonByText(scope: Element, text: string): HTMLButtonElement | undefined {
  return [...scope.querySelectorAll("button")].find((btn) => btn.textContent?.trim() === text);
}

function dialog(): HTMLElement {
  const found = body().querySelector<HTMLElement>('[data-slot="dialog-content"]');
  expect(found).not.toBeNull();
  return found!;
}

function inputByLabel(scope: Element, label: string): HTMLInputElement | HTMLTextAreaElement {
  const target = [...scope.querySelectorAll("label")].find((node) => node.textContent?.replace("*", "").trim() === label);
  expect(target).toBeTruthy();
  return document.getElementById(target!.htmlFor) as HTMLInputElement | HTMLTextAreaElement;
}

function setValue(el: HTMLInputElement | HTMLTextAreaElement, value: string) {
  act(() => {
    const proto = el instanceof HTMLTextAreaElement ? HTMLTextAreaElement.prototype : HTMLInputElement.prototype;
    Object.getOwnPropertyDescriptor(proto, "value")!.set!.call(el, value);
    el.dispatchEvent(new Event("input", { bubbles: true }));
  });
}

async function submitDialog() {
  await act(async () => {
    dialog().querySelector("form")!.requestSubmit();
  });
}

function menuTrigger(groupName: string) {
  return body().querySelector<HTMLButtonElement>(`button[aria-label="Thao tác nhóm ${groupName}"]`)!;
}

/** Radix mở menu bằng pointerdown; jsdom không có PointerEvent nên dùng MouseEvent cùng tên. */
async function openMenu(groupName: string) {
  await act(async () => {
    menuTrigger(groupName).dispatchEvent(new MouseEvent("pointerdown", { bubbles: true, cancelable: true, button: 0 }));
  });
}

async function clickMenuItem(label: string) {
  const item = await vi.waitFor(() => {
    const found = [...body().querySelectorAll('[data-slot="dropdown-menu-item"]')].find((node) =>
      node.textContent?.includes(label)
    );
    expect(found).toBeTruthy();
    return found as HTMLElement;
  });
  await act(async () => {
    item.click();
  });
}

describe("DocumentsPage — thêm, sửa, xóa nhóm tri thức", () => {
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
    window.history.replaceState(null, "", "/admin");
    mockGroups.list.mockResolvedValue([G1, G2]);
    mockGroups.get.mockImplementation(async (id: string) => dataset(id === "g1" ? G1 : G2));
    mockDocuments.list.mockResolvedValue({
      documents: [doc("d1", "g1", "Quy chế đào tạo"), doc("d2", "g1", "Sổ tay"), doc("d3", "g2", "Biểu phí")],
    });
    container = document.createElement("div");
    document.body.appendChild(container);
    root = createRoot(container);
  });

  afterEach(() => {
    act(() => root.unmount());
    container.remove();
    window.history.replaceState(null, "", "/admin");
  });

  async function renderPage() {
    await act(async () => {
      root.render(<DocumentsPage />);
    });
    await vi.waitFor(() => expect(container.textContent).toContain("Học phí"));
  }

  it("thêm nhóm: kiểm tra phía client, lỗi 409/422 tại trường, tạo xong thẻ mới xuất hiện ngay", async () => {
    await renderPage();
    await act(async () => buttonByText(container, "Thêm nhóm")!.click());
    expect(dialog().textContent).toContain("Thêm nhóm tri thức");

    // Thiếu tên và phòng ban → báo tại trường, không gọi API.
    await submitDialog();
    expect(dialog().textContent).toContain("Nhập tên nhóm.");
    expect(dialog().textContent).toContain("Nhập phòng ban phụ trách.");
    expect(inputByLabel(dialog(), "Tên nhóm").getAttribute("aria-invalid")).toBe("true");
    expect(mockGroups.create).not.toHaveBeenCalled();

    // Tên trùng → 409 hiện dưới ô tên.
    setValue(inputByLabel(dialog(), "Tên nhóm"), "học VỤ");
    setValue(inputByLabel(dialog(), "Phòng ban phụ trách"), "Phòng CTSV");
    mockGroups.create.mockRejectedValueOnce(new ApiError({ status: 409, detail: "Nhóm “học VỤ” đã tồn tại." }));
    await submitDialog();
    const nameInput = inputByLabel(dialog(), "Tên nhóm");
    expect(nameInput.getAttribute("aria-invalid")).toBe("true");
    expect(document.getElementById(nameInput.getAttribute("aria-describedby")!)?.textContent).toBe(
      "Nhóm “học VỤ” đã tồn tại."
    );

    // 422 theo loc → dưới ô liên hệ.
    setValue(inputByLabel(dialog(), "Tên nhóm"), "Ký túc xá");
    mockGroups.create.mockRejectedValueOnce(
      new ApiError({
        status: 422,
        detail: "contact: Value error, Thông tin liên hệ tối đa 255 ký tự.",
        payload: { detail: [{ loc: ["body", "contact"], msg: "Value error, Thông tin liên hệ tối đa 255 ký tự." }] },
      })
    );
    await submitDialog();
    expect(inputByLabel(dialog(), "Liên hệ").getAttribute("aria-invalid")).toBe("true");
    expect(dialog().textContent).toContain("Thông tin liên hệ tối đa 255 ký tự.");

    // Tạo thành công, đặt làm mặc định.
    const created: KnowledgeGroup = {
      id: "g3",
      name: "Ký túc xá",
      department: "Phòng CTSV",
      contact: null,
      is_default: true,
      is_enabled: true,
    };
    mockGroups.create.mockResolvedValueOnce(dataset(created, { document_count: 0, chunk_count: 0 }));
    mockGroups.list.mockResolvedValue([{ ...G1, is_default: false }, G2, created]);
    const defaultSwitch = dialog().querySelector<HTMLButtonElement>('button[role="switch"][aria-checked="false"]')!;
    await act(async () => defaultSwitch.click());
    expect(dialog().textContent).toContain("Nhóm “Học vụ” sẽ thôi là nhóm mặc định.");
    await submitDialog();

    expect(mockGroups.create).toHaveBeenLastCalledWith({
      name: "Ký túc xá",
      department: "Phòng CTSV",
      enabled: true,
      is_default: true,
    });
    await vi.waitFor(() => expect(container.textContent).toContain("Ký túc xá"));
    expect(mockNotify.success).toHaveBeenCalledWith("Đã tạo nhóm “Ký túc xá”");
    await vi.waitFor(() => expect(body().querySelector('[data-slot="dialog-content"]')).toBeNull());
    expect(window.location.pathname).toBe("/admin");
  });

  it("menu thẻ mở bằng bàn phím, không lồng button và bấm menu không mở nhóm", async () => {
    await renderPage();
    const trigger = menuTrigger("Học vụ");
    expect(trigger.closest("button[data-card-open]")).toBeNull();
    expect(container.querySelector("button button")).toBeNull();

    await act(async () => {
      trigger.focus();
      trigger.dispatchEvent(new KeyboardEvent("keydown", { key: "Enter", bubbles: true, cancelable: true }));
    });
    await vi.waitFor(() => expect(body().querySelector('[data-slot="dropdown-menu-content"]')).not.toBeNull());
    const items = [...body().querySelectorAll('[data-slot="dropdown-menu-item"]')].map((node) => node.textContent);
    expect(items).toEqual(["Sửa nhóm…", "Tắt nhóm", "Xóa nhóm…"]);
    expect(window.location.pathname).toBe("/admin");
    // Bấm chuột vào nút menu cũng không mở nhóm.
    await act(async () => trigger.click());
    expect(window.location.pathname).toBe("/admin");
  });

  it("sửa nhóm: điền sẵn từ GET /datasets/{id}, chỉ gửi trường đổi, danh sách nhóm ở chuyển nhóm cập nhật", async () => {
    await renderPage();
    await openMenu("Học phí");
    await clickMenuItem("Sửa nhóm…");
    await vi.waitFor(() => expect(inputByLabel(dialog(), "Tên nhóm").value).toBe("Học phí"));
    expect(mockGroups.get).toHaveBeenCalledWith("g2", expect.anything());
    expect(inputByLabel(dialog(), "Liên hệ").value).toBe("taichinh@ptit.edu.vn");

    const renamed = { ...G2, name: "Học phí 2027", contact: null };
    mockGroups.update.mockResolvedValueOnce(dataset(renamed));
    mockGroups.list.mockResolvedValue([G1, renamed]);
    setValue(inputByLabel(dialog(), "Tên nhóm"), "Học phí 2027");
    setValue(inputByLabel(dialog(), "Liên hệ"), "");
    await submitDialog();

    expect(mockGroups.update).toHaveBeenCalledWith("g2", { name: "Học phí 2027", clear_contact: true });
    await vi.waitFor(() => expect(container.textContent).toContain("Học phí 2027"));
    expect(mockNotify.success).toHaveBeenCalledWith("Đã lưu nhóm “Học phí 2027”");

    // Mở nhóm còn lại rồi chuyển tài liệu: nhóm đích mang tên mới.
    await act(async () => buttonByText(container, "Học vụ")!.click());
    await vi.waitFor(() => expect(container.textContent).toContain("Quy chế đào tạo"));
    const rowTrigger = container.querySelector<HTMLButtonElement>('button[aria-label="Thao tác"]')!;
    await act(async () => {
      rowTrigger.dispatchEvent(new MouseEvent("pointerdown", { bubbles: true, cancelable: true, button: 0 }));
    });
    await clickMenuItem("Chuyển nhóm…");
    const trigger = dialog().querySelector<HTMLButtonElement>('button[aria-label="Nhóm đích"]')!;
    await act(async () => {
      trigger.focus();
      trigger.dispatchEvent(new KeyboardEvent("keydown", { key: "ArrowDown", bubbles: true }));
    });
    const options = [...document.body.querySelectorAll<HTMLElement>('[role="option"]')].map((option) =>
      option.textContent?.trim()
    );
    expect(options).toContain("Học phí 2027");
    expect(options).not.toContain("Học phí");
  });

  it("sửa nhóm mặc định: công tắc bật bị khóa kèm giải thích, không tắt được", async () => {
    await renderPage();
    await openMenu("Học vụ");
    await clickMenuItem("Sửa nhóm…");
    await vi.waitFor(() => expect(inputByLabel(dialog(), "Tên nhóm").value).toBe("Học vụ"));
    const enabledSwitch = inputByLabel(dialog(), "Bật nhóm") as unknown as HTMLButtonElement;
    expect(enabledSwitch.getAttribute("role")).toBe("switch");
    expect(enabledSwitch.getAttribute("aria-checked")).toBe("true");
    expect(enabledSwitch.disabled).toBe(true);
    expect(dialog().textContent).toContain("Nhóm mặc định luôn bật");

    // Không còn nút xác nhận tắt nhóm; gửi form không đổi gì thì chỉ đóng hộp thoại.
    expect(buttonByText(dialog(), "Vẫn tắt nhóm")).toBeUndefined();
    await submitDialog();
    expect(mockGroups.update).not.toHaveBeenCalled();
  });

  it("tick mặc định cho nhóm đang tắt thì công tắc tự bật và payload gửi enabled: true", async () => {
    const G3: KnowledgeGroup = { ...G2, id: "g3", name: "Học bổng", is_enabled: false };
    mockGroups.list.mockResolvedValue([G1, G2, G3]);
    mockGroups.get.mockResolvedValue(dataset(G3));
    await renderPage();
    await openMenu("Học bổng");
    await clickMenuItem("Sửa nhóm…");
    await vi.waitFor(() => expect(inputByLabel(dialog(), "Tên nhóm").value).toBe("Học bổng"));
    const [enabledSwitch, defaultSwitch] = dialog().querySelectorAll<HTMLButtonElement>('button[role="switch"]');
    expect(enabledSwitch.getAttribute("aria-checked")).toBe("false");
    expect(enabledSwitch.disabled).toBe(false);

    const updated = { ...G3, is_default: true, is_enabled: true };
    mockGroups.update.mockResolvedValueOnce(dataset(updated));
    mockGroups.list.mockResolvedValue([{ ...G1, is_default: false }, G2, updated]);
    await act(async () => defaultSwitch.click());
    // Tick mặc định kéo công tắc sang bật và khóa lại ở trạng thái bật.
    expect(defaultSwitch.getAttribute("aria-checked")).toBe("true");
    expect(enabledSwitch.getAttribute("aria-checked")).toBe("true");
    expect(enabledSwitch.disabled).toBe(true);

    await submitDialog();
    expect(mockGroups.update).toHaveBeenLastCalledWith("g3", { enabled: true, is_default: true });
  });

  it("menu nhóm có nút Tắt/Bật nhóm gửi PATCH enabled, tải lại danh sách; nhóm mặc định không tắt được", async () => {
    await renderPage();

    // Nhóm mặc định đang bật: mục "Tắt nhóm" bị vô hiệu.
    await openMenu("Học vụ");
    const locked = await vi.waitFor(() => {
      const found = [...body().querySelectorAll('[data-slot="dropdown-menu-item"]')].find((node) =>
        node.textContent?.includes("Tắt nhóm")
      );
      expect(found).toBeTruthy();
      return found as HTMLElement;
    });
    expect(locked.getAttribute("aria-disabled")).toBe("true");
    await act(async () => locked.click());
    expect(mockGroups.update).not.toHaveBeenCalled();
    await act(async () => {
      document.dispatchEvent(new KeyboardEvent("keydown", { key: "Escape", bubbles: true }));
    });

    const off = { ...G2, is_enabled: false };
    mockGroups.update.mockResolvedValueOnce(dataset(off));
    mockGroups.list.mockResolvedValue([G1, off]);
    await openMenu("Học phí");
    await clickMenuItem("Tắt nhóm");
    expect(mockGroups.update).toHaveBeenLastCalledWith("g2", { enabled: false });
    expect(mockNotify.success).toHaveBeenLastCalledWith(
      "Đã tắt nhóm “Học phí”",
      "Sinh viên không nhận được câu trả lời từ tài liệu của nhóm."
    );
    await vi.waitFor(() => expect(container.textContent).toContain("Đang tắt"));

    mockGroups.update.mockResolvedValueOnce(dataset(G2));
    mockGroups.list.mockResolvedValue([G1, G2]);
    await openMenu("Học phí");
    await clickMenuItem("Bật nhóm");
    expect(mockGroups.update).toHaveBeenLastCalledWith("g2", { enabled: true });
    expect(mockNotify.success).toHaveBeenLastCalledWith("Đã bật nhóm “Học phí”", undefined);
    await vi.waitFor(() => expect(container.textContent).not.toContain("Đang tắt"));
  });

  it("tắt nhóm lỗi thì báo lỗi, không tải lại", async () => {
    await renderPage();
    mockGroups.update.mockRejectedValueOnce(new ApiError({ status: 409, detail: "Nhóm mặc định luôn bật, không thể tắt." }));
    const listCalls = mockGroups.list.mock.calls.length;
    await openMenu("Học phí");
    await clickMenuItem("Tắt nhóm");
    expect(mockNotify.error).toHaveBeenCalledWith("Không tắt được nhóm", "Nhóm mặc định luôn bật, không thể tắt.");
    expect(mockGroups.list.mock.calls.length).toBe(listCalls);
  });

  it("xóa nhóm: hiện số tài liệu/đoạn, không cần gõ tên, lỗi 409 trong hộp thoại, xóa xong tải lại", async () => {
    await renderPage();
    await openMenu("Học vụ");
    await clickMenuItem("Xóa nhóm…");
    await vi.waitFor(() => expect(dialog().textContent).toContain("Nhóm bị xóa cùng 2 tài liệu và 40 đoạn."));
    expect(dialog().textContent).toContain("Không hoàn tác được.");
    expect(dialog().textContent).toContain("Đây là nhóm mặc định.");

    const confirm = () => buttonByText(dialog(), "Xóa nhóm")!;
    // Bỏ bước gõ lại tên nhóm: nút xóa bật ngay khi đã nạp số tài liệu/đoạn.
    expect(dialog().querySelector("input")).toBeNull();
    expect(confirm().disabled).toBe(false);

    mockGroups.remove.mockRejectedValueOnce(
      new ApiError({ status: 409, detail: "Nhóm còn tài liệu đang tải lên, xử lý hoặc trích xuất; hãy chờ job hiện tại xong." })
    );
    await act(async () => confirm().click());
    expect(dialog().querySelector('[role="alert"]')?.textContent).toContain("đang tải lên, xử lý hoặc trích xuất");

    mockGroups.remove.mockResolvedValueOnce({ id: "g1", deleted: true, documents: 2, chunks: 40 });
    mockGroups.list.mockResolvedValue([G2]);
    mockDocuments.list.mockResolvedValue({ documents: [doc("d3", "g2", "Biểu phí")] });
    const listCalls = mockDocuments.list.mock.calls.length;
    await act(async () => confirm().click());

    expect(mockGroups.remove).toHaveBeenLastCalledWith("g1");
    expect(mockNotify.success).toHaveBeenCalledWith("Đã xóa nhóm “Học vụ”", "Đã xóa 2 tài liệu và 40 đoạn.");
    await vi.waitFor(() => expect(container.textContent).not.toContain("Học vụ"));
    expect(mockDocuments.list.mock.calls.length).toBeGreaterThan(listCalls);
    expect(body().querySelector('[data-slot="dialog-content"]')).toBeNull();
  });

  it("xóa nhóm đang mở thì về /admin; sửa ở đầu trang nhóm cập nhật tiêu đề", async () => {
    window.history.replaceState(null, "", "/admin/groups/g2");
    await act(async () => {
      root.render(<DocumentsPage />);
    });
    await vi.waitFor(() => expect(container.querySelector("h1")?.textContent).toBe("Học phí"));
    expect(container.textContent).toContain("Phòng Tài chính · taichinh@ptit.edu.vn");

    await openMenu("Học phí");
    await clickMenuItem("Sửa nhóm…");
    await vi.waitFor(() => expect(inputByLabel(dialog(), "Phòng ban phụ trách").value).toBe("Phòng Tài chính"));
    const moved = { ...G2, department: "Phòng KH-TC" };
    mockGroups.update.mockResolvedValueOnce(dataset(moved));
    mockGroups.list.mockResolvedValue([G1, moved]);
    setValue(inputByLabel(dialog(), "Phòng ban phụ trách"), "Phòng KH-TC");
    await submitDialog();
    expect(mockGroups.update).toHaveBeenCalledWith("g2", { department: "Phòng KH-TC" });
    await vi.waitFor(() => expect(container.textContent).toContain("Phòng KH-TC · taichinh@ptit.edu.vn"));

    await openMenu("Học phí");
    await clickMenuItem("Xóa nhóm…");
    await vi.waitFor(() => expect(buttonByText(dialog(), "Xóa nhóm")!.disabled).toBe(false));
    mockGroups.remove.mockResolvedValueOnce({ id: "g2", deleted: true, documents: 2, chunks: 40 });
    mockGroups.list.mockResolvedValue([G1]);
    await act(async () => buttonByText(dialog(), "Xóa nhóm")!.click());

    await vi.waitFor(() => expect(window.location.pathname).toBe("/admin"));
    expect(container.textContent).not.toContain("Không tìm thấy nhóm tri thức");
  });

  it("nhóm không tồn tại: không nháy khi đang tải hay lỗi mạng, tải xong hiện trạng thái không tìm thấy", async () => {
    window.history.replaceState(null, "", "/admin/groups/nhom-da-xoa");
    let resolveGroups!: (value: KnowledgeGroup[]) => void;
    mockGroups.list.mockReturnValueOnce(new Promise((resolve) => (resolveGroups = resolve)));
    await act(async () => {
      root.render(<DocumentsPage />);
    });
    expect(container.textContent).not.toContain("Không tìm thấy");
    expect(container.querySelector('[aria-label="Đang tải nhóm tri thức"]')).not.toBeNull();

    await act(async () => resolveGroups([G1, G2]));
    await vi.waitFor(() => expect(container.textContent).toContain("Không tìm thấy nhóm tri thức"));
    expect(container.querySelector('[role="tab"]')).toBeNull();
    expect(menuTrigger("Học vụ")).toBeNull();
    await act(async () => buttonByText(container, "Về danh sách nhóm")!.click());
    expect(window.location.pathname).toBe("/admin");
  });

  it("lỗi tải danh sách nhóm hiện lỗi kèm thử lại, không kết luận nhóm không tồn tại", async () => {
    window.history.replaceState(null, "", "/admin/groups/g1");
    mockGroups.list.mockRejectedValueOnce(new ApiError({ status: 0, code: "network", detail: "Mất mạng." }));
    await act(async () => {
      root.render(<DocumentsPage />);
    });
    await vi.waitFor(() => expect(container.textContent).toContain("Không tải được danh sách nhóm tri thức."));
    expect(container.textContent).not.toContain("Không tìm thấy");

    await act(async () => buttonByText(container, "Thử lại")!.click());
    await vi.waitFor(() => expect(container.querySelector("h1")?.textContent).toBe("Học vụ"));
    expect(container.textContent).not.toContain("Không tải được danh sách nhóm tri thức.");
  });
});
