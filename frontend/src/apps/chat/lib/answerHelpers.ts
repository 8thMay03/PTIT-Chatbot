import type { Source } from "@/api/types";

/**
 * Câu trả lời đã mang câu khuyến cáo QT5 (backend nối bằng code) hay chưa.
 *
 * So khớp **bỏ dấu** để không phụ thuộc chữ hoa/thường hay dấu. Có rồi thì thôi in dòng tĩnh
 * dưới câu trả lời, tránh khuyến cáo hiện hai lần (ticket 06: "đúng một lần, không lặp").
 */
export function hasAdvisory(answer: string): boolean {
  const folded = answer
    .normalize("NFD")
    .replace(/[\u0300-\u036f]/g, "")
    .replace(/đ/gi, "d")
    .toLowerCase();
  return folded.includes("doi chieu van ban goc");
}

/** Bỏ ký hiệu Markdown thô ở trích đoạn xem nhanh (spec 09 P2). */
export function plainExcerpt(raw: string): string {
  return raw
    .replace(/^#{1,6}\s+/gm, "")
    .replace(/\*\*(.*?)\*\*/g, "$1")
    .replace(/\*(.*?)\*/g, "$1")
    .replace(/`([^`]+)`/g, "$1")
    .replace(/\s+/g, " ")
    .trim();
}

/**
 * Tổng hợp nhãn "Áp dụng cho" từ `sources[].audiences` (P2, QT4).
 * Ẩn hoàn toàn nếu backend chưa trả trường `audiences`.
 */
export function buildAudienceLabels(sources: Source[]): string[] {
  const withField = sources.filter((s) => Array.isArray(s.audiences));
  if (!withField.length) return [];

  const cohorts = new Set<string>();
  const majors = new Set<string>();
  let allCohorts = false;
  let allMajors = false;

  for (const s of withField) {
    const items = s.audiences ?? [];
    if (items.length === 0) {
      allCohorts = true;
      allMajors = true;
      continue;
    }
    for (const aud of items) {
      if (aud.cohort) cohorts.add(`Khóa ${aud.cohort}`);
      else allCohorts = true;
      if (aud.major) majors.add(aud.major);
      else allMajors = true;
    }
  }

  const labels: string[] = [];
  if (cohorts.size > 0) labels.push(...[...cohorts].sort());
  else if (allCohorts) labels.push("Tất cả khóa");

  if (majors.size > 0) labels.push(...[...majors].sort());
  else if (allMajors) labels.push("Tất cả ngành");

  return labels;
}

export function parseNoContextAnswer(raw: string): {
  note: string;
  department: string | null;
  contact: string | null;
} {
  const basePrefix = /^Chưa tìm thấy thông tin này trong tài liệu\.?\s*/i;
  const body = raw.trim().replace(basePrefix, "").trim();
  const contactMatch = /Bạn vui lòng liên hệ\s+(.+?)\s+để được hỗ trợ\.?$/i.exec(body);
  if (!contactMatch) {
    return {
      note: body || "Các văn bản hiện có chưa nêu rõ nội dung này.",
      department: null,
      contact: null,
    };
  }
  const note = body.slice(0, contactMatch.index).trim();
  const target = contactMatch[1].trim();
  const parenMatch = /^(.+?)\s*\(([^)]+)\)$/.exec(target);
  return {
    note: note || "Các văn bản hiện có chưa nêu rõ chế độ này. Bạn nên hỏi trực tiếp phòng phụ trách:",
    department: parenMatch ? parenMatch[1].trim() : target,
    contact: parenMatch ? parenMatch[2].trim() : null,
  };
}
