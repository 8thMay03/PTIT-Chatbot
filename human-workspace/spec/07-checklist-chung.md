# Checklist chung — việc còn lại để code khớp quyển và viết nốt Chương 3

> Lập 2026-11-27, đối chiếu code nhánh `feat/schema-theo-quyen` (chưa commit) với quyển lần 1 (Chương 2) và ĐA.
> Thay cho phần "còn lại" của `03`, `04` (dấu tick trong hai file đó theo `92aa804`, đã cũ).
> Cột **Mở khóa** = mục quyển viết được khi xong việc. Xong việc nào → đánh `[x]`, rồi Claude Code xóa dòng `[CHỜ]` tương ứng trong `documents/quyen/ke-hoach-chuong-3.md`.
> Ước lượng 27/11: sản phẩm ~65% (Ngọc ~85%, Khánh ~50%, thực nghiệm ~20%); quyển viết được tối đa ~62–65%.

## A. Đo và dữ liệu — chặn Chương 3 nhiều nhất
| | Việc | Người | Mở khóa |
|---|---|---|---|
| [ ] | Xác nhận lượt đo Ragas 27/11: tổng số câu, số câu bị từ chối, LLM sinh câu trả lời, bộ câu hỏi dùng, **đo trên CSDL/chỉ mục nào** (qwen3-embedding 0.6B tối đa 1024 chiều ≠ cột 1536 của hệ thống) | Khánh | 3.1.2, 3.5.4 |
| [ ] | Khảo sát giao diện S-Link theo 7 tiêu chí (1.1.3, 2.3.4), kèm ảnh | Khánh | 3.5.6 b |
| [ ] | Chốt bộ mô hình chính để đo (qwen3-embedding hay gemini-embedding) và đo lại cho khớp hệ thống chạy thử | Cả nhóm | 3.1.2, 3.5 |
| [ ] | Bộ 150–200 câu gán nhãn phần văn bản gốc + đáp án chuẩn, chia tập điều chỉnh/kiểm tra | Cả nhóm | 3.5.1 |
| [ ] | Recall@k, Precision@k, MRR theo nhãn văn bản gốc; ma trận cấu hình (RAG cơ bản → bật từng cải tiến) | Khánh | 3.5.3 |
| [ ] | Tỷ lệ đúng, tỷ lệ từ chối đúng (gộp câu có đáp án + 56 câu không đáp án); chấm tay một mẫu | Khánh | 3.5.4 |
| [ ] | Script đo p50/p95 TTFT lượt lạnh, p95 khi trúng bộ nhớ đệm, tách theo trạng thái câu trả lời | Ngọc | 3.5.5 |
| [ ] | Chạy cùng tập kiểm tra trên S-Link (câu trả lời, thời gian, tiêu chí giao diện) | Khánh | 3.5.6 |
| [ ] | Gom các ca trả lời sai từ lượt đo chính | Cả nhóm | 3.5.7 |
| [ ] | Bảng phòng ban + liên hệ của 6 nhóm tri thức, chọn nhóm mặc định | Khánh | 3.2.5 |
| [ ] | Cấu hình máy chạy thử (CPU, RAM, hệ điều hành) | Ngọc | 3.1.1 |

## B. Code lõi RAG (Khánh) — mỗi việc xong thì bớt một dòng "Hạn chế"

> **2026-12-11:** toàn bộ A1 trên nhánh `feat/a1-rag-core` đã xong. Chi tiết dòng hạn chế 3.6 nào nay
> đã sai, ticket và nơi cài đặt: xem `ke-hoach-chuong-3.md` mục **6b. A1 đã làm**.

| | Việc | Quyển |
|---|---|---|
| [x] | Tạo bộ đoạn chia cố định cho mọi tài liệu; truy xuất lọc theo `CHUNK_STRATEGY` | UC07 b4, Bảng 2.25 — **cần cho 3.5.3** |
| [x] | QT7: từ chối câu đòi dữ liệu cá nhân/giao dịch (ca "điểm môn CSDL của em" đang sai) | QT7, UC02 4a |
| [x] | QT4: ưu tiên đoạn đúng khóa/ngành (bảng `audiences`); prompt nêu đối tượng áp dụng | QT4 |
| [x] | QT5 + Bảng 3: khuyến cáo đối chiếu văn bản gốc; ngữ cảnh gửi LLM kèm tên văn bản, ngày ban hành, năm học | QT5, 2.5.2 |
| [x] | LLM lỗi chỉ báo lỗi, không trả đoạn thay thế (`generation/llm.py` FALLBACK) | UC02 8a |
| [x] | Gắn khóa/ngành, năm học, hết hạn, vị trí đầu/cuối cho từng đoạn | UC07 b4, 2.6 |
| [x] | BM25 tách từ tiếng Việt (chốt D5); cross-encoder mặc định + đo thời gian tăng thêm | CN12 |
| [x] | Ưu tiên nguồn chính thức (`is_official`); mở rộng từ điển viết tắt (hiện 7 mục) | CN12, CN11 |
| [x] | Nhận diện bản scan (gán `is_scanned`), OCR theo từng tệp | UC07 3a |
| [x] | QT2 hai ngưỡng (căn cứ / chọn nhóm) | QT2, 2.5.3 |

## C. Code nghiệp vụ (Ngọc)
| | Việc | Quyển |
|---|---|---|
| [ ] | Token ứng dụng vỏ hạn 60 s + nonce dùng một lần (đã hứa hội đồng Q-9; hiện 300 s, không nonce) | 2.5.6 |
| [ ] | Hủy đệm theo **nhóm** + tăng `cache_epoch` khi nạp mới/kích hoạt (hiện theo tài liệu) | UC07 b6, 2.5.4 |
| [ ] | Cập nhật phiên bản: bản mới trỏ bản cũ khi đang xử lý; kích hoạt trong một giao dịch | UC08, 2.5.5 |
| [ ] | Chỉ lưu câu trả lời sau bước kiểm QT1 (hiện lưu phần dở khi client ngắt) | 2.2.5 |
| [ ] | Luồng nạp tự chạy hết ở máy chủ; trạng thái `processing → active`, lỗi 3b; nhúng theo lô, giãn nhịp khi gặp 429 | UC07, 2.5.4 |
| [ ] | Gỡ đăng ký/đăng nhập email và phiên ẩn danh (FE5 còn lại) | CN01 |
| [ ] | Khóa chính UUID, `conversations.title` NOT NULL, xóa cột thừa | 2.6 |
| [ ] | Chạy ứng dụng vỏ trên điện thoại thật + chụp ảnh S1a; chụp lại S3b, S4, S9b khi LLM chạy bình thường (ảnh hiện tại là câu trả lời dự phòng) | 3.3.1 |
| [ ] | Ghi hạn chế 1 tiến trình (parse job, rate limit trong bộ nhớ) hoặc chuyển sang CSDL | 3.6 |
| [ ] | README (bỏ ChromaDB, thêm cách chạy ứng dụng vỏ); ESLint | — |

## D. Quyết định đang chờ
- [ ] Tài liệu tổng hợp nhiều nhóm (sổ tay sinh viên): nạp nguyên cuốn vào một nhóm hay tách theo chương.
- [ ] Ngành: hiển thị mã ("CN") hay thêm bảng đối chiếu tên ngành (quyển chưa có).
- [ ] D1 (LangChain — hiện không dùng), D5 (pyvi/underthesea).
- [ ] Chương 1 (1.2.2 b, 1.3.4) viết BM25 dùng tách từ tiếng Việt nhưng code chưa có: hoặc Khánh làm (mục B), hoặc sửa Chương 1 khi sửa theo góp ý thầy.
- [ ] Hướng phát triển trong Phần kết luận: viết theo hướng khắc phục hạn chế + các điểm quyển đã gọi là hướng phát triển (chờ user duyệt).
