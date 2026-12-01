import { act } from "react";
import { createRoot, type Root } from "react-dom/client";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { ApiError } from "../api/errors";

const mockStudentLogin = vi.fn();

vi.mock("../api/student", () => ({
  auth: {
    studentLogin: mockStudentLogin,
  },
}));

const { LoginPage } = await import("./LoginPage");

(globalThis as typeof globalThis & { IS_REACT_ACT_ENVIRONMENT?: boolean }).IS_REACT_ACT_ENVIRONMENT = true;

function setInputValue(input: HTMLInputElement, value: string) {
  act(() => {
    const setter = Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, "value")!.set!;
    setter.call(input, value);
    input.dispatchEvent(new Event("input", { bubbles: true }));
    input.dispatchEvent(new Event("change", { bubbles: true }));
  });
}

describe("C1 chat LoginPage", () => {
  let container: HTMLDivElement;
  let root: Root;

  beforeEach(() => {
    vi.clearAllMocks();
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

  it("hiển thị thông tin giới thiệu, minh họa và gửi đăng nhập thành công", async () => {
    const onSignedIn = vi.fn();
    mockStudentLogin.mockResolvedValue({
      user: { student_code: "B24DCCN001", full_name: "Nguyễn Văn A", cohort: "D24", major: "CNTT", role: "student" },
    });

    act(() => {
      root.render(<LoginPage onSignedIn={onSignedIn} />);
    });

    expect(container.textContent).toContain("Trợ lý học vụ PTIT");
    expect(container.querySelector("img")?.getAttribute("alt")).toContain("Minh họa");

    const codeInput = container.querySelector<HTMLInputElement>("#student-code")!;
    const passInput = container.querySelector<HTMLInputElement>("#student-password")!;
    setInputValue(codeInput, " B24DCCN001 ");
    setInputValue(passInput, "secret123");

    await act(async () => {
      container.querySelector("form")!.dispatchEvent(new Event("submit", { bubbles: true, cancelable: true }));
    });

    expect(mockStudentLogin).toHaveBeenCalledWith("B24DCCN001", "secret123");
    expect(onSignedIn).toHaveBeenCalledWith(
      expect.objectContaining({ student_code: "B24DCCN001" })
    );
  });

  it("báo lỗi nguyên văn từ backend và đánh dấu ô sai khi đăng nhập thất bại", async () => {
    const onSignedIn = vi.fn();
    mockStudentLogin.mockRejectedValue(new ApiError({ detail: "Sai mã sinh viên hoặc mật khẩu.", status: 401 }));

    act(() => {
      root.render(<LoginPage onSignedIn={onSignedIn} />);
    });

    const codeInput = container.querySelector<HTMLInputElement>("#student-code")!;
    const passInput = container.querySelector<HTMLInputElement>("#student-password")!;
    setInputValue(codeInput, "B24DCCN001");
    setInputValue(passInput, "sai");

    await act(async () => {
      container.querySelector("form")!.dispatchEvent(new Event("submit", { bubbles: true, cancelable: true }));
    });

    const alert = container.querySelector('[role="alert"]');
    expect(alert?.textContent).toContain("Sai mã sinh viên hoặc mật khẩu.");
    expect(codeInput.getAttribute("aria-invalid")).toBe("true");
    expect(passInput.getAttribute("aria-invalid")).toBe("true");
    expect(onSignedIn).not.toHaveBeenCalled();
  });

  it("không gọi API khi bỏ trống mã sinh viên hoặc mật khẩu", async () => {
    act(() => {
      root.render(<LoginPage onSignedIn={vi.fn()} />);
    });

    await act(async () => {
      container.querySelector("form")!.dispatchEvent(new Event("submit", { bubbles: true, cancelable: true }));
    });

    expect(mockStudentLogin).not.toHaveBeenCalled();
    expect(container.querySelector('[role="alert"]')?.textContent).toContain("Nhập mã sinh viên và mật khẩu.");
  });
});
