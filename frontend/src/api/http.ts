// Lớp có kiểu bọc `request()` sẵn có (client.js): giữ timeout, hủy, ApiError, sự kiện 401.
import { request } from "./client";
import { ApiError } from "./errors";

export { ApiError };

export interface RequestOptions {
  method?: "GET" | "POST" | "PUT" | "PATCH" | "DELETE";
  query?: Record<string, string | number | boolean | null | undefined>;
  body?: unknown;
  signal?: AbortSignal;
  timeout?: number;
}

export function api<T>(path: string, options: RequestOptions = {}): Promise<T> {
  return request(path, options) as Promise<T>;
}

export function apiStream(path: string, options: RequestOptions = {}): Promise<Response> {
  return request(path, { ...options, responseType: "stream" }) as Promise<Response>;
}

/** Thông điệp lỗi hiển thị cho người dùng (detail của FastAPI hoặc mặc định). */
export function errorMessage(error: unknown, fallback = "Đã xảy ra lỗi, vui lòng thử lại."): string {
  if (error instanceof ApiError) return (error as ApiError & { detail: string }).detail || fallback;
  if (error instanceof Error && error.message) return error.message;
  return fallback;
}

export function errorStatus(error: unknown): number {
  return error instanceof ApiError ? Number((error as ApiError & { status: number }).status) : 0;
}

/** Lỗi do mạng (không tới được máy chủ), phân biệt với lỗi máy chủ trả về. */
export function isNetworkError(error: unknown): boolean {
  if (error instanceof ApiError) return (error as ApiError & { code: string }).code === "network";
  return error instanceof TypeError;
}
