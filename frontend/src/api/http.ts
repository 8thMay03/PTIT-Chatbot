// Lớp gọi API: base URL, JSON, timeout, cookie phiên, sự kiện 401.
import { ApiError, NETWORK_DETAIL, abortError, isAbortError, responseToApiError, timeoutError } from "@/api/errors";

const API_BASE_URL = import.meta.env.VITE_API_BASE_URL ?? "/api";

/** Thời gian chờ mặc định cho API thường. Tải/parse tài liệu truyền timeout riêng. */
const DEFAULT_TIMEOUT_MS = 30_000;

type ResponseType = "json" | "text" | "blob" | "arrayBuffer" | "none" | "stream" | "response";

export interface RequestOptions extends Omit<RequestInit, "body" | "method" | "headers"> {
  method?: "GET" | "POST" | "PUT" | "PATCH" | "DELETE";
  query?: Record<string, string | number | boolean | null | undefined>;
  body?: unknown;
  headers?: HeadersInit;
  signal?: AbortSignal;
  timeout?: number;
  responseType?: ResponseType;
}

interface UnauthorizedEvent {
  path: string;
  error: ApiError;
}

type UnauthorizedListener = (event: UnauthorizedEvent) => void;
const unauthorizedListeners = new Set<UnauthorizedListener>();

/** Đăng ký nghe mọi response 401 đi qua `request()`; trả về hàm huỷ đăng ký. */
export function onUnauthorized(listener: UnauthorizedListener): () => void {
  unauthorizedListeners.add(listener);
  return () => {
    unauthorizedListeners.delete(listener);
  };
}

function notifyUnauthorized(path: string, error: ApiError): void {
  unauthorizedListeners.forEach((listener) => {
    try {
      listener({ path: String(path || "").replace(/^\/+/, ""), error });
    } catch {
      // Lỗi trong listener không được làm hỏng luồng lỗi của request.
    }
  });
}

function buildUrl(path: string, query?: RequestOptions["query"]): string {
  const root = API_BASE_URL.replace(/\/+$/, "");
  const suffix = String(path || "").startsWith("/") ? String(path) : `/${path}`;
  let url = `${root}${suffix}`;

  if (query) {
    const params = new URLSearchParams();
    Object.entries(query).forEach(([key, value]) => {
      if (value === undefined || value === null || value === "") return;
      params.set(key, String(value));
    });
    const serialized = params.toString();
    if (serialized) url += (url.includes("?") ? "&" : "?") + serialized;
  }

  return url;
}

function prepareBody(body: unknown, headers: Headers): BodyInit | undefined {
  if (body === undefined || body === null) return undefined;
  if (
    typeof body === "string" ||
    body instanceof FormData ||
    body instanceof Blob ||
    body instanceof ArrayBuffer ||
    ArrayBuffer.isView(body) ||
    body instanceof URLSearchParams
  ) {
    return body as BodyInit;
  }
  if (!headers.has("Content-Type")) headers.set("Content-Type", "application/json");
  return JSON.stringify(body);
}

async function parseResponse(response: Response, responseType: ResponseType): Promise<unknown> {
  switch (responseType) {
    case "none":
      return null;
    case "text":
      return response.text();
    case "blob":
      return response.blob();
    case "arrayBuffer":
      return response.arrayBuffer();
    case "json":
    default:
      if (response.status === 204) return null;
      try {
        return await response.json();
      } catch (error) {
        throw new ApiError({
          status: response.status,
          code: "invalid_response",
          detail: "Máy chủ trả về dữ liệu không hợp lệ.",
          cause: error,
        });
      }
  }
}

/** Gọi API với base URL, JSON, timeout và lỗi chuẩn hoá. */
export async function request<T = unknown>(path: string, options: RequestOptions = {}): Promise<T> {
  const {
    method = "GET",
    query,
    body,
    headers,
    signal,
    timeout = DEFAULT_TIMEOUT_MS,
    responseType = "json",
    ...fetchOptions
  } = options;

  const controller = new AbortController();
  let timedOut = false;
  let callerAborted = false;
  let keepCallerListener = false;

  const onCallerAbort = () => {
    callerAborted = true;
    controller.abort();
  };

  if (signal) {
    if (signal.aborted) onCallerAbort();
    else signal.addEventListener("abort", onCallerAbort, { once: true });
  }

  const timer =
    timeout > 0
      ? setTimeout(() => {
          timedOut = true;
          controller.abort();
        }, timeout)
      : null;

  try {
    if (callerAborted) throw abortError();

    const requestHeaders = new Headers(headers);
    const payload = prepareBody(body, requestHeaders);
    const init: RequestInit = {
      ...fetchOptions,
      headers: requestHeaders,
      body: payload,
      credentials: "include",
      signal: controller.signal,
    };
    if (method && method !== "GET") init.method = method;

    const response = await fetch(buildUrl(path, query), init);

    if (!response.ok) {
      const apiError = await responseToApiError(response);
      if (apiError.status === 401) notifyUnauthorized(path, apiError);
      throw apiError;
    }

    if (responseType === "stream" || responseType === "response") {
      if (timer) clearTimeout(timer);
      keepCallerListener = Boolean(signal);
      // Ranh giới API: trả Response nguyên vẹn khi caller tự đọc stream.
      return response as unknown as T;
    }

    // Ranh giới API: parse JSON theo kiểu generic caller khai báo.
    return (await parseResponse(response, responseType)) as T;
  } catch (error) {
    if (callerAborted) throw abortError();
    if (timedOut) throw timeoutError(timeout);
    if (error instanceof ApiError) throw error;
    if (isAbortError(error)) throw error;
    if (error instanceof TypeError) {
      throw new ApiError({
        status: 0,
        code: "network",
        detail: NETWORK_DETAIL,
        cause: error,
      });
    }
    throw error;
  } finally {
    if (timer) clearTimeout(timer);
    if (signal && !keepCallerListener) {
      signal.removeEventListener("abort", onCallerAbort);
    }
  }
}

export function api<T>(path: string, options: RequestOptions = {}): Promise<T> {
  return request<T>(path, options);
}

export function apiStream(path: string, options: RequestOptions = {}): Promise<Response> {
  return request<Response>(path, { ...options, responseType: "stream" });
}
