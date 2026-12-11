import { act } from "react";
import { createRoot, type Root } from "react-dom/client";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { ApiError } from "@/api/errors";

const mockMaintenance = { chunkAll: vi.fn(), reembed: vi.fn() };
const mockDocuments = { job: vi.fn() };
const mockNotify = { success: vi.fn(), error: vi.fn(), info: vi.fn(), loading: vi.fn(), dismiss: vi.fn() };

vi.mock("@/api/admin", () => ({ maintenance: mockMaintenance, documents: mockDocuments }));
vi.mock("@/lib/notify", () => ({ notify: mockNotify }));

const { MaintenanceMenu } = await import("./MaintenanceMenu");

(globalThis as typeof globalThis & { IS_REACT_ACT_ENVIRONMENT?: boolean }).IS_REACT_ACT_ENVIRONMENT = true;

const byText = (scope: ParentNode, selector: string, text: string) =>
  [...scope.querySelectorAll<HTMLElement>(selector)].find((el) => el.textContent?.trim() === text);

describe("MaintenanceMenu", () => {
  let container: HTMLDivElement;
  let root: Root;
  const onChanged = vi.fn();

  beforeEach(async () => {
    vi.clearAllMocks();
    container = document.createElement("div");
    document.body.appendChild(container);
    root = createRoot(container);
    await act(async () => {
      root.render(<MaintenanceMenu onChanged={onChanged} />);
    });
  });

  afterEach(() => {
    act(() => root.unmount());
    container.remove();
  });

  async function chooseItem(label: string) {
    const trigger = byText(container, "button", "Bảo trì kho")!;
    await act(async () => {
      trigger.dispatchEvent(new KeyboardEvent("keydown", { key: "Enter", bubbles: true }));
    });
    const item = byText(document.body, '[role="menuitem"]', label)!;
    expect(item).toBeTruthy();
    await act(async () => {
      item.click();
    });
  }

  const dialogButton = (text: string) => byText(document.body, '[role="dialog"] button', text) as HTMLButtonElement | undefined;

  it("menu chỉ có hai mục, không có nạp lại toàn kho từ đĩa", async () => {
    const trigger = byText(container, "button", "Bảo trì kho")!;
    await act(async () => {
      trigger.dispatchEvent(new KeyboardEvent("keydown", { key: "Enter", bubbles: true }));
    });

    const labels = [...document.body.querySelectorAll('[role="menuitem"]')].map((el) => el.textContent?.trim());
    expect(labels).toEqual(["Chia lại đoạn toàn kho", "Nhúng lại toàn kho"]);
  });

  it("chia lại đoạn chỉ gọi API sau khi xác nhận; hủy thì không gọi", async () => {
    mockMaintenance.chunkAll.mockResolvedValue({ documents: 3, chunks: 40, skipped: 1 });
    await chooseItem("Chia lại đoạn toàn kho");

    expect(document.body.textContent).toContain("toàn bộ bộ nhớ đệm bị hủy");
    expect(document.body.textContent).toContain("Không chạy khi đang đo thực nghiệm");
    await act(async () => {
      dialogButton("Hủy")!.click();
    });
    expect(mockMaintenance.chunkAll).not.toHaveBeenCalled();

    await chooseItem("Chia lại đoạn toàn kho");
    await act(async () => {
      dialogButton("Chia lại đoạn")!.click();
    });

    await vi.waitFor(() => expect(mockMaintenance.chunkAll).toHaveBeenCalledTimes(1));
    expect(mockNotify.success).toHaveBeenCalledWith("Đã chia lại đoạn toàn kho", "3 tài liệu, 40 đoạn, bỏ qua 1.");
    expect(onChanged).toHaveBeenCalled();
  });

  it("lỗi chia lại đoạn hiện thông điệp của máy chủ trong hộp thoại", async () => {
    mockMaintenance.chunkAll.mockRejectedValue(new ApiError({ status: 503, detail: "Mô hình nhúng chưa sẵn sàng: thiếu khóa." }));
    await chooseItem("Chia lại đoạn toàn kho");

    await act(async () => {
      dialogButton("Chia lại đoạn")!.click();
    });

    await vi.waitFor(() =>
      expect(document.body.querySelector('[role="dialog"]')?.textContent).toContain("Mô hình nhúng chưa sẵn sàng: thiếu khóa.")
    );
    expect(dialogButton("Chia lại đoạn")).toBeTruthy();
  });

  it("nhúng lại mặc định chỉ đoạn cần nhúng rồi hiện tiến trình của job", async () => {
    mockMaintenance.reembed.mockResolvedValue({ id: "job-1", status: "running", progress: 10, progress_message: "Đang nhúng" });
    await chooseItem("Nhúng lại toàn kho");

    await act(async () => {
      dialogButton("Nhúng lại")!.click();
    });

    await vi.waitFor(() => expect(mockMaintenance.reembed).toHaveBeenCalledWith(false));
    await vi.waitFor(() => expect(container.textContent).toContain("Đang nhúng (10%)"));
  });
});
