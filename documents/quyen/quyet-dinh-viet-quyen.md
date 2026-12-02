# Quyết định viết quyển đồ án — nguồn DUY NHẤT khi viết quyển

> Cập nhật 2026-11-23 (bản 2: theo mục lục đã gửi thầy). Claude Code và Claude Cowork đều đọc file này trước khi viết quyển.
> Chỗ nào file khác (kế hoạch 02, specs, nhật ký) mâu thuẫn với file này → theo file này.
> **Mục lục chuẩn:** `documents/Mục lục báo cáo nhóm 5.docx.md` (đã gửi thầy Phong). Không tự thêm/bớt/đổi tên mục; cần đổi thì hỏi user.

## 1. Lịch (theo thông báo của thầy Phong)
| Mốc | Việc | Ghi chú |
|---|---|---|
| **25/11** | Gửi thầy **quyển lần 1: đủ Chương 1 + Chương 2** | Chương 3 cập nhật khi code xong |
| Cuối 11 | Thầy góp ý quyển lần 1 + xem sản phẩm | Demo bản `dev` hiện tại |
| **15/12** | Nộp quyển lần 2 (có Chương 3) | |
| 20/12 | Thầy trả góp ý (có thể họp) | |
| 22/12 | Bản cuối (nếu bị yêu cầu gửi lại) | |
| Theo Khoa | Nộp quyển lên hệ thống | |
| 25/12 → giữa 1 | Slide, hoàn chỉnh sản phẩm, trình bày thử | Bảo vệ dự kiến giữa tháng 1 |

### Kế hoạch chi tiết tới 25/11
| Ngày | Ngọc (+ Claude Code / Cowork) | Khánh |
|---|---|---|
| 23/11 | Dọn ngữ cảnh ✅; Cowork viết Chương 2; chụp lại 4 hình VP (mục 5) | Số liệu khảo sát S-Link (cho 1.1.2) |
| 24/11 | Xong Chương 2 (gồm 2.8); viết Chương 1 (Hình 1 ĐA ở 1.1.6) | Rà/góp nội dung 1.1.2 (S-Link), 1.2.3–1.2.8 (lý thuyết RAG) |
| 25/11 | Ghép quyển (bìa, mục lục, danh mục hình/bảng/từ viết tắt, lời mở đầu, Ch1, Ch2, tài liệu tham khảo của Ch1–2); rà soát → **gửi thầy** | Rà Chương 1 |

### Sau 25/11 → 15/12
1. Chuẩn bị buổi xem sản phẩm cuối tháng 11 (demo `dev`).
2. Code theo thiết kế Chương 2 (checklist `human-workspace/spec/03`, `04`), chốt D1 (LangChain hay lớp provider tự viết).
3. Đo đủ Bảng 7 ĐA → viết Chương 3 + Kết luận; sửa Ch1–2 theo góp ý → nộp 15/12.

## 2. Số trang dự kiến (theo mục lục đã gửi)
Chương 1: 18–20 · Chương 2: 23–25 · Chương 3: 22–25 · Lời mở đầu 2 · Kết luận 2 · Tài liệu tham khảo 2.

## 3. Mục lục Chương 1–2 (theo mục lục đã gửi + góp ý thầy, chỗ khác đã đánh dấu)
**Chương 1: Tổng quan đề tài và cơ sở lý thuyết**
- 1.1 Giới thiệu đồ án — 1.1.1 Bối cảnh và nhu cầu tra cứu thông tin của sinh viên · 1.1.2 Khảo sát chatbot Hỏi & Đáp trên PTIT S-Link · 1.1.3 Mục tiêu và ý nghĩa · 1.1.4 Phạm vi · 1.1.5 Các bài toán cần giải quyết · 1.1.6 Phương hướng giải quyết bài toán (**đặt Hình 1 của ĐA**)
- 1.2 Cơ sở lý thuyết — **gọn 4 mục theo góp ý thầy Phong (2026-11-23)**; khác mục lục đã gửi (bản gửi có 1.2.1–1.2.10). Trong mỗi mục dùng tiêu đề nhỏ a), b), c) không đánh số; 1.2 khoảng 8–9 trang.
  - 1.2.1 Mô hình ngôn ngữ lớn và kỹ thuật RAG — LLM, hiện tượng ảo giác, RAG cơ bản và hạn chế (dẫn sang cải tiến)
  - 1.2.2 Các kỹ thuật truy xuất trong RAG cải tiến — a) Chia đoạn văn bản · b) BM25 · c) Tìm kiếm bằng vector nhúng · d) Tìm kiếm lai và hợp nhất kết quả (RRF) · e) Xếp hạng lại bằng cross-encoder
  - 1.2.3 Xử lý câu hỏi và tối ưu thời gian phản hồi — a) Câu hỏi tiếng Việt không dấu, viết tắt · b) Viết lại câu hỏi nối tiếp · c) Bộ nhớ đệm · d) Hiển thị dần câu trả lời
  - 1.2.4 Các chỉ số đánh giá hệ thống hỏi đáp — Recall@k, Precision@k, MRR, Faithfulness, Answer relevancy, tỷ lệ từ chối đúng, p50/p95, TTFT
- 1.3 Công nghệ sử dụng — 1.3.1 Giao diện · 1.3.2 Máy chủ · 1.3.3 LLM, mô hình nhúng, mô hình xếp hạng lại · 1.3.4 Lưu trữ và tìm kiếm · 1.3.5 Docker
- 1.4 Kết luận chương 1

**Chương 2: Phân tích và thiết kế hệ thống**
- 2.1 Xác định tác nhân — 2.1.1 Danh sách và mô tả các tác nhân · 2.1.2 Bảng thuật ngữ
- 2.2 Yêu cầu chức năng — 2.2.1 Use case tổng quát · 2.2.2 Chức năng dành cho sinh viên · 2.2.3 Chức năng dành cho quản trị viên · **2.2.4 Chức năng xử lý của hệ thống (CN10–CN14)** · 2.2.5 Quy tắc nghiệp vụ (QT1–QT7 + quy tắc lưu câu trả lời, quyết định 16 trong `agent-workspace/current-status-task/2026-11-18.md`)
- 2.3 Yêu cầu phi chức năng — 2.3.1 Hiệu năng · 2.3.2 Độ tin cậy của câu trả lời · 2.3.3 Bảo mật · 2.3.4 Khả năng sử dụng trên điện thoại
- **2.4 Đặc tả một số use case quan trọng (5 use case)** — 2.4.1 Hỏi đáp · 2.4.2 Xem nguồn trích dẫn · 2.4.3 Đánh giá câu trả lời · 2.4.4 Quản lý tài liệu tri thức · 2.4.5 Cập nhật phiên bản tài liệu
- 2.5 Thiết kế một số use case quan trọng — 2.5.1 Tuần tự hỏi đáp khi câu trả lời đã có trong bộ nhớ đệm · 2.5.2 … khi phải truy xuất và sinh câu trả lời · 2.5.3 … khi câu hỏi bị từ chối · 2.5.4 Nạp tài liệu tri thức · 2.5.5 Cập nhật phiên bản tài liệu · **2.5.6 Đăng nhập · 2.5.7 Đánh giá câu trả lời · 2.5.8 Xem phản hồi** (thêm so với mục lục đã gửi — user chốt 2026-11-23; vượt 25 trang thì bỏ 2.5.8 trước)
- 2.6 Thiết kế CSDL — 2.6.1 Thông tin các bảng · 2.6.2 Lược đồ CSDL (ERD)
- 2.7 Kiến trúc hệ thống — 2.7.1 Kiến trúc tổng thể · 2.7.2 Luồng nạp dữ liệu và luồng truy vấn (2 biểu đồ hoạt động)
- **2.8 Kết luận chương 2**

> ⚠️ **2.2.4 KHÔNG phải đặc tả use case.** Đặc tả use case nằm ở **2.4**.

## 4. Quy tắc viết
| # | Quyết định |
|---|---|
| 1 | **2.3:** ghi số là **"mục tiêu đề xuất"**: TTFT p50 ≤ 2 s, p95 ≤ 8 s; trúng bộ nhớ đệm p95 ≤ 1 s; Faithfulness ≥ 0,9; tỷ lệ từ chối đúng ≥ 90%. Kèm cột "cách kiểm chứng" và một câu: sẽ đối chiếu với số đo S-Link ở Chương 3 |
| 2 | **Không** đưa ký hiệu đối chiếu code (✅/🆕) vào quyển. Chương 2 chỉ trình bày thiết kế; hiện trạng cài đặt để Chương 3 |
| 3 | Điểm **bổ sung so với ĐA/Hình 1** ghi rõ "bổ sung so với Hình 1" + một câu lý do: ô "Có trích dẫn hợp lệ?"; hủy bộ nhớ đệm theo nhóm tri thức khi nạp mới/xóa (QT6 ĐA chỉ nói thay thế/hết hạn); khóa đệm theo khóa–ngành; hạn đệm 7 ngày |
| 4 | **LLM:** Chương 2 viết "gọi Dịch vụ LLM qua API", **không** nêu tên thư viện (LangChain chưa chốt — D1). Chương 1 (1.3.3) nêu mô hình theo ĐA |
| 5 | **Thuật ngữ theo ĐA**, không theo `specs/2.1`: "token đầu tiên" (không phải "ký tự đầu tiên"), "độ trung thực" (không phải "độ trung thành"), "xử lý câu không dấu" (không hứa "khôi phục dấu"). Không sửa file specs |
| 6 | Mã kỹ thuật (tên bảng, cột, giá trị như `no_context`) chỉ dùng ở 2.6 và khi thật cần, định dạng như quyển mẫu. 2.4–2.5 viết bằng lời tiếng Việt |
| 7 | **Số trang Chương 2 (23–25):** 2.6.1 làm 1 bảng tổng quan rồi mỗi bảng một bảng cột (cỡ chữ 12, mỗi cột một dòng ý nghĩa). Vẫn vượt thì 2 bảng cấu hình (`app_config_overrides`, `model_profiles`) chỉ mô tả bằng đoạn văn |
| 8 | Không dùng phụ lục (quyển mẫu và mục lục đã gửi không có) |
| 9 | Văn phong + định dạng: skill `create-docs` (quyển mẫu thầy Phong) |

## 5. Hình Chương 2
| Số trong quyển | Nội dung | Ảnh dùng | Trạng thái |
|---|---|---|---|
| 2.2.1 | Use case tổng quát | `documents/chuong-2/VP_imgs/2.2.1-uc-tong-quat.png` | ✅ |
| 2.2.2 | Use case sinh viên | `VP_imgs/2.2.2-uc-sinh-vien.png` | 🔁 chụp lại: đường extend "Đổi tên hội thoại" |
| 2.2.3 | Use case quản trị viên | `VP_imgs/2.2.3-uc-admin.png` | ✅ |
| 2.5.1 | Trả lời từ bộ nhớ đệm | `documents/chuong-2/demo/2.5.1-tuan-tu-tra-loi-tu-bo-nho-dem.png` | ✅ |
| 2.5.2 | Truy xuất và sinh câu trả lời | `demo/2.5.2-tuan-tu-truy-xuat-va-sinh-cau-tra-loi.png` | ✅ trang ngang |
| 2.5.3 | Từ chối câu hỏi | `demo/2.5.3-tuan-tu-tu-choi-cau-hoi.png` | ✅ |
| 2.5.4 | Nạp tài liệu | `demo/2.5.4-tuan-tu-nap-tai-lieu.png` | ✅ |
| 2.5.5 | Cập nhật phiên bản | `demo/2.5.5-tuan-tu-cap-nhat-phien-ban.png` | ✅ |
| 2.5.6 | Đăng nhập | `demo/2.5.0-tuan-tu-dang-nhap.png` | ✅ (số repo 2.5.0) |
| 2.5.7 | Đánh giá câu trả lời | `demo/2.5.6a-tuan-tu-danh-gia-cau-tra-loi.png` | ✅ (số repo 2.5.6a) |
| 2.5.8 | Xem phản hồi | `demo/2.5.6b-tuan-tu-xem-phan-hoi.png` | ✅ (số repo 2.5.6b) |
| 2.6.2 | ERD 14 bảng | `VP_imgs/2.6.2-erd.png` | 🔁 chụp lại: khung `documents` che `updated_at`; thêm đường `supersedes_id` |
| 2.7.1 | Kiến trúc tổng thể | `VP_imgs/2.7.1-ktruc-tong the.png` | ✅ |
| 2.7.2 | Hoạt động luồng truy vấn | `VP_imgs/2.7.2a-truy-van.png` | 🔁 chụp lại: VP chưa vẽ lại đường (file đủ 20 luồng) |
| 2.7.2 | Hoạt động luồng nạp dữ liệu | `VP_imgs/2.7.2b-nap-data.png` | 🔁 chụp lại: như trên (file đủ 14 luồng) |

- Số mục 2.5.1–2.5.5 trùng số file repo; 2.5.6–2.5.8 đổi số so với tên file (bảng trên). Hình đánh số Hình 2.x theo thứ tự xuất hiện.
- **Không** dùng ảnh trong `demo/` cho 2.2.x, 2.6.2, 2.7.x (watermark).
- Viết trước bằng ảnh hiện có; thay ảnh 🔁 khi chụp lại.

## 6. Nơi lưu
- Chương 2: `documents/chuong-2/van-ban/`.
- Chương 1, quyển ghép (và Chương 3 sau này): `documents/quyen/`.

## 7. Góp ý của thầy Phong
| Ngày | Góp ý | Xử lý |
|---|---|---|
| 2026-11-23 | Bài toán cơ bản rõ; 1.2 Cơ sở lý thuyết chỉ nên gọn trong 4 mục thay vì 1.2.1–1.2.10 | Gom 1.2 thành 4 mục (mục 3) |

## 8. Chương 3 (user chốt 2026-11-27)
- Lượt này viết **tối đa phần có căn cứ**, ưu tiên trung thực; chỗ thiếu ghi `[CHỜ: …]`, không bịa. Dữ kiện duy nhất: `documents/quyen/ke-hoach-chuong-3.md`; việc còn thiếu: `human-workspace/spec/07-checklist-chung.md`.
- 3.5.4 dùng số Ragas Khánh đo 27/11 (ảnh `anh-chuong-3/ketqua-ragas.png`), ghi rõ cấu hình đo. Số trong `documents/rag-eval/` (định nghĩa chỉ số cũ) **không** đưa vào quyển.
- Hai cấu hình mô hình (chạy thử: Gemini; đo: qwen3-embedding) ghi riêng, không gộp, tới khi nhóm chốt một bộ.
- Cowork tiếp nối từ `Quyen_do_an_lan1.docx`, không đọc code; lưu `Quyen_do_an_lan2_nhap.docx`.

## 9. Còn chờ user
1. Hai phong cách hình (PlantUML cho tuần tự, VP cho phần còn lại): hỏi thầy Phong ở buổi góp ý lần 1.
