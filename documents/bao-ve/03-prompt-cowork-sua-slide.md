# Prompt cho Cowork: sửa slide bảo vệ

Dán toàn bộ phần dưới đường kẻ vào Cowork.

---

Sửa bộ slide bảo vệ đồ án trong `documents/slide/index.html`, sau đó xuất lại `documents/slide/Bao_cao_DATN_Nhom5.pdf`.

**Nguyên tắc**
- Chỉ sửa đúng các mục dưới đây. Giữ nguyên màu, font Inter, bố cục chung, thứ tự và tổng 17 slide.
- Không thêm số liệu, nguồn, footer hay ghi chú nội bộ. Không dùng dấu gạch dài `—`.
- Chữ trên slide ngắn, đọc được từ cuối phòng.
- Số slide dưới đây theo bộ đếm 1–17 ở góc màn hình. Số in trên slide có thể lệch một đơn vị, hãy tìm theo **tiêu đề**.

**Slide 3, LÝ DO CHỌN ĐỀ TÀI**
- Bỏ hẳn cột "Phản hồi chậm & dễ sai sót", gồm cả dòng "Chờ 4,14 s mới hiện chữ".
- Hai cột còn lại chia đều chiều ngang, không để khoảng trống lệch.
- Đổi "Từ chối 100% câu không dấu" thành "5 / 5 câu không dấu, viết tắt bị từ chối".
- Đổi dòng "Không hiểu câu không dấu, viết tắt học vụ" thành "Câu hỏi tín chỉ: có dấu được trả lời, viết tắt không dấu bị từ chối".
- Đổi "0 / 48 câu trích dẫn văn bản" thành "0 / 48 câu dẫn tới văn bản cụ thể".

**Slide 4, ĐIỂM MỚI & TRỌNG TÂM ĐỀ TÀI**
- Đổi tiêu đề thành "TRỌNG TÂM ĐỀ TÀI".
- Đổi bốn thẻ ngang hàng thành hai thẻ lớn nổi bật và một dòng nhỏ bên dưới.
- Thẻ lớn 1: "Câu trả lời kiểm chứng được". Hai ý: "Dẫn tới Điều, Khoản, xem được đoạn gốc"; "Không đủ căn cứ thì từ chối".
- Thẻ lớn 2: "Tìm đúng văn bản hơn RAG cơ bản". Hai ý: "Chia đoạn theo Điều, Khoản"; "Tìm theo từ khóa và theo nghĩa, rồi xếp hạng lại".
- Dòng nhỏ: "Ngoài ra: hiểu câu không dấu, viết tắt, nối tiếp · quản lý phiên bản văn bản · nhúng trong ứng dụng di động".

**Slide 8, LUỒNG XỬ LÝ & THUẬT TOÁN RAG CẢI TIẾN**
- Trong ô BM25, đổi chữ "Tách từ TV" thành "Theo từ khóa". Không đổi phần còn lại của sơ đồ.

**Slide 10, KẾT QUẢ THỰC NGHIỆM: SO VỚI RAG CƠ BẢN**
- Đổi "Đánh giá trên 152 câu Sổ tay D26 (%)" thành "Sổ tay D26: 113 câu (truy xuất), 117 câu (Ragas)".
- Các mức chênh lệch trên biểu đồ bỏ ký hiệu %: "+27,4", "+15,0", "+22,1", "+20,7", "+13,2", "+6,4". Thêm chú thích nhỏ cạnh chú giải: "Giá trị ×100, chênh lệch tính bằng điểm %".
- Thẻ lớn "+27,4%" thành "+27,4 điểm %".
- "Câu trả lời có trích dẫn hợp lệ" thành "Câu trả lời kèm trích dẫn hợp lệ".
- "Suy giảm so với RAG cơ bản" thành "Kém hơn RAG cơ bản ở hit@4".

**Slide 11, TỐC ĐỘ, NGƯỠNG CĂN CỨ & KIỂM THỬ**
- Trong thẻ "So với PTIT S-Link", bỏ dòng "TTFT (10 câu): 3,04 s so với 4,14 s". Chỉ giữ ý trích dẫn: "Hệ thống: mọi câu trả lời có nội dung đều có trích dẫn", "S-Link: 0 / 48 câu dẫn tới văn bản cụ thể".
- Đổi "Ca test tự động" dưới số 2 909 thành "Ca tự động đạt".

**Slide 12 đến 15:** giữ nguyên, dùng làm dự phòng khi demo lỗi.

**Slide 16, KẾT LUẬN VÀ HƯỚNG PHÁT TRIỂN**
- Cột Kết quả: "100% câu trả lời có trích dẫn đoạn gốc" thành "Mọi câu trả lời có nội dung đều có trích dẫn hợp lệ".
- Cột Hạn chế, theo đúng thứ tự: "Từ chối đúng 69,6%, mục tiêu 90%"; "Chờ chữ đầu tiên 3,04 s, mục tiêu 2 s"; "Mới thực nghiệm trên 1 tài liệu". Bỏ dòng về xóa mềm.
- Cột Hướng phát triển: đổi "Mở rộng kho đa khóa, ngành và đo ablation" thành "Mở rộng kho và tập câu hỏi, chỉnh lại ngưỡng căn cứ". Đổi "Chạy Reranker cục bộ, giảm TTFT dưới 2 giây" thành "Chạy bộ xếp hạng ngay trên máy chủ để giảm thời gian chờ", bỏ mốc 2 giây. Giữ nguyên ý tích hợp S-Link.

**Kiểm tra trước khi báo xong**
1. Mở từng slide, xem đủ 17 trang: không tràn chữ, không đè hình, không khoảng trống lệch ở slide 3 và 4.
2. Tìm trong file, không còn các chuỗi: `4,14`, `152 câu`, `Tách từ TV`, `+27,4%`, `Từ chối 100%`, `dưới 2 giây`.
3. Xuất lại PDF, mở kiểm tra đủ 17 trang và giống bản HTML.
4. Báo lại danh sách slide đã sửa kèm ảnh chụp slide 3, 4, 10, 11, 16.
