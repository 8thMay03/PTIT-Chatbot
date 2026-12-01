import { afterEach, describe, expect, it, vi } from "vitest";
import { ApiError } from "@/api/errors";
import { onUnauthorized, request } from "@/api/http";

function jsonResponse(body: unknown, status = 200) {
  return {
    ok: status >= 200 && status < 300,
    status,
    headers: { get: () => "application/json" },
    json: async () => body,
    text: async () => JSON.stringify(body),
  };
}

function textResponse(body: string, status = 200) {
  return {
    ok: status >= 200 && status < 300,
    status,
    headers: { get: () => "text/plain" },
    json: async () => ({}),
    text: async () => body,
  };
}

afterEach(() => {
  vi.unstubAllGlobals();
  vi.useRealTimers();
});

describe("request", () => {
  it("gửi cookie phiên (credentials include) và base URL mặc định /api", async () => {
    const fetchMock = vi.fn().mockResolvedValue(jsonResponse({ ok: true }));
    vi.stubGlobal("fetch", fetchMock);

    await request("documents");

    const [url, init] = fetchMock.mock.calls[0] as [string, RequestInit];
    expect(String(url).endsWith("/api/documents")).toBe(true);
    expect(init.credentials).toBe("include");
  });

  it("báo listener onUnauthorized khi response 401, kèm path đã chuẩn hoá", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue(jsonResponse({ detail: "Cần đăng nhập quản trị." }, 401))
    );
    const listener = vi.fn();
    const unsubscribe = onUnauthorized(listener);

    await expect(request("/config")).rejects.toMatchObject({ status: 401 });
    unsubscribe();
    await expect(request("config")).rejects.toMatchObject({ status: 401 });

    expect(listener).toHaveBeenCalledTimes(1);
    expect(listener.mock.calls[0][0].path).toBe("config");
    expect(listener.mock.calls[0][0].error).toBeInstanceOf(ApiError);
  });

  it("chuẩn hoá lỗi mạng thành ApiError mã network", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockRejectedValue(new TypeError("Failed to fetch"))
    );

    const error = await request("documents").catch((err: unknown) => err);

    expect(error).toBeInstanceOf(ApiError);
    expect((error as ApiError).status).toBe(0);
    expect((error as ApiError).code).toBe("network");
    expect((error as ApiError).detail).toContain("không gọi được API");
  });

  it("giữ detail của backend khi 4xx", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue(
        jsonResponse({ detail: "Tên tài liệu không hợp lệ." }, 422)
      )
    );

    const error = await request("documents", {
      method: "POST",
      body: { title: "" },
    }).catch((err: unknown) => err);

    expect(error).toBeInstanceOf(ApiError);
    expect((error as ApiError).status).toBe(422);
    expect((error as ApiError).detail).toBe("Tên tài liệu không hợp lệ.");
    expect((error as ApiError).payload).toEqual({ detail: "Tên tài liệu không hợp lệ." });
  });

  it("giữ mã trạng thái và nội dung lỗi khi 5xx", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue(textResponse("Internal Server Error", 503))
    );

    const error = await request("config").catch((err: unknown) => err);

    expect(error).toBeInstanceOf(ApiError);
    expect((error as ApiError).status).toBe(503);
    expect((error as ApiError).detail).toBe("Internal Server Error");
  });

  it("báo ApiError timeout khi request vượt quá thời gian chờ", async () => {
    vi.useFakeTimers();
    vi.stubGlobal(
      "fetch",
      vi.fn(
        (_url: string, options: RequestInit) =>
          new Promise((_resolve, reject) => {
            options.signal?.addEventListener(
              "abort",
              () => reject(new DOMException("Aborted", "AbortError")),
              { once: true }
            );
          })
      )
    );

    const outcome = request("documents").then(
      () => null,
      (err: unknown) => err
    );
    await vi.advanceTimersByTimeAsync(30_001);
    const error = await outcome;

    expect(error).toBeInstanceOf(ApiError);
    expect((error as ApiError).status).toBe(0);
    expect((error as ApiError).code).toBe("timeout");
    expect((error as ApiError).detail).toContain("30 giây");
  });

  it("ném AbortError gốc khi caller huỷ, để màn hình bỏ qua", async () => {
    const controller = new AbortController();
    vi.stubGlobal(
      "fetch",
      vi.fn(
        (_url: string, options: RequestInit) =>
          new Promise((_resolve, reject) => {
            options.signal?.addEventListener(
              "abort",
              () => reject(new DOMException("Aborted", "AbortError")),
              { once: true }
            );
          })
      )
    );

    const outcome = request("documents", {
      signal: controller.signal,
      timeout: 0,
    }).then(
      () => null,
      (err: unknown) => err
    );
    controller.abort();
    const error = await outcome;

    expect(error).not.toBeInstanceOf(ApiError);
    expect((error as Error).name).toBe("AbortError");
  });
});
