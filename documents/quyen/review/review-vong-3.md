# Báo cáo rà soát quyển đồ án — vòng 3 (vòng cuối)

**Phạm vi:** `quyen.txt` trích từ bản giao (2335 dòng, trang in 1–57), đối chiếu với phản hồi của agent chính ở cuối `review-vong-2.md`.
**Ngày rà:** 24/11/2026

## Đánh giá nhanh

Cả 3 mục Phải sửa của vòng 2 đã được sửa đúng. Không phát hiện lỗi mới do sửa. Mục lục và các danh mục không còn ký hiệu lạ. Thầy đã kiểm tra tự động cả 110 dòng của mục lục, danh mục hình và danh mục bảng: số trang khớp thân bài.

---

## PHẦN 1 — PHẢI SỬA

Không còn mục nào.

| Mục vòng 2 | Kết quả | Vị trí |
|---|---|---|
| P1 bỏ chữ "trả lời đúng" | Đã sửa | dòng 507–508 |
| P2 không suy đoán cơ chế bên trong S-Link | Đã sửa: cơ chế nêu ở dạng điều kiện ("Nếu hệ thống so khớp trực tiếp…"), S-Link chỉ được nêu như hiện tượng quan sát được | dòng 901–904 |
| P3 khóa chính | Đã sửa: "UUID, trừ bảng cấu hình dùng tên khóa cấu hình và bảng nguồn đệm dùng khóa ghép"; khớp `2.6-csdl.sql:174,196` và Bảng 2.23 | dòng 1872–1874 |

---

## PHẦN 2 — NÊN SỬA (không bắt buộc, có thể để quyển lần 2)

Các mục vòng 2 đã xử lý:
- N1: bỏ "chứ không chỉ" (dòng 748–749).
- N2: câu kiến trúc ở 2.8 đã khớp 2.7.1 (dòng 2250–2252).
- N3: không còn ký hiệu ⟦…⟧ (0 lần trong bản giao).
- N4: [14] đã thêm pp. 77–82.

Các mục vòng 2 còn để nguyên (đều là diễn đạt, không ảnh hưởng tính đúng):
1. **N5:** dòng 990–991 "MRR được dùng từ đánh giá hỏi đáp của hội nghị TREC [14]" → "MRR là thước đo chính trong đánh giá hỏi đáp của TREC-8 [14]".
2. **N6:** dòng 1001–1002 lặp ý "Recall@k và Precision@k được lấy trung bình trên các câu hỏi có đáp án", vì Q đã được định nghĩa ở dòng 987–988 → nên bỏ.
3. **N7:** dòng 1523 ghép hai ý không liên quan ("Câu chèn lệnh bị chặn ở bước (3), và khóa API…") → tách thành hai câu.
4. **N8:** dòng 444 "Cách tổ chức này giúp…" đứng ngay sau câu về trạng thái dữ liệu → chuyển lên sau câu về hai người chấm.
5. **N9:** dòng 515 "căn cứ cho từng cải tiến ở mục 1.1.6" → "căn cứ cho phần lớn các cải tiến ở Bảng 1.6".
6. **N10:** [19] nên đổi sang đường dẫn hiện hành https://developers.openai.com/api/docs/models/text-embedding-3-small.

---

## PHẦN 3 — GHI NHẬN

- **G1.** Phần khảo sát S-Link (1.1.2) và 1.2.3 a) giờ chỉ nói điều dữ liệu cho phép:
  - nêu đúng cặp câu nào, kết quả nào;
  - nói rõ phần chưa chấm;
  - không suy đoán cơ chế bên trong của hệ thống hộp đen.
- **G2.** Mô tả khóa chính ở 2.6 khớp DDL và Bảng 2.23.
- **G3.** Số trang trong mục lục và các danh mục khớp 110/110. Tài liệu tham khảo [1]–[22] dẫn theo thứ tự xuất hiện; nguồn nào cũng có thật và đúng nội dung được trích (đã xác minh ở vòng 1 và vòng 2).
- **G4.** Qua 3 vòng, 13 + 3 mục Phải sửa đã được xử lý đầy đủ. Không có nguồn bịa, và Chương 2 không hứa điều thiết kế không có.

---

## Kết luận

**Đạt.**

Quyển lần 1 (phần đầu quyển, Chương 1, Chương 2, Tài liệu tham khảo) đủ điều kiện gửi TS. Đào Ngọc Phong. Sáu mục Nên sửa còn lại có thể làm cùng đợt sửa theo góp ý của thầy, trước hạn 15/12.

Nhắc nhóm, ngoài phạm vi quyển:
- báo thầy việc Bảng 1.3 lệch chữ so với Bảng 1 ĐA;
- cập nhật specs 2.6 và 2.2 theo quy tắc hủy đệm khi xóa tài liệu;
- ghi tiêu chí đếm "trang web chung" trong phiếu chấm.
