import type { ParserOption } from "@/api/types";

/**
 * Backend nhận bộ trích xuất kèm chế độ dưới dạng `"<tên>:<chế độ>"`,
 * ví dụ `llamaparse:agentic` (app/parsers/registry.py).
 */
export function splitSelection(value: string): { name: string; variant: string } {
  const [name = "", variant = ""] = value.split(":");
  return { name, variant };
}

/** Lựa chọn mặc định của một bộ trích xuất: có chế độ thì lấy chế độ mặc định của backend. */
export function defaultSelection(option: ParserOption): string {
  if (!option.variants?.length) return option.name;
  return `${option.name}:${option.default_variant || option.variants[0]}`;
}

/** Lựa chọn còn hợp lệ với danh sách bộ trích xuất hiện tại. */
export function isParserSelection(value: string, options: ParserOption[]): boolean {
  const { name, variant } = splitSelection(value);
  const option = options.find((item) => item.name === name);
  if (!option) return false;
  if (!option.variants?.length) return variant === "";
  return option.variants.includes(variant);
}

/** Lựa chọn mặc định cho danh sách bộ trích xuất của một tệp. */
export function firstSelection(options: ParserOption[]): string {
  const option = options.find((item) => item.is_default) ?? options[0];
  return option ? defaultSelection(option) : "";
}

/** Hiện ô chọn khi có từ hai bộ, hoặc một bộ nhưng có chế độ (vd. chỉ LlamaParse). */
export function showsParserChoice(options: ParserOption[], value: string): boolean {
  const { name } = splitSelection(value);
  const option = options.find((item) => item.name === name);
  const variants = option?.variants ?? [];
  return options.length >= 2 || (options.length === 1 && variants.length > 0);
}
