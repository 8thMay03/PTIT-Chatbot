import { describe, expect, it } from "vitest";
import { hasAdvisory, plainExcerpt } from "./answerHelpers";

describe("hasAdvisory", () => {
  it("nhận ra câu khuyến cáo QT5 của backend", () => {
    const answer =
      "Học phí là 650.000 đồng [1].\n\nLưu ý: thông tin trên chỉ mang tính tham khảo và có thể thay đổi. " +
      "Bạn hãy đối chiếu văn bản gốc trước khi thực hiện các thủ tục quan trọng.";

    expect(hasAdvisory(answer)).toBe(true);
  });

  it("bỏ qua dấu và chữ hoa", () => {
    expect(hasAdvisory("Bạn hãy ĐỐI CHIẾU VĂN BẢN GỐC trước khi làm thủ tục.")).toBe(true);
    expect(hasAdvisory("hay doi chieu van ban goc")).toBe(true);
  });

  it("câu trả lời thường thì không có khuyến cáo", () => {
    expect(hasAdvisory("Thư viện mở cửa 7h tới 21h các ngày trong tuần [1].")).toBe(false);
    expect(hasAdvisory("")).toBe(false);
  });
});

describe("plainExcerpt", () => {
  it("bỏ ký hiệu Markdown thô", () => {
    expect(plainExcerpt("### Điều 12\n\n**Học phí** thu theo `số tín chỉ`.")).toBe(
      "Điều 12 Học phí thu theo số tín chỉ."
    );
  });
});
