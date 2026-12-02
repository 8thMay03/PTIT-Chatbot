**HỌC VIỆN CÔNG NGHỆ BƯU CHÍNH VIỄN THÔNG**

**KHOA CÔNG NGHỆ THÔNG TIN 1**

![][image1]

**ĐỒ ÁN**

**TỐT NGHIỆP ĐẠI HỌC**

**NGHIÊN CỨU VÀ XÂY DỰNG HỆ THỐNG HỎI ĐÁP**  
**THÔNG MINH HỖ TRỢ SINH VIÊN**  
**ỨNG DỤNG KỸ THUẬT RAG CẢI TIẾN**

| Giảng viên hướng dẫn | : TS. Đào Ngọc Phong |
| :---- | :---- |
| **Nhóm sinh viên thực hiện** | **: Nhóm 05** |
| **Nguyễn Văn Ngọc** | **: B21DCCN567** |
| **Nguyễn Quốc Khánh** | **: B21DCCN456** |
| **Khóa** | **: 2021 – 2026** |
| **Hệ** | **: Đại học chính quy** |

**Hà Nội, tháng 12 \- 2026**  
**MỤC LỤC**

**LỜI CẢM ƠN**

**NHẬN XÉT CỦA GIẢNG VIÊN HƯỚNG DẪN**

**NHẬN XÉT CỦA GIẢNG VIÊN PHẢN BIỆN**

**MỤC LỤC**

**DANH MỤC CÁC HÌNH VẼ**

**DANH MỤC CÁC BẢNG BIỂU**

**DANH MỤC CÁC TỪ VIẾT TẮT**

**LỜI MỞ ĐẦU**

**CHƯƠNG 1: TỔNG QUAN ĐỀ TÀI VÀ CƠ SỞ LÝ THUYẾT**

**1.1. Giới thiệu đồ án**

1.1.1. Bối cảnh và nhu cầu tra cứu thông tin của sinh viên

1.1.2. Khảo sát chatbot Hỏi & Đáp trên PTIT S-Link

1.1.3. Mục tiêu và ý nghĩa của đồ án

1.1.4. Phạm vi của đồ án

1.1.5. Các bài toán cần giải quyết

1.1.6. Phương hướng giải quyết bài toán

**1.2. Cơ sở lý thuyết**

1.2.1. Mô hình ngôn ngữ lớn và hiện tượng ảo giác

1.2.2. Kỹ thuật sinh câu trả lời tăng cường truy xuất (RAG)

1.2.3. Các chiến lược chia đoạn văn bản

1.2.4. Tìm kiếm theo từ khóa với thuật toán BM25

1.2.5. Tìm kiếm ngữ nghĩa dựa trên vector nhúng

1.2.6. Tìm kiếm lai và phương pháp hợp nhất kết quả

1.2.7. Xếp hạng lại bằng mô hình cross-encoder

1.2.8. Xử lý câu hỏi tiếng Việt và câu hỏi nối tiếp

1.2.9. Bộ nhớ đệm và hiển thị dần câu trả lời

1.2.10. Các chỉ số đánh giá hệ thống hỏi đáp

**1.3. Công nghệ sử dụng**

1.3.1. Công nghệ phía giao diện

1.3.2. Công nghệ phía máy chủ

1.3.3. Mô hình ngôn ngữ lớn, mô hình nhúng và mô hình xếp hạng lại

1.3.4. Công cụ lưu trữ và tìm kiếm

1.3.5. Docker

**1.4. Kết luận chương 1**

**CHƯƠNG 2: PHÂN TÍCH VÀ THIẾT KẾ HỆ THỐNG**

**2.1. Xác định tác nhân**

2.1.1. Danh sách và mô tả các tác nhân

2.1.2. Bảng thuật ngữ

**2.2. Yêu cầu chức năng**

2.2.1. Biểu đồ use case tổng quát

2.2.2. Chức năng dành cho sinh viên

2.2.3. Chức năng dành cho quản trị viên

2.2.4. Chức năng xử lý của hệ thống

2.2.5. Quy tắc nghiệp vụ

**2.3. Yêu cầu phi chức năng**

2.3.1. Hiệu năng

2.3.2. Độ tin cậy của câu trả lời

2.3.3. Bảo mật

2.3.4. Khả năng sử dụng trên điện thoại

**2.4. Đặc tả một số use case quan trọng**

2.4.1. Use case Hỏi đáp

2.4.2. Use case Xem nguồn trích dẫn

2.4.3. Use case Đánh giá câu trả lời

2.4.4. Use case Quản lý tài liệu tri thức

2.4.5. Use case Cập nhật phiên bản tài liệu

**2.5. Thiết kế một số use case quan trọng**

2.5.1. Biểu đồ tuần tự hỏi đáp khi câu trả lời đã có trong bộ nhớ đệm

2.5.2. Biểu đồ tuần tự hỏi đáp khi phải truy xuất và sinh câu trả lời

2.5.3. Biểu đồ tuần tự hỏi đáp khi câu hỏi bị từ chối

2.5.4. Biểu đồ tuần tự nạp tài liệu tri thức

2.5.5. Biểu đồ tuần tự cập nhật phiên bản tài liệu

**2.6. Thiết kế cơ sở dữ liệu**

2.6.1. Thông tin các bảng trong cơ sở dữ liệu

2.6.2. Lược đồ cơ sở dữ liệu hệ thống

**2.7. Kiến trúc hệ thống**

2.7.1. Kiến trúc tổng thể

2.7.2. Luồng nạp dữ liệu và luồng truy vấn

**2.8. Kết luận chương 2**

**CHƯƠNG 3: CÀI ĐẶT, THỰC NGHIỆM VÀ ĐÁNH GIÁ**

**3.1. Môi trường và công cụ**

3.1.1. Môi trường phát triển và triển khai

3.1.2. Thư viện hỗ trợ

**3.2. Cài đặt các thành phần hệ thống**

3.2.1. Thu thập và trích xuất nội dung tài liệu

3.2.2. Chia đoạn và lập chỉ mục

3.2.3. Chuẩn hóa và viết lại câu hỏi

3.2.4. Truy xuất lai và xếp hạng lại

3.2.5. Kiểm soát câu trả lời

3.2.6. Sinh câu trả lời kèm trích dẫn nguồn

3.2.7. Bộ nhớ đệm và hiển thị dần câu trả lời

**3.3. Kết quả cài đặt giao diện**

3.3.1. Khung chat phía sinh viên trên ứng dụng vỏ

3.3.2. Trang quản trị

**3.4. Kiểm thử chức năng**

**3.5. Thực nghiệm và đánh giá**

3.5.1. Bộ dữ liệu đánh giá

3.5.2. Thiết lập thực nghiệm

3.5.3. Đánh giá khâu truy xuất và đóng góp của từng cải tiến

3.5.4. Đánh giá chất lượng câu trả lời

3.5.5. Đánh giá tốc độ phản hồi

3.5.6. So sánh với chatbot Hỏi & Đáp trên PTIT S-Link

3.5.7. Phân tích các trường hợp trả lời sai

**3.6. Kết luận chương 3**

**PHẦN KẾT LUẬN**

**1\. Tóm tắt các nội dung đã thực hiện**

**2\. Những điểm đạt được và hạn chế của hệ thống**

**3\. Hướng phát triển trong tương lai**

**TÀI LIỆU THAM KHẢO**

**DỰ KIẾN PHÂN BỔ SỐ TRANG**

| Phần | Số trang dự kiến |
| ----- | :---: |
| Phần đầu quyển (bìa, lời cảm ơn, nhận xét, mục lục, các danh mục) | khoảng 10 |
| Lời mở đầu | 2 |
| Chương 1: Tổng quan đề tài và cơ sở lý thuyết | 18 \- 20 |
| Chương 2: Phân tích và thiết kế hệ thống | 23 \- 25 |
| Chương 3: Cài đặt, thực nghiệm và đánh giá | 22 \- 25 |
| Phần kết luận | 2 |
| Tài liệu tham khảo | 2 |
| **Tổng phần nội dung (không tính phần đầu quyển)** | **69 \- 76** |

[image1]: <data:image/png;base64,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>