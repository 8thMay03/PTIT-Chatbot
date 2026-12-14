# Plan 19 — Khánh chụp 6 ảnh Chương 3 phụ thuộc kho Sổ tay D26

> **Đã duyệt (Ngọc, 2026-12-14).** Claude Code của Khánh chạy hết các bước, không hỏi lại quyền cho các lệnh ghi trong plan. Không commit, không đổi branch.
> Lý do chạy trên máy Khánh: kho trên máy Khánh có **Sổ tay sinh viên D26** đúng như lúc đo Chương 3; máy Ngọc không có. Các ảnh còn lại của Chương 3 Ngọc đã chụp, việc ghép hình Ngọc làm.

## Việc của Khánh: 6 ảnh
| Tệp ra | Dùng cho | Nội dung |
|---|---|---|
| `3-1b-hoi-thoai-moi.png` | Hình 3.1 (b) | Hội thoại mới, câu hỏi phổ biến |
| `3-2a-cau-tra-loi-co-trich-dan.png` | Hình 3.2 (a) | Câu trả lời có trích dẫn, danh sách nguồn Sổ tay D26 |
| `3-2b-danh-sach-nguon.png` | Hình 3.2 (b) | Danh sách nguồn |
| `3-2c-doan-goc.png` | Hình 3.2 (c) | Đoạn văn bản gốc, phần trích tô màu |
| `3-2d-khong-du-can-cu.png` | Hình 3.2 (d) | Thông báo không đủ căn cứ **kèm phòng ban phụ trách** |
| `3-3b-cac-doan.png` | Hình 3.3 (b) | Các đoạn đã chia của Sổ tay D26 (hai tab Theo Điều, Khoản / Chia cố định) |

Script còn ra thêm `3-2a-cau-tra-loi.png` (bản chưa cuộn) — gửi kèm, không sao.

## Không được làm
- Không tải lên, không cập nhật phiên bản, không xóa tài liệu (chế độ `khanh` của script không có bước ghi dữ liệu).
- Không sửa code sản phẩm. Lệch giữa giao diện và quyển → ghi vào mục **Kết quả** cuối file.

## Chuẩn bị (kiểm từng mục, ghi vào bảng Tiến độ)
| # | Việc | Lệnh / cách kiểm | Đạt khi |
|---|---|---|---|
| C1 | App chạy | `PTIT_AUTO_INGEST=false docker compose up -d`, mở `http://localhost:5173` | mở được |
| C2 | Kho đúng lúc đo | Trang quản trị → Tài liệu tri thức | Sổ tay sinh viên D26 **đang hiệu lực**; không có văn bản `so-tay-thu-nghiem-*` đang hiệu lực |
| C3 | Sổ tay D26 có đủ hai bộ đoạn | Mở chi tiết Sổ tay D26 | "Theo Điều, Khoản (n)" và "Chia cố định (m)" đều > 0. Nếu m = 0: vẫn chụp, ghi vào Kết quả (ảnh hưởng số đo so với RAG cơ bản) |
| C4 | Nhóm tri thức đã gán phòng ban (QT2) | Thẻ nhóm không còn "Chưa gán phòng ban" | ít nhất nhóm mặc định có phòng ban; chưa có thì gán trên trang quản trị rồi mới chụp |
| C5 | Tài khoản sinh viên thử khóa D22, ngành CN | `docker compose exec backend python -m scripts.create_student B22DCCN999 "Sinh viên thử" --password 12341234` | đăng nhập `/login` được |
| C6 | Admin | `ADMIN_EMAIL`, `ADMIN_PASSWORD` trong `.env` có giá trị (chỉ kiểm có/không, không in) | có |
| C7 | Công cụ | Node ≥ 18, Google Chrome đã cài | có |

## Các bước
1. Cài thư viện chụp (một lần):
   ```
   cd documents/quyen/hinh/chup
   npm install
   ```
2. Chụp (≈ 3–5 phút, chờ LLM trả lời):
   ```
   STUDENT_ID=B22DCCN999 STUDENT_PASSWORD=12341234 \
   ADMIN_EMAIL=<từ .env> ADMIN_PASSWORD=<từ .env> \
   node chup-chuong-3.mjs ../../anh-chuong-3/goc-khanh khanh
   ```
   - Dòng cuối phải là `Đủ ảnh`; có `THIẾU: …` thì xem lỗi, sửa điều kiện (C2–C5) rồi chạy lại.
   - Câu hỏi mặc định: `Q_OK` = "Mất thẻ sinh viên thì làm lại ở đâu, lệ phí bao nhiêu?", `Q_NO` = "Phí gửi xe máy theo tháng ở cơ sở Hà Đông là bao nhiêu?". Nếu câu trả lời của `Q_OK` bị từ chối (Sổ tay D26 không có nội dung đó) thì đặt `Q_OK` bằng một câu có đáp án trong bộ 152 câu đánh giá và chạy lại. Nếu `Q_NO` lại được trả lời thì đổi sang câu khác chắc chắn không có trong Sổ tay.
3. Mở xem **toàn bộ** từng ảnh, đối chiếu bảng kiểm:

| Ảnh | Phải thấy | Không được thấy |
|---|---|---|
| 3-1b | Hội thoại mới, câu hỏi phổ biến, dòng "D22 · …" ở đầu | — |
| 3-2a | Câu trả lời có số trích dẫn, nguồn **Sổ tay sinh viên D26**, "Áp dụng cho …" | tên `so-tay-thu-nghiem`, câu từ chối |
| 3-2b | Danh sách nguồn: tên văn bản, ngày ban hành, mục, đoạn trích | — |
| 3-2c | Đoạn gốc, phần trích tô màu | — |
| 3-2d | "Chưa đủ căn cứ…" **kèm tên phòng ban phụ trách** | thông báo không có phòng ban |
| 3-3b | Các đoạn của Sổ tay D26, hai tab có số > 0 | "Chia cố định (0)" |

4. Gửi Ngọc cả thư mục `documents/quyen/anh-chuong-3/goc-khanh/` (7 tệp PNG, ≈ 1–3 MB mỗi tệp).

**Tiêu chí xong:** đủ 6 ảnh ở bảng đầu, bảng kiểm đạt hết hoặc dòng không đạt đã ghi lý do ở Kết quả.

## Tiến độ
| Bước | Trạng thái | Ghi chú (kết quả thật) |
|---|---|---|
| C1–C7 | ⬜ | |
| 1 Cài | ⬜ | |
| 2 Chụp | ⬜ | |
| 3 Kiểm | ⬜ | |
| 4 Gửi | ⬜ | |

## Kết quả / lệch so với quyển
(Claude Code của Khánh ghi: dòng bảng kiểm không đạt, nguyên nhân, câu hỏi đã dùng nếu đổi `Q_OK`/`Q_NO`.)

---
## Phía Ngọc (để đối chiếu, Khánh không cần làm)
- Đã chụp ở `documents/quyen/anh-chuong-3/goc/`: `3-3a-form-tai-len`, `3-4a-hop-thoai-phien-ban`, `3-4b-danh-sach-phien-ban`, `3-5-cau-hinh`.
- Ngọc tự chụp `vo-01.png` (Hình 3.1a, ứng dụng vỏ trên điện thoại).
- Nhận ảnh Khánh → chép vào `goc/` → `cd documents/quyen/hinh/chup && python ghep-anh.py ../../anh-chuong-3/goc ..` → ra 8 tệp `hinh-3-*.png`.
