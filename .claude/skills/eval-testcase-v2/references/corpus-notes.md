# Ghi chú kho: Sổ tay sinh viên D26

Áp dụng cho index ngày 2026-12-06: tài liệu `Sổ tay sinh viên D26 _1_.pdf` (LlamaParse,
`content_hash` `eab94696…`), 1017 chunk `legal` + 327 chunk `fixed`. Index còn tài liệu
`Đồ án tốt nghiệp nhóm 5.docx _1_.pdf` (dataset khác).

## Bản đồ mục (chunk legal, số P = parent_index)

| Phần | P | Nội dung đáng hỏi |
|---|---|---|
| I. Tổng quan | 21–48 | tên, địa chỉ các cơ sở, lịch sử (11/07/1997…), tầm nhìn, giá trị cốt lõi, triết lý |
| II. Đơn vị | 49–81 | văn phòng khoa/viện (tầng, nhà, SĐT), phòng chức năng và việc từng phòng giải quyết |
| III. Chương trình | 82–104 | bậc/hệ, mã ngành, CLC, liên kết quốc tế, chuẩn đầu ra (TOEIC 450 / IELTS 5.5), 4,5 năm–9 học kỳ |
| III. Kế hoạch học tập | 105–328 | bảng môn theo năm/học kỳ từng ngành — nhiều bảng giống nhau, term dễ trùng |
| IV. Quy định tín chỉ | 330–406 | học phần, tín chỉ, đăng ký, rút học phần, nghỉ học, chuyển trường, 2 chương trình, thang điểm, cảnh báo, thôi học, thực tập, tốt nghiệp |
| IV. Tổ chức thi | 407–437 | hình thức thi, thời gian ca thi, đến muộn, phúc khảo, xử lý vi phạm |
| IV. CLO/PLO | 438–448 | ít dữ kiện cho sinh viên |
| IV. Tiếng Anh đại trà | 449–465 | khung Course 0–3 Plus (TOEIC), phân nhóm 225, miễn, kiểm tra tháng 3/6/9/12, 450 TOEIC, hiệu lực 24 tháng |
| IV. Tiếng Anh CLC | 466–479 | bản song song theo TOEFL iBT — câu chữ gần giống bản đại trà |
| IV. Sinh viên tài năng | 480–496 | xét tuyển, điều kiện loại khỏi chương trình |
| IV. Thực tập TN, đồ án | 497–524 | điều kiện 75%, đề án tại doanh nghiệp, phúc tra đồ án |
| IV. Hướng dẫn đăng ký | 525–553 | qldt.ptit.edu.vn, ảnh chụp màn hình |
| V. Công tác sinh viên | 554–597 | rèn luyện (thang loại, phiếu 5 tiêu chí ở P593–597), khen thưởng, kỷ luật |
| V. Quỹ học bổng | 598–638 | KKHT (điều kiện, 110%/120%), tài năng, khen thưởng, Phụ lục mức thưởng |
| V. Học phí | 639–652 | hạn nộp, chậm nộp, miễn học 50%/30%, hoàn trả |
| V. Văn hóa học đường | 653–671 | trang phục, ứng xử |
| V. Chính sách học phí, tín dụng | 672–708 | Nghị định 238/2025 (miễn/giảm), vay vốn (4 triệu/tháng, 130% lãi quá hạn) |
| V. Lịch tiếp, thủ tục | 709–720 | giờ tiếp từng phòng, ô một cửa, PTIT Slink, email @stu.ptit.edu.vn |
| VI. Cẩm nang | 721–747 | POWER, ký túc xá B1/B2/B5, khu trọ, kinh nghiệm thuê trọ |

`ptit_d26_v2.json` đã phủ dày Phần IV (quy định tín chỉ, thi, tiếng Anh) và V; khi mở rộng nên ưu
tiên phần còn mỏng: Văn hóa học đường, CLO, tài năng, đồ án, kế hoạch học tập từng ngành, Phần II.

## Bẫy đã gặp

- **Hai quy định tiếng Anh song song** (đại trà và CLC) và **hai quy định về thi/thực tập** cũ–mới
  nói gần giống nhau → term khớp nhiều chunk; hỏi rõ hệ/quy định nào, hoặc tận dụng để viết câu
  so sánh.
- **Điều đánh số lại** theo từng quy chế (nhiều "Điều 12", "Điều 4"…): neo phải ghi tên Điều.
- **Lỗi chính tả bản parse**: "tối ta" (tối đa), "Bằng điểm" (Bảng điểm), "Giới" (Giỏi), "50 %".
- **Markdown giữ nguyên trong text**: `**Khá**`, `|` của bảng, `\*` — term không được vắt qua các ký
  hiệu này; `<br/>` thì bị chuẩn hóa thành khoảng trắng.
- Dấu `<` trong bảng (`A1 (<225)`) từng khiến `normalize_text` nuốt chữ phía sau; đã sửa regex
  thẻ HTML (2026-12-06). Nếu nhóm "không khớp" mà mắt thấy term có trong chunk, nghi ngờ chuẩn hóa.
- Tài liệu **Đồ án nhóm 5** chứa nguyên văn các câu hỏi thử chatbot (vd. "Điểm chuẩn ngành CNTT…
  năm 2030") và xuất hiện trong top-4 BM25 của ~15% câu → probe của câu không đáp án có thể khớp
  tài liệu này; dùng `--source "Sổ tay"` để kiểm riêng sổ tay, và ghi nhận nguy cơ nhiễu khi đo.
- Hỏi "có/không" về thứ sổ tay chỉ nhắc thoáng qua (sân bóng rổ, tiếng Hàn tự chọn, hỗ trợ vé tàu
  về quê ăn Tết) là `near_miss`, không phải `in_domain_missing`.
