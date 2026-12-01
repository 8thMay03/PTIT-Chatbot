import type { Source, StudentProfile } from "../api/types";

/** "2026-08-01" → "01/08/2026"; giá trị rỗng/sai giữ nguyên. */
export function formatDay(value: string | null | undefined): string {
  if (!value) return "";
  const match = /^(\d{4})-(\d{2})-(\d{2})/.exec(value);
  return match ? `${match[3]}/${match[2]}/${match[1]}` : value;
}

function sameDay(a: Date, b: Date): boolean {
  return a.getFullYear() === b.getFullYear() && a.getMonth() === b.getMonth() && a.getDate() === b.getDate();
}

/** Mốc thời gian trong lịch sử (S10): hôm nay ghi giờ, ngày khác ghi ngày. */
export function formatWhen(value: string | null | undefined, now = new Date()): string {
  if (!value) return "";
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return "";
  if (sameDay(date, now)) {
    return date.toLocaleTimeString("vi-VN", { hour: "2-digit", minute: "2-digit", hour12: false });
  }
  return date.toLocaleDateString("vi-VN", { day: "2-digit", month: "2-digit", year: "numeric" });
}

export function isToday(value: string | null | undefined, now = new Date()): boolean {
  if (!value) return false;
  const date = new Date(value);
  return !Number.isNaN(date.getTime()) && sameDay(date, now);
}

/** Trong vòng 7 ngày gần đây (không tính hôm nay) để gom nhóm "7 ngày trước" (W2/C8). */
export function isLastWeek(value: string | null | undefined, now = new Date()): boolean {
  if (!value || isToday(value, now)) return false;
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return false;
  const diffMs = now.getTime() - date.getTime();
  return diffMs >= 0 && diffMs <= 7 * 24 * 60 * 60 * 1000;
}

/** Dòng phụ của nguồn: "Ban hành 01/08/2026 · Điều 3, Khoản 1" (UC03 b2). */
export function sourceMeta(source: Pick<Source, "issued_date" | "locator" | "section_path">): string {
  const parts: string[] = [];
  if (source.issued_date) parts.push(`Ban hành ${formatDay(source.issued_date)}`);
  const where = source.locator || source.section_path;
  if (where) parts.push(where);
  return parts.join(" · ");
}

export function sourceTitle(source: Pick<Source, "document_title" | "source_name">): string {
  return source.document_title || source.source_name || "Văn bản nguồn";
}

/** Khóa, ngành lấy từ mã SV (CN01); hiển thị đúng giá trị đã lưu, không tự đặt tên ngành. */
export function cohortLine(user: StudentProfile | null, prefix = ""): string {
  if (!user) return "";
  const parts = [user.cohort ? `${prefix}${user.cohort}` : "", user.major ?? ""].filter(Boolean);
  return parts.join(" · ");
}

export function firstName(user: StudentProfile | null): string {
  const name = (user?.full_name || "").trim();
  return name ? name.split(/\s+/).pop() ?? name : "";
}

export function initial(user: StudentProfile | null): string {
  return (firstName(user) || user?.student_code || "?").charAt(0).toUpperCase();
}
