# Việc còn lại — Khánh, Ngọc và số liệu cho quyển

> Lập 2026-12-11, đối chiếu code `dev @ 791ba48` (sau PR #113) với `07-checklist-chung.md`,
> `docs/so-sanh-giao-dien-refactor-vs-dev.md` và quyển `documents/quyen/Đồ án tốt nghiệp nhóm 5.docx.md`.
> Toàn bộ số liệu đo, ảnh chụp và video demo làm trên máy Khánh để thống nhất một cấu hình chạy thử.
> Mục nào chưa có số liệu khi nộp thì giữ dòng "Đang thực hiện" trong quyển.
> **Cập nhật 2026-12-11 (tối):** Ngọc xong Đợt 1 (B1–B4 trừ xóa mềm) theo `17-ke-hoach-viec-con-lai-ngoc.md`; review 0 BLOCKER/MAJOR, 8 MINOR. Không chạm lõi RAG.

## A. Khánh còn phải làm

### A1. Code lõi RAG (mỗi mục xong bớt một dòng hạn chế ở 3.6)
- [ ] QT7: từ chối câu đòi dữ liệu cá nhân (ca kiểm thử 13 đang chưa đạt).
- [ ] QT4 + QT5: ưu tiên đoạn đúng khóa/ngành; prompt nêu đối tượng áp dụng và khuyến cáo đối chiếu văn bản gốc.
- [ ] LLM lỗi chỉ báo lỗi, không trả đoạn thay thế (`backend/app/generation/llm.py:107`).
- [ ] BM25 tách từ tiếng Việt; cross-encoder làm mặc định.
- [ ] Ưu tiên văn bản chính thức (`is_official`); mở rộng từ điển viết tắt (hiện 7 mục, `generation/query_rewriter.py:15`).
- [ ] Nhận diện bản scan, OCR theo từng tệp; QT2 hai ngưỡng.
- [ ] Đồng ý Đợt 2 xóa mềm (đảo PR #97, ADR `agent-workspace/decisions/0004`): sửa 1 dòng `retrieval/validity.py:13` + migration `0016`. Tùy chọn: dọn `pipeline.delete_ingested_document`, `bulk_delete_documents`.
- Lưu ý khi đo 3.5.5: nạp tài liệu vào nhóm sẽ xóa đệm của nhóm đó → nạp xong, hỏi mỗi câu một lần để hâm đệm rồi mới đo p95 trúng đệm. Chat giờ bắt buộc đăng nhập mã SV (không còn ẩn danh); `scripts/load_chat_stream.py` cần đăng nhập nếu dùng.

### A2. Đo đạc, dữ liệu
Xem mục C.

### Đã xong từ 02–11/12 (để đối chiếu)
- Bộ đoạn chia cố định (`ingestion/chunker.py:74`), truy xuất lọc theo `CHUNK_STRATEGY`, script `backfill_chunks.py`.
- Gói `backend/evaluation/` (hit@k, MRR, benchmark p50/p95 và TTFT), bộ D26 v2, multi-hop, global.
- CRUD nhóm tri thức kèm phòng ban, liên hệ (chưa có dữ liệu thật 6 nhóm).
- Admin: tab Mô hình, tab Tham số; nhóm tri thức dạng thẻ; chọn nhiều tài liệu và thao tác hàng loạt; trích xuất bằng job nền có tiến trình; xem tệp gốc, tô vị trí đoạn khi rê chuột; tải Markdown, tệp gốc.
- Ngoài checklist: query decomposition, provider Ollama, reranker Qwen, LLM riêng cho bước truy vấn, chuyển tham số `.env` lên trang quản trị.

## B. Ngọc

### B1. Bắt buộc (quyển đã viết hoặc đã hứa hội đồng)
| | Việc | Chỗ trong code |
|---|---|---|
| [x] | Token ứng dụng vỏ hạn 60 s + nonce dùng một lần (đã hứa Q-9), nonce lưu bộ nhớ (ADR 0001) | `core/student_identity.py`, `shell/school-server` |
| [x] | Hủy đệm theo nhóm tri thức khi nạp mới / kích hoạt / xóa / chuyển nhóm | `db/repositories.py`, `cache/answer_cache.py` |
| [x] | Phiên bản: bản mới trỏ bản cũ khi tải lên, kích hoạt trong giao dịch chia đoạn, gỡ `/supersede`, tệp trùng tên không ghi đè (ADR 0002) | `api/routes_quyen.py`, `db/repositories.py` |
| [x] | Không lưu phần dở khi ngắt / dừng / LLM lỗi (ADR 0003) | `api/routes.py` |
| [x] | Gỡ đăng ký/đăng nhập email và phiên ẩn danh ở backend | `api/routes.py`, `core/` |
| [x] | Luồng tải lên tự trích xuất (khớp UC07, 2.5.4) | FE `UploadPage`, `lib/ingest.ts` |
| [ ] | **Đợt 2 — xóa mềm theo 2.6** (ADR 0004): chờ Khánh đồng ý | `retrieval/validity.py:13`, migration `0016` |
| [ ] | Sửa 8 MINOR trong `agent-workspace/tasks/2026-12-11-viec-con-lai-ngoc/review.md` (quan trọng: chuyển nhóm bản đang có bản thay chờ không hủy đệm nhóm mới) + thay 2 `<select>` gốc ở trang Tải lên bằng shadcn `Select` (lệch font) | — |
| [ ] | QA trên trình duyệt theo kịch bản 1–15 trong plan 17 (đã dừng giữa chừng) | — |
| [ ] | README mục 2 còn nội dung landing cũ | `README.md` |

### B2. Đề xuất làm và đưa vào quyển
- [x] Panel "Thử với câu hỏi" (tab thứ 4 màn Cấu hình).
- [x] Nút Dừng khi đang hiển thị dần (cả phím Esc).

### B3. Làm thêm, không đưa vào quyển — [x] đã làm
Nút sao chép câu trả lời, chấm trạng thái `/health`, điền sẵn `?q=`, Ctrl+B, link "Tới nội dung chính", tìm kiếm và phân trang bảng tài liệu, tải nhiều tệp một lần, sửa Markdown sau khi đã nạp, bảo trì toàn kho.

### B4. Bỏ hẳn (trái CN01 hoặc không có trong quyển) — [x] đã dọn, ghi trong `docs/so-sanh-giao-dien-refactor-vs-dev.md`
Landing `/`, đăng ký bằng email, đăng nhập email chung, chat ẩn danh, chat trong trang quản trị, hộp thoại Cài đặt sinh viên, panel suy luận và chọn mức suy luận.

### B5. Quyển — sửa chữ, không cần số liệu
- [ ] Bộ đoạn chia cố định đã có: sửa câu "chưa tạo" ở 3.2.2, 3.5.2, chú thích Hình 3.7, 3.6 và Phần kết luận.
- [ ] Trọng số nhánh vector: quyển ghi 0,65 (3.2.4), code mặc định 0,5 (`core/config.py:203`).
- [ ] Query decomposition, Ollama, reranker Qwen: đưa vào Bảng 2.25 hay chỉ dùng cho thực nghiệm.
- [ ] Ca kiểm thử 12 ("chuyển trạng thái đã xóa"): giữ nguyên nếu Đợt 2 xóa mềm được làm.
- [ ] 3.3.1 thêm một câu về nút Dừng; 3.6 + Kết luận bỏ hạn chế đã khắc phục (hủy đệm theo nhóm, kích hoạt phiên bản một giao dịch); 3.6 thêm nonce vào hạn chế "chỉ đúng khi chạy một tiến trình".
- [ ] Sau Đợt 2: khôi phục các file thiết kế `documents/chuong-2/` mà PR #97 đã sửa.

## C. Cần Khánh gửi gấp cho quyển

| Tag | Mục | Khánh gửi |
|---|---|---|
| 🔴 GẤP | 3.1.1 | Cấu hình máy chạy thử: CPU, RAM, GPU (nếu có), hệ điều hành |
| 🔴 GẤP | 3.1.2 | Bộ mô hình chính: LLM, mô hình nhúng + số chiều, reranker (còn là Gemini 2.5 Flash + gemini-embedding-001 không) |
| 🔴 GẤP | 3.2.1 | Kho tài liệu: nguồn, ngày thu thập, số tài liệu, số đoạn theo Điều/Khoản và theo độ dài cố định |
| 🔴 GẤP | 3.2.4 | Cách tính điểm tổng hợp ở bước xếp hạng lại; lý do trọng số 0,5 và hằng số 60; N, k của cấu hình chạy |
| 🔴 GẤP | 3.2.5 | Bảng phòng ban + liên hệ 6 nhóm tri thức; giá trị hai ngưỡng (căn cứ, chọn nhóm) và bộ câu hiệu chỉnh |
| 🔴 GẤP | 3.3 | Ảnh: ứng dụng vỏ trên điện thoại thật; chụp lại Hình 3.2a, 3.3b với câu trả lời bình thường; câu trả lời đang hiển thị dần; Hình 3.7 có đoạn chia cố định; Hình 3.10 trang cấu hình 3 tab. Video demo |
| 🔴 GẤP | 3.4 | Chạy lại `pytest`, `vitest`: số ca đạt / bỏ qua / lỗi (1741/426 hiện tại đo trước ~60 commit) |
| 🔴 GẤP | 3.5.1 | Bộ câu gán nhãn văn bản gốc, chia tập điều chỉnh/kiểm tra; nguồn gốc các bộ câu (D26 v2, multi-hop, global, 56 câu) |
| 🔴 GẤP | 3.5.3 | Recall@k, Precision@k, MRR theo từng cấu hình (RAG cơ bản → bật từng cải tiến). Code đang tính hit@k + MRR, chưa có Precision@k: bổ sung hoặc giải thích quy đổi. Kèm 5 câu không dấu, viết tắt có/không chuẩn hóa |
| 🔴 GẤP | 3.5.4 | Lượt Ragas: bộ câu, phiên bản Ragas, CSDL và số chiều (qwen3 1024 vs cột 1536), tổng số câu, số câu từ chối; tỷ lệ đúng, tỷ lệ từ chối đúng trên bộ 56 câu; chấm tay một mẫu. Đổi mô hình thì đo lại |
| 🔴 GẤP | 3.5.5 | TTFT p50/p95 lượt lạnh, p95 khi trúng bộ nhớ đệm, đo qua API thật |
| 🔴 GẤP | 3.5.6 | Kết quả chạy cùng tập kiểm tra trên S-Link; bảng tiêu chí giao diện so với S-Link |
| 🔴 GẤP | 3.5.7 | Các ca trả lời sai từ lượt đo chính |
| 🟡 Sau khi có số | Kết luận | Điền số 3.5.3, 3.5.5, 3.5.6 vào Phần kết luận và 3.6 |
