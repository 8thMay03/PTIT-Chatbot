import { act } from "react";
import { createRoot, type Root } from "react-dom/client";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { installViewport } from "@/test/viewport";

vi.mock("@/api/admin", () => ({
  // Không có số đếm để nhãn mục điều hướng đứng riêng.
  documents: { list: vi.fn().mockRejectedValue(new Error("offline")) },
  adminFeedback: { list: vi.fn().mockRejectedValue(new Error("offline")) },
}));

const { AdminLayout } = await import("./AdminLayout");

(globalThis as typeof globalThis & { IS_REACT_ACT_ENVIRONMENT?: boolean }).IS_REACT_ACT_ENVIRONMENT = true;

function openMenuButton(): HTMLButtonElement {
  const button = document.querySelector<HTMLButtonElement>('button[aria-label="Mở điều hướng"]');
  if (!button) throw new Error("Không thấy nút mở điều hướng");
  return button;
}

describe("AdminLayout ở màn hẹp", () => {
  let container: HTMLDivElement;
  let root: Root;
  let viewport: ReturnType<typeof installViewport>;

  beforeEach(() => {
    viewport = installViewport(390);
    window.history.replaceState(null, "", "/admin/config/tuning");
    container = document.createElement("div");
    document.body.appendChild(container);
    root = createRoot(container);
  });

  afterEach(() => {
    act(() => root.unmount());
    container.remove();
    viewport.restore();
  });

  async function renderLayout() {
    await act(async () => {
      root.render(
        <AdminLayout route={{ page: "config", tab: "tuning" }} onLogout={vi.fn()}>
          <div>Nội dung</div>
        </AdminLayout>
      );
    });
  }

  it("nút trên thanh đầu trang mở Sheet chứa cùng các mục điều hướng", async () => {
    await renderLayout();
    expect(document.querySelector('[role="dialog"]')).toBeNull();

    await act(async () => openMenuButton().click());

    const dialog = document.querySelector<HTMLElement>('[role="dialog"]');
    expect(dialog).not.toBeNull();
    const labels = Array.from(dialog!.querySelectorAll("a")).map((a) => a.textContent);
    expect(labels).toEqual(["Tài liệu tri thức", "Phản hồi", "Cấu hình"]);
    expect(dialog!.querySelector('a[aria-current="page"]')?.textContent).toBe("Cấu hình");
  });

  it("bấm một mục điều hướng trong Sheet thì chuyển trang và đóng Sheet", async () => {
    await renderLayout();
    await act(async () => openMenuButton().click());

    const feedback = Array.from(document.querySelectorAll<HTMLAnchorElement>('[role="dialog"] a')).find(
      (a) => a.textContent === "Phản hồi"
    )!;
    await act(async () => feedback.click());

    expect(window.location.pathname).toBe("/admin/feedback");
    expect(document.querySelector('[role="dialog"]')).toBeNull();
  });

  it("màn hình rộng tới md thì đóng Sheet đang mở", async () => {
    await renderLayout();
    await act(async () => openMenuButton().click());
    expect(document.querySelector('[role="dialog"]')).not.toBeNull();

    await act(async () => viewport.setWidth(1024));

    expect(document.querySelector('[role="dialog"]')).toBeNull();
    expect(openMenuButton().getAttribute("aria-expanded")).toBe("false");
  });
});
