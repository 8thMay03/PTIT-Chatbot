import { afterEach, describe, expect, it, vi } from "vitest";
import { copyText } from "./clipboard";

function setClipboard(value: unknown, secure: boolean) {
  Object.defineProperty(navigator, "clipboard", { configurable: true, value });
  Object.defineProperty(window, "isSecureContext", { configurable: true, value: secure });
}

describe("copyText", () => {
  afterEach(() => {
    vi.restoreAllMocks();
  });

  it("dùng navigator.clipboard khi là secure context", async () => {
    const writeText = vi.fn().mockResolvedValue(undefined);
    setClipboard({ writeText }, true);

    await expect(copyText("Học phí")).resolves.toBe(true);
    expect(writeText).toHaveBeenCalledWith("Học phí");
  });

  it("không phải secure context thì dùng textarea ẩn và execCommand", async () => {
    const writeText = vi.fn();
    setClipboard({ writeText }, false);
    const execCommand = vi.fn().mockReturnValue(true);
    Object.defineProperty(document, "execCommand", { configurable: true, value: execCommand });

    await expect(copyText("Học phí")).resolves.toBe(true);
    expect(writeText).not.toHaveBeenCalled();
    expect(execCommand).toHaveBeenCalledWith("copy");
    expect(document.querySelector("textarea")).toBeNull();
  });

  it("execCommand thất bại thì trả false", async () => {
    setClipboard(undefined, false);
    Object.defineProperty(document, "execCommand", { configurable: true, value: vi.fn().mockReturnValue(false) });

    await expect(copyText("Học phí")).resolves.toBe(false);
  });
});
