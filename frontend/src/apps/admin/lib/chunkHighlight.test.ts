import { describe, expect, it } from "vitest";
import { renderMarkdownHtml } from "@/lib/markdown";
import { CHUNK_MARK_CLASS, clearChunkHighlight, highlightChunkText } from "./chunkHighlight";

function mount(markdown: string): HTMLElement {
  const host = document.createElement("div");
  host.innerHTML = renderMarkdownHtml(markdown);
  return host;
}

const marks = (host: HTMLElement) => [...host.querySelectorAll(`mark.${CHUNK_MARK_CLASS}`)];
const marked = (host: HTMLElement) => marks(host).map((m) => m.textContent).join(" ");

describe("highlightChunkText", () => {
  it("tô đúng đoạn của chunk dù chunk giữ cú pháp Markdown còn bản render thì không", () => {
    const host = mount(
      [
        "# Quy chế đào tạo",
        "",
        "##### Điều 1. Phạm vi",
        "",
        "Áp dụng cho **sinh viên chính quy** và học viên.",
        "",
        "##### Điều 2. Đối tượng",
        "",
        "Không áp dụng cho sinh viên dự bị.",
      ].join("\n")
    );

    const mark = highlightChunkText(host, "Điều 1. Phạm vi\n\nÁp dụng cho **sinh viên chính quy** và học viên.");

    expect(mark).not.toBeNull();
    expect(marked(host)).toContain("Điều 1. Phạm vi");
    expect(marked(host)).toContain("và học viên");
    expect(marked(host)).not.toContain("Điều 2");
  });

  it("bỏ qua dòng nhiễu mà cleaner đã xoá khỏi chunk", () => {
    const host = mount(
      ["Điều 3. Nội dung", "", "Nội dung thứ nhất của điều ba.", "", "- 12 -", "", "Nội dung thứ hai của điều ba."].join("\n")
    );

    const mark = highlightChunkText(
      host,
      "Điều 3. Nội dung\n\nNội dung thứ nhất của điều ba.\n\nNội dung thứ hai của điều ba."
    );

    expect(mark).not.toBeNull();
    expect(marked(host)).toContain("Nội dung thứ nhất của điều ba");
    expect(marked(host)).toContain("Nội dung thứ hai của điều ba");
  });

  it("chọn vị trí khớp dài nhất khi đoạn văn lặp lại", () => {
    const host = mount(
      [
        "Điều 5. Học phí",
        "",
        "Sinh viên đóng học phí theo tín chỉ.",
        "",
        "Điều 5. Học phí",
        "",
        "Sinh viên đóng học phí theo tín chỉ, miễn giảm theo quy định hiện hành của Học viện.",
      ].join("\n")
    );

    highlightChunkText(
      host,
      "Điều 5. Học phí\n\nSinh viên đóng học phí theo tín chỉ, miễn giảm theo quy định hiện hành của Học viện."
    );

    expect(marked(host)).toContain("miễn giảm theo quy định hiện hành");
  });

  it("không đánh dấu khi chunk không có trong bản render", () => {
    const host = mount("# Tài liệu\n\nMột đoạn văn khác hoàn toàn.");

    expect(highlightChunkText(host, "Điều 99. Không tồn tại trong tài liệu này.")).toBeNull();
    expect(marks(host)).toHaveLength(0);
  });

  it("đổi chunk thì gỡ đánh dấu cũ và DOM trở lại nguyên bản", () => {
    const host = mount("# Tài liệu\n\nĐoạn thứ nhất có nội dung dài.\n\nĐoạn thứ hai có nội dung dài.");
    const original = host.textContent;

    highlightChunkText(host, "Đoạn thứ nhất có nội dung dài.");
    expect(marks(host).length).toBeGreaterThan(0);

    highlightChunkText(host, "Đoạn thứ hai có nội dung dài.");
    expect(marked(host)).toContain("thứ hai");
    expect(marked(host)).not.toContain("thứ nhất");

    clearChunkHighlight(host);
    expect(marks(host)).toHaveLength(0);
    expect(host.textContent).toBe(original);
    expect(host.querySelectorAll("p")).toHaveLength(2);
  });

  it("đánh dấu nội dung trong bảng, không cần khớp toàn bộ bảng", () => {
    const host = mount("| Mục | Nội dung |\n| --- | --- |\n| A | Số tiết 45 |\n| B | Số tiết 60 |");

    const mark = highlightChunkText(host, "| Mục | Nội dung |\n| --- | --- |\n| B | Số tiết 60 |");

    expect(mark).not.toBeNull();
    expect(marked(host)).toContain("Số tiết 60");
  });

  it("khớp chunk chứa dòng bị cắt giữa trang (chunk bắt đầu giữa câu)", () => {
    const host = mount(
      ["Mở đầu tài liệu.", "", "Điều 7. Tổ chức thực hiện", "", "Các đơn vị căn cứ quy chế này để triển khai."].join("\n")
    );

    highlightChunkText(host, "Tổ chức thực hiện\n\nCác đơn vị căn cứ quy chế này để triển khai.");

    expect(marked(host)).toContain("Các đơn vị căn cứ quy chế này để triển khai");
    expect(marked(host)).not.toContain("Mở đầu tài liệu");
  });

  it("không khớp sang điều khác chỉ vì phần đuôi giống nhau", () => {
    const host = mount("Điều 1. Quy định về học phí\n\nNội dung chi tiết của điều một.");

    expect(highlightChunkText(host, "Điều 999. Quy định về học phí\n\nNội dung chi tiết của điều một.")).toBeNull();
    expect(marks(host)).toHaveLength(0);
  });

  it("tài liệu lặp cấu trúc: mỗi đoạn khớp đúng vị trí của nó", () => {
    const sections = Array.from({ length: 40 }, (_, index) => ({
      heading: `Điều ${index + 1}. Quy định chung`,
      body: `Nội dung số ${index + 1} áp dụng cho khóa ${2020 + index}.`,
    }));
    const host = mount(
      sections.map(({ heading, body }) => `${heading}\n\n${body}`).join("\n\n")
    );

    // Đoạn cuối: mốc "1" xuất hiện ở mọi điều, chỉ phần số điều mới phân biệt được.
    expect(highlightChunkText(host, "Điều 40. Quy định chung\n\nNội dung số 40 áp dụng cho khóa 2059.")).not.toBeNull();
    expect(marked(host)).toBe("Điều 40. Quy định chung Nội dung số 40 áp dụng cho khóa 2059");

    expect(highlightChunkText(host, "Điều 2. Quy định chung\n\nNội dung số 2 áp dụng cho khóa 2021.")).not.toBeNull();
    expect(marked(host)).toBe("Điều 2. Quy định chung Nội dung số 2 áp dụng cho khóa 2021");
  });
});
