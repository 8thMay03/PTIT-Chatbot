// Lỗi chuẩn của lớp API và các hàm đọc lỗi cho màn hình.
export const NETWORK_DETAIL =
  "Trình duyệt không gọi được API. Kiểm tra kết nối mạng, hoặc xem server FastAPI đã chạy chưa.";

type ErrorCode = "http" | "timeout" | "network" | "invalid_response";

interface ApiErrorInit {
  status?: number;
  detail?: string;
  code?: ErrorCode | string;
  url?: string;
  cause?: unknown;
  payload?: unknown;
}

/**
 * `status` là mã HTTP (0 khi không có phản hồi), `detail` là thông điệp đọc được
 * dành cho người dùng, `code` phân biệt lỗi mạng/timeout với lỗi HTTP.
 */
export class ApiError extends Error {
  readonly status: number;
  readonly detail: string;
  readonly code: string;
  readonly url?: string;
  readonly payload?: unknown;

  constructor({ status = 0, detail = "", code = "http", url, cause, payload }: ApiErrorInit = {}) {
    const message = detail || "Đã xảy ra lỗi khi gọi máy chủ.";
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.detail = message;
    this.code = code;
    this.url = url;
    // Body JSON gốc của response lỗi (nếu có), ví dụ để đọc lỗi 422 theo trường.
    this.payload = payload;
    if (cause !== undefined) this.cause = cause;
  }
}

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null;
}

export function abortError(): Error {
  if (typeof DOMException !== "undefined") {
    return new DOMException("Yêu cầu đã bị huỷ.", "AbortError");
  }
  const error = new Error("Yêu cầu đã bị huỷ.");
  error.name = "AbortError";
  return error;
}

export function isAbortError(error: unknown): boolean {
  if (!isRecord(error)) return false;
  return error.name === "AbortError" || error.code === "ABORT_ERR";
}

/** Lỗi do mạng (không tới được máy chủ), phân biệt với lỗi máy chủ trả về. */
export function isNetworkError(error: unknown): boolean {
  if (error instanceof ApiError) return error.code === "network";
  return error instanceof TypeError;
}

/** Thông điệp lỗi hiển thị cho người dùng (detail của FastAPI hoặc mặc định). */
export function errorMessage(error: unknown, fallback = "Đã xảy ra lỗi, vui lòng thử lại."): string {
  if (error instanceof ApiError) return error.detail || fallback;
  if (error instanceof Error && error.message) return error.message;
  return fallback;
}

export function errorStatus(error: unknown): number {
  return error instanceof ApiError ? Number(error.status) : 0;
}

function formatDuration(milliseconds: number): string {
  if (milliseconds >= 60_000 && milliseconds % 60_000 === 0) {
    return `${milliseconds / 60_000} phút`;
  }
  if (milliseconds >= 1_000 && milliseconds % 1_000 === 0) {
    return `${milliseconds / 1_000} giây`;
  }
  return `${milliseconds} ms`;
}

export function timeoutError(milliseconds: number): ApiError {
  return new ApiError({
    status: 0,
    code: "timeout",
    detail:
      `Yêu cầu quá thời gian chờ (${formatDuration(milliseconds)}). ` +
      "Máy chủ có thể đang xử lý lâu hoặc mất kết nối.",
  });
}

function extractDetail(payload: unknown): string {
  if (!payload) return "";
  if (typeof payload === "string") return payload.trim();
  if (!isRecord(payload)) return "";
  if (typeof payload.detail === "string") return payload.detail;
  if (Array.isArray(payload.detail)) {
    return payload.detail
      .map((item) => {
        if (typeof item === "string") return item;
        if (!isRecord(item)) return "";
        const location = Array.isArray(item.loc)
          ? item.loc.filter((part) => part !== "body").join(".")
          : "";
        const message =
          typeof item.msg === "string" ? item.msg : typeof item.message === "string" ? item.message : "";
        return [location, message].filter(Boolean).join(": ");
      })
      .filter(Boolean)
      .join("; ");
  }
  if (typeof payload.message === "string") return payload.message;
  if (typeof payload.error === "string") return payload.error;
  return "";
}

export async function responseToApiError(response: Response): Promise<ApiError> {
  let detail = "";
  let payload: unknown;
  const contentType = response.headers?.get?.("content-type") || "";

  try {
    if (contentType.includes("application/json")) {
      payload = await response.json();
      detail = extractDetail(payload);
    } else if (contentType) {
      const text = await response.text();
      if (text && text.length <= 500 && !text.trim().startsWith("<")) {
        detail = text.trim();
      }
    } else {
      // FastAPI luôn trả JSON; một số proxy/test double không gắn content-type.
      try {
        payload = await response.json();
        detail = extractDetail(payload);
      } catch {
        const text = await response.text();
        if (text && text.length <= 500 && !text.trim().startsWith("<")) {
          detail = text.trim();
        }
      }
    }
  } catch {
    // Body lỗi không đọc được: dùng thông điệp theo mã trạng thái bên dưới.
  }

  if (!detail) {
    detail =
      response.status >= 500
        ? `Máy chủ gặp lỗi (mã ${response.status}).`
        : `Máy chủ từ chối yêu cầu (mã ${response.status}).`;
  }

  return new ApiError({
    status: response.status,
    detail,
    code: "http",
    url: response.url,
    payload,
  });
}
