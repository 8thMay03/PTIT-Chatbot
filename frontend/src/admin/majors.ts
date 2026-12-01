export interface Major {
  code: string;
  name: string;
}

/** Mã ngành là 2 chữ cái cuối trong khối chữ của mã SV (vd B21DCCN567 -> CN); CSDL lưu mã này. */
export const MAJORS: { code: string; name: string }[] = [
  { code: "CN", name: "Công nghệ thông tin" },
  { code: "AT", name: "An toàn thông tin" },
];

const MAJOR_NAMES = new Map(MAJORS.map((item) => [item.code, item.name]));

export function majorName(code: string): string {
  return MAJOR_NAMES.get(code.trim().toUpperCase()) ?? code;
}
