import { act } from "react";
import { createRoot, type Root } from "react-dom/client";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import type { ServerHealth } from "./useServerHealth";

const mockApi = vi.fn();
vi.mock("@/api/http", () => ({ api: (...args: unknown[]) => mockApi(...args) }));

const { useServerHealth } = await import("./useServerHealth");

(globalThis as typeof globalThis & { IS_REACT_ACT_ENVIRONMENT?: boolean }).IS_REACT_ACT_ENVIRONMENT = true;

function Probe({ onState }: { onState: (state: ServerHealth) => void }) {
  onState(useServerHealth());
  return null;
}

describe("useServerHealth", () => {
  let container: HTMLDivElement;
  let root: Root;
  let latest: ServerHealth;

  beforeEach(() => {
    vi.clearAllMocks();
    vi.useFakeTimers();
    container = document.createElement("div");
    document.body.appendChild(container);
    root = createRoot(container);
    latest = "unknown";
  });

  afterEach(() => {
    act(() => root.unmount());
    container.remove();
    vi.useRealTimers();
  });

  it("ok khi /health trả ok, degraded khi trả degraded, down khi lỗi mạng; kiểm tra lại mỗi 60 giây", async () => {
    mockApi.mockResolvedValueOnce({ status: "ok" });
    await act(async () => {
      root.render(<Probe onState={(state) => (latest = state)} />);
    });
    expect(mockApi).toHaveBeenCalledWith("health", expect.objectContaining({ signal: expect.any(AbortSignal) }));
    expect(latest).toBe("ok");

    mockApi.mockResolvedValueOnce({ status: "degraded" });
    await act(async () => {
      await vi.advanceTimersByTimeAsync(60_000);
    });
    expect(latest).toBe("degraded");

    mockApi.mockRejectedValueOnce(new Error("Failed to fetch"));
    await act(async () => {
      await vi.advanceTimersByTimeAsync(60_000);
    });
    expect(latest).toBe("down");
    expect(mockApi).toHaveBeenCalledTimes(3);
  });

  it("có lại mạng thì kiểm tra ngay; tab ẩn thì dừng kiểm tra", async () => {
    mockApi.mockResolvedValue({ status: "ok" });
    await act(async () => {
      root.render(<Probe onState={(state) => (latest = state)} />);
    });
    expect(mockApi).toHaveBeenCalledTimes(1);

    await act(async () => {
      window.dispatchEvent(new Event("online"));
    });
    expect(mockApi).toHaveBeenCalledTimes(2);

    const visibility = vi.spyOn(document, "visibilityState", "get").mockReturnValue("hidden");
    await act(async () => {
      document.dispatchEvent(new Event("visibilitychange"));
      await vi.advanceTimersByTimeAsync(180_000);
    });
    expect(mockApi).toHaveBeenCalledTimes(2);
    visibility.mockRestore();
  });
});
