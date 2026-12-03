import { act } from "react";
import { createRoot, type Root } from "react-dom/client";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

const mockJobs = vi.fn();

vi.mock("@/api/admin", () => ({
  documents: { jobs: mockJobs },
}));

const { ExtractJobsPanel } = await import("./ExtractJobsPanel");

(globalThis as typeof globalThis & { IS_REACT_ACT_ENVIRONMENT?: boolean }).IS_REACT_ACT_ENVIRONMENT = true;

function job(overrides: Record<string, unknown> = {}) {
  return {
    id: "job-1",
    kind: "extract",
    status: "running",
    document_id: "d1",
    dataset_id: "g1",
    file_name: "quy-che.pdf",
    error: null,
    result: null,
    progress: 42,
    progress_message: "Đang trích xuất 5/14 trang",
    ...overrides,
  };
}

describe("ExtractJobsPanel", () => {
  let container: HTMLDivElement;
  let root: Root;

  beforeEach(() => {
    vi.clearAllMocks();
    container = document.createElement("div");
    document.body.appendChild(container);
    root = createRoot(container);
  });

  afterEach(() => {
    act(() => root.unmount());
    container.remove();
  });

  it("không hiện gì khi nhóm không có job", async () => {
    mockJobs.mockResolvedValue({ jobs: [] });
    await act(async () => {
      root.render(<ExtractJobsPanel groupId="g1" onFinished={vi.fn()} />);
    });
    await vi.waitFor(() => expect(mockJobs).toHaveBeenCalledWith(expect.objectContaining({ dataset_id: "g1" })));

    expect(container.querySelector('[aria-label="Tiến trình trích xuất"]')).toBeNull();
  });

  it("hiện thanh tiến trình và phần trăm của job đang chạy", async () => {
    mockJobs.mockResolvedValue({ jobs: [job()] });
    await act(async () => {
      root.render(<ExtractJobsPanel groupId="g1" onFinished={vi.fn()} />);
    });

    const panel = await vi.waitFor(() => container.querySelector('[aria-label="Tiến trình trích xuất"]')!);
    expect(panel.textContent).toContain("Trích xuất tài liệu");
    expect(panel.textContent).toContain("quy-che.pdf");
    expect(panel.textContent).toContain("42%");
    expect(panel.textContent).toContain("Đang trích xuất 5/14 trang");
    const bar = panel.querySelector('[role="progressbar"]')!;
    expect(bar.getAttribute("aria-valuenow")).toBe("42");
    expect(bar.querySelector("div")?.getAttribute("style")).toContain("width: 42%");
  });

  it("job xong thì báo hoàn tất và gọi onFinished một lần", async () => {
    mockJobs
      .mockResolvedValueOnce({ jobs: [job()] })
      .mockResolvedValue({ jobs: [job({ status: "succeeded", progress: 100, progress_message: "Hoàn tất" })] });
    const onFinished = vi.fn();

    await act(async () => {
      root.render(<ExtractJobsPanel groupId="g1" onFinished={onFinished} />);
    });
    await vi.waitFor(() => expect(container.textContent).toContain("42%"));

    await vi.waitFor(() => expect(container.textContent).toContain("Đã xong quy-che.pdf"), { timeout: 4000 });
    expect(onFinished).toHaveBeenCalledTimes(1);
    expect(container.querySelector('[role="progressbar"]')).toBeNull();
  });

  it("job lỗi thì hiện lý do từ backend", async () => {
    mockJobs
      .mockResolvedValueOnce({ jobs: [job()] })
      .mockResolvedValue({
        jobs: [job({ status: "failed", progress: 38, error: "Mô hình nhúng chưa sẵn sàng" })],
      });

    await act(async () => {
      root.render(<ExtractJobsPanel groupId="g1" onFinished={vi.fn()} />);
    });

    await vi.waitFor(() => expect(container.textContent).toContain("Mô hình nhúng chưa sẵn sàng"), { timeout: 4000 });
    expect(container.textContent).not.toContain("Đã xong");
  });
});
