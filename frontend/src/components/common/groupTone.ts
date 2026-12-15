export type GroupTone = "hocphi" | "lichthi" | "quyche" | "hocvu" | "doisong" | "faq";

const PALETTE_ORDER: GroupTone[] = ["hocphi", "lichthi", "quyche", "hocvu", "doisong"];

function fold(value: string): string {
  return value
    .normalize("NFD")
    .replace(/[\u0300-\u036f]/g, "")
    .replace(/[đĐ]/g, "d")
    .toLowerCase();
}

export function resolveGroupTone(name: string | null | undefined): GroupTone {
  const text = fold(name ?? "");
  if (!text || text.includes("faq") || text.includes("mac dinh")) return "faq";
  if (text.includes("hoc phi") || text.includes("tai chinh")) return "hocphi";
  if (text.includes("lich thi") || text.includes("tuyen sinh")) return "lichthi";
  if (text.includes("quy che") || text.includes("quy dinh")) return "quyche";
  if (text.includes("chuong trinh")) return "lichthi";
  if (text.includes("dao tao")) return "quyche";
  if (text.includes("hoc vu") || text.includes("thu tuc") || text.includes("thong bao")) return "hocvu";
  if (
    text.includes("doi song") ||
    text.includes("ky tuc") ||
    text.includes("hoat dong") ||
    text.includes("so tay") ||
    text.includes("sinh vien")
  ) {
    return "doisong";
  }
  let hash = 0;
  for (let i = 0; i < text.length; i++) hash = (hash * 31 + text.charCodeAt(i)) >>> 0;
  return PALETTE_ORDER[hash % PALETTE_ORDER.length];
}
