import type { AudienceItem } from "@/api/types";
import { majorName } from "@/lib/majors";

/** Ngày dạng dd/mm/yyyy; trống thì trả `empty` (bảng, thẻ thông tin không hiện ký hiệu trơ). */
export function formatDay(value: string | null | undefined, empty = "Chưa có"): string {
  if (!value) return empty;
  const match = /^(\d{4})-(\d{2})-(\d{2})/.exec(value);
  return match ? `${match[3]}/${match[2]}/${match[1]}` : value;
}

/** Chữ thường, bỏ dấu tiếng Việt (đ → d) để tìm không phân biệt dấu. */
export function foldText(value: string): string {
  return value
    .normalize("NFD")
    .replace(/[̀-ͯ]/g, "")
    .replace(/đ/gi, "d")
    .toLowerCase();
}

/** Khóa liên tiếp gộp thành dải: D22, D23, D24 → "D22–D24". */
function cohortRange(cohorts: string[]): string {
  const parsed = cohorts.map((c) => ({ c, n: Number(/^D(\d+)$/.exec(c)?.[1]) }));
  if (parsed.length > 2 && parsed.every((p) => Number.isFinite(p.n))) {
    const sorted = [...parsed].sort((a, b) => a.n - b.n);
    if (sorted.every((p, i) => i === 0 || p.n === sorted[i - 1].n + 1)) {
      return `${sorted[0].c}–${sorted[sorted.length - 1].c}`;
    }
  }
  return cohorts.join(", ");
}

/** Đối tượng áp dụng (bảng audiences): rỗng là áp dụng cho tất cả. */
export function audienceText(items: AudienceItem[], withMajors = false): string {
  const docLevel = items.filter((item) => !item.chunk_id);
  const cohorts = [...new Set(docLevel.map((a) => a.cohort).filter((c): c is string => !!c))].sort();
  const majors = [...new Set(docLevel.map((a) => a.major).filter((m): m is string => !!m))].sort();
  const cohortPart = cohorts.length ? cohortRange(cohorts) : "Tất cả";
  if (!withMajors) return cohortPart;
  return `${cohortPart} · ${majors.length ? majors.map(majorName).join(", ") : "tất cả ngành"}`;
}

/** Tên tệp `.md` khi tải Markdown: đổi đuôi tệp gốc, thiếu tên thì dùng tiêu đề. */
export function markdownFileName(doc: {
  file_name?: string | null;
  title?: string | null;
  id?: string | null;
}): string {
  const base = doc.file_name || doc.title || doc.id || "tai-lieu";
  const dot = base.lastIndexOf(".");
  return `${(dot > 0 ? base.slice(0, dot) : base) || "tai-lieu"}.md`;
}
