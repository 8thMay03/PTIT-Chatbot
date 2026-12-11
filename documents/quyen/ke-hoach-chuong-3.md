# Chương 3 + Phần kết luận — bản giao cho Claude Cowork (lượt 2)

> Lập 2026-11-27. **Tiếp nối** quyển lần 1 `documents/quyen/Quyen_do_an_lan1.docx` (Chương 1, 2 đã đủ — không sửa trong lượt này).
> Đọc kèm: `documents/quyen/quyet-dinh-viet-quyen.md` (quy tắc viết, thuật ngữ), skill `create-docs`.
> Mục tiêu lượt này: viết **tối đa phần có căn cứ**, không phải đủ quyển. Hạn quyển lần 2: 15/12.
> Việc còn thiếu để viết nốt: `human-workspace/spec/07-checklist-chung.md` (Cowork **không** cần đọc file đó; chỉ để ghi chú chỗ chờ).

## 1. Ba quy tắc trung thực (bắt buộc)
1. **Chỉ dùng dữ kiện trong file này.** Không suy diễn số, không viết như đã làm điều chưa làm.
2. Chỗ thiếu dữ kiện: giữ tiêu đề mục, viết phần có căn cứ, chèn dòng in đậm `[CHỜ: <cần gì>]`. Không bỏ trống mục, không bịa để lấp.
3. Chức năng đã thiết kế ở Chương 2 nhưng **chưa cài đặt** → không mô tả ở 3.2; ghi vào hạn chế (mục 6 dưới đây) ở 3.6 và Phần kết luận.

## 2. Dữ kiện cài đặt (cho 3.1, 3.2)
**3.1.1 Môi trường.** Hệ thống chạy bằng Docker Compose gồm ba dịch vụ: CSDL PostgreSQL 16 có phần mở rộng pgvector, máy chủ FastAPI (Python 3.11), giao diện web (Vite khi phát triển, Nginx khi triển khai). Ứng dụng vỏ là ứng dụng di động viết bằng Expo (React Native) mở khung chat trong WebView; kèm một máy chủ nhỏ mô phỏng app của trường, ký danh tính sinh viên bằng khóa dùng chung. `[CHỜ: cấu hình máy chạy thử — CPU, RAM, hệ điều hành]`

**3.1.2 Thư viện và mô hình.**
- Máy chủ: FastAPI, Pydantic, SQLAlchemy 2, Alembic (quản lý phiên bản lược đồ), psycopg 3, pgvector (chỉ mục HNSW), rank_bm25; trích xuất tài liệu bằng Docling và LlamaParse.
- Giao diện: React 18, TypeScript, Vite 5, markdown-it và DOMPurify (hiển thị câu trả lời an toàn); ứng dụng vỏ: Expo, react-native-webview.
- Lớp kết nối LLM do nhóm tự viết (trả lời lời hứa ở 1.3.3; không dùng LangChain): gọi được OpenAI, Gemini, Azure OpenAI và dịch vụ tương thích OpenAI; có thử lại một tầng và giới hạn thời gian cho mỗi lượt hỏi.
- **Mô hình là phần cấu hình, không gắn chặt vào mã nguồn** (đúng như 1.3.3): quản trị viên chọn LLM, mô hình nhúng, mô hình xếp hạng lại trên trang quản trị; khóa API được mã hóa khi lưu. Cột vector giữ 1536 chiều như thiết kế 2.6.
- Viết theo khung của Chương 1: LLM thuộc nhóm đã nêu ở 1.3.3 — **bản chạy thử hiện dùng Gemini 2.5 Flash, mô hình nhúng gemini-embedding-001 (1536 chiều)**; đổi sang GPT-4o-mini hoặc text-embedding-3-small không phải sửa mã hay lược đồ. Mô hình dùng cho kết quả cuối được chọn sau thực nghiệm `[CHỜ: so sánh mô hình nhúng/xếp hạng lại trên tập điều chỉnh]`.
- Lượt đo chất lượng ở 3.5.4 dùng mô hình nhúng qwen3-embedding:0.6b — ghi rõ ở 3.5.4, không gộp với cấu hình chạy thử. `[CHỜ: LLM sinh câu trả lời trong lượt đo — Khánh xác nhận]`
- Không viết: LangChain, thư viện tách từ tiếng Việt (chưa cài — xem hạn chế).

**3.2.1 Trích xuất.** Quản trị viên tải PDF/DOCX; hệ thống trích xuất sang văn bản có cấu trúc (giữ tiêu đề, bảng) trong tác vụ nền có tiến trình; quản trị viên xem và sửa nội dung trích xuất trước khi chia đoạn. Kho thử nghiệm: sổ tay sinh viên khóa D21, D26 và các hướng dẫn thủ tục của Học viện. Chưa phân biệt tự động bản scan.

**3.2.2 Chia đoạn, lập chỉ mục.** Chia theo Chương, Điều, Khoản, Điểm, nhận diện cả khi văn bản không có tiêu đề định dạng; không làm mất dòng của bảng, ghép bảng bị ngắt trang; mỗi đoạn con gắn với đoạn cha (Điều đầy đủ) để đưa đủ ngữ cảnh. Mỗi đoạn có văn bản tìm kiếm cho BM25 và vector lưu trong PostgreSQL. **Bộ đoạn chia độ dài cố định chưa được tạo** → `[CHỜ: chia cố định]`.

**3.2.3 Chuẩn hóa, viết lại.** Câu hỏi được chuẩn hóa Unicode, so khớp phạm vi trên dạng bỏ dấu nên câu viết không dấu không còn bị từ chối nhầm (lỗi đã ghi nhận trên S-Link ở 1.1.2); mở rộng viết tắt (từ điển hiện có 7 mục); câu hỏi nối tiếp được viết lại theo luật dựa trên lịch sử hội thoại; câu viết lại được lưu để kiểm tra.

**3.2.4 Truy xuất lai, xếp hạng lại.** Tìm kiếm vector và BM25, hợp nhất bằng RRF có trọng số: mỗi nhánh cộng trọng số/(60 + thứ hạng), trọng số nhánh vector đặt được (mặc định 0,65), nhánh BM25 nhận phần còn lại; chạy được ba chế độ vector / bm25 / hybrid theo cờ cấu hình; loại đoạn thuộc văn bản hết hạn, bị thay thế hoặc đã xóa. Xếp hạng lại: mặc định bằng điểm tổng hợp, cross-encoder là tùy chọn. BM25 hiện tách từ theo khoảng trắng, chưa dùng thư viện tách từ tiếng Việt. Chưa ưu tiên đoạn theo khóa/ngành của sinh viên.

**3.2.5 Kiểm soát câu trả lời.** Từ chối câu ngoài phạm vi và câu chèn lệnh; ngưỡng căn cứ đã được hiệu chỉnh bằng thực nghiệm trên bộ câu hỏi của nhóm; sau khi sinh, câu trả lời không có trích dẫn hợp lệ bị thay bằng thông báo không đủ căn cứ (QT1); mỗi câu trả lời được gán một trong năm trạng thái (đã trả lời, ngoài phạm vi, chèn lệnh, không đủ căn cứ, lỗi). Thông báo không đủ căn cứ ghép phòng ban của nhóm tri thức `[CHỜ: bảng phòng ban của 6 nhóm]`.

**3.2.6 Sinh câu trả lời kèm trích dẫn.** LLM chỉ được dùng k đoạn đã truy xuất, đánh dấu nguồn bằng [n]; mỗi nguồn hiển thị tên văn bản, ngày ban hành, Điều/Khoản, đoạn trích; sau câu trả lời có tối đa 3 câu hỏi liên quan (cấu hình được).

**3.2.7 Bộ nhớ đệm, hiển thị dần.** Khóa đệm gồm câu hỏi đã viết lại, khóa và ngành; hạn tối đa 7 ngày và không vượt hạn của đoạn nguồn; câu trả lời đệm bị hủy khi thay phiên bản, xóa tài liệu, sửa thông tin tài liệu hoặc đổi cấu hình thực nghiệm. Hủy theo cả nhóm tri thức khi nạp tài liệu mới (2.2.5, 2.5.4) chưa cài đặt — xem hạn chế. Câu trả lời truyền dần theo từng phần (sự kiện bắt đầu, từng bước xử lý, nội dung, thay câu trả lời, câu hỏi liên quan, kết thúc).

## 3. Giao diện (3.3) — ảnh trong `documents/quyen/anh-chuong-3/`
| Tệp | Nội dung | Mục |
|---|---|---|
| `s1b-ung-dung-vo-dang-nhap.png` | WebView nhận danh tính từ ứng dụng vỏ | 3.3.1 |
| `s1d-dang-nhap-sai.png` | Đăng nhập bằng mã sinh viên trên trình duyệt | 3.3.1 |
| `s2-cau-hoi-pho-bien.png` | Hội thoại mới, câu hỏi phổ biến | 3.3.1 |
| `s4-tra-loi-co-nguon.png` | Câu trả lời kèm trích dẫn và danh sách nguồn | 3.3.1 |
| `s5-danh-sach-nguon.png`, `s6-doan-goc.png` | Danh sách nguồn; đoạn văn bản gốc | 3.3.1 |
| `s9-gop-y.png`, `s9b-da-danh-gia.png` | Đánh giá không hữu ích, góp ý | 3.3.1 |
| `s10-lich-su.png` | Lịch sử hội thoại | 3.3.1 |
| `w2-web-1440.png` | Bố cục trên máy tính | 3.3.1 |
| `a2`…`a8-*.png` | Danh sách tài liệu, tải lên, các đoạn đã chia, cập nhật phiên bản, phản hồi, cấu hình thực nghiệm | 3.3.2 |
`[CHỜ: ảnh ứng dụng vỏ trên điện thoại thật]`

`[CHỜ: ảnh đang hiển thị dần (S3b) — ảnh cũ trùng S4 nên đã bỏ]`

⚠️ `s4`, `s9b` chụp lúc Dịch vụ LLM lỗi nên câu trả lời trong ảnh là đoạn dự phòng ("Mô hình ngôn ngữ đang tạm thời gặp sự cố…"), **không phải câu trả lời bình thường** → chèn tạm, ghi chú `[CHỜ: chụp lại khi LLM hoạt động]`; không mô tả nội dung câu trả lời trong ảnh.

## 4. Kiểm thử chức năng (3.4) — đã chạy thật ngày 26–27/11
| Ca kiểm thử | Use case | Kết quả |
|---|---|---|
| Đăng nhập mã sinh viên: sai mật khẩu bị báo lỗi, đúng thì vào hội thoại mới | UC01 | Đạt |
| Ứng dụng vỏ truyền danh tính đã ký thì tự đăng nhập; chữ ký giả, sửa họ tên, quá hạn bị từ chối | UC01 | Đạt |
| Câu có trong tài liệu: hiển thị dần, có trích dẫn, danh sách nguồn | UC02 | Đạt |
| Mở nguồn: đoạn gốc tô phần được trích, mở được văn bản nguồn | UC03 | Đạt |
| Câu không có trong tài liệu: thông báo không đủ căn cứ | UC02 (7a) | Đạt |
| Hỏi lại câu đã trả lời: trả từ bộ nhớ đệm | UC02 (5a) | Đạt |
| Đánh giá không hữu ích kèm góp ý; quản trị viên thấy ở màn phản hồi | UC06, UC09 | Đạt |
| Mở lại, đổi tên, xóa hội thoại | UC05 | Đạt |
| Tải lên DOCX: trích xuất, chia đoạn, chuyển đang hiệu lực; tệp sai định dạng bị báo lỗi | UC07 (2a) | Đạt |
| Cập nhật phiên bản: bản mới phiên bản 2, bản cũ đã bị thay thế, câu trả lời đệm liên quan bị hủy | UC08 | Đạt |
| Cập nhật phiên bản khác đối tượng áp dụng bị từ chối | UC08 (3a) | Đạt |
| Xóa tài liệu chuyển trạng thái đã xóa | UC07 | Đạt |
| Câu hỏi đòi dữ liệu cá nhân ("điểm môn CSDL của em") | UC02 (4a), QT7 | **Chưa đạt**: trả "không đủ căn cứ" thay vì từ chối ngoài phạm vi |

Kiểm thử tự động: 1741 ca phía máy chủ đạt (24 bỏ qua, 0 lỗi), 426 ca phía giao diện đạt.

## 5. Thực nghiệm (3.5)
**3.5.1 Bộ dữ liệu.** Hiện có: bộ 100 câu có đáp án chuẩn dùng cho đánh giá câu trả lời; bộ 300 câu đánh giá truy xuất; bộ 56 câu không có đáp án trong tài liệu. Bộ 150–200 câu gán nhãn phần văn bản gốc, chia tập điều chỉnh/kiểm tra theo ĐA **chưa có** → `[CHỜ: bộ dữ liệu gán nhãn]`.

**3.5.2 Thiết lập.** Viết thiết lập theo Bảng 2.25 (RAG cơ bản = chia cố định + chỉ vector, tắt các cờ; bật lần lượt từng cải tiến; xóa bộ nhớ đệm giữa các lượt). Ghi rõ: **lượt đo hiện có mới là một cấu hình** (dưới đây).

**3.5.3 Truy xuất, đóng góp từng cải tiến.** `[CHỜ: Recall@k, Precision@k, MRR theo từng cấu hình]` — không dùng số Ragas cho mục này.

**3.5.4 Chất lượng câu trả lời — SỐ ĐO CHÍNH THỨC HIỆN CÓ (Khánh, 27/11, ảnh `anh-chuong-3/ketqua-ragas.png`).**
Cấu hình: mô hình nhúng qwen3-embedding:0.6b; tìm kiếm lai hợp nhất bằng RRF có trọng số, trọng số nhánh vector 0,5 (hai nhánh ngang nhau); tắt xếp hạng lại; đưa 4 đoạn vào LLM; LLM chấm điểm là gpt-4.1-mini (công cụ Ragas). 92 câu được hệ thống trả lời.

| Chỉ số | Điểm | Tính trên |
|---|---|---|
| Faithfulness (độ trung thực) | 0,954 | 92 câu có trả lời |
| Answer relevancy | 0,786 / 0,731 | câu có trả lời / mọi câu |
| Context precision | 0,842 | câu có trả lời |
| Context recall | 0,837 | câu có trả lời |
| Answer correctness | 0,699 / 0,650 | câu có trả lời / mọi câu |

Cách viết nhận xét (chỉ những gì số cho phép):
- Độ trung thực 0,954 đạt mục tiêu ≥ 0,9 ở Bảng 2.6.
- Context precision/recall ở đây là chỉ số do LLM chấm của Ragas, khác Precision@k/Recall@k theo nhãn văn bản gốc định nghĩa ở 1.2.4.
- Chỉ số "tính trên mọi câu" thấp hơn "câu có trả lời" vì các câu hệ thống không trả lời được tính điểm thấp.
- **Chưa xác định được lượt đo chạy trên CSDL nào:** qwen3-embedding:0.6b cho vector tối đa 1024 chiều, còn cột vector của hệ thống là 1536 chiều → lượt đo không chạy trên CSDL của hệ thống. Viết 3.5.4 là "kết quả trên cấu hình đo riêng", không gọi là kết quả của hệ thống chạy thử. `[CHỜ: Khánh xác nhận CSDL/chỉ mục và số chiều vector của lượt đo]`
- `[CHỜ: tổng số câu của lượt đo và số câu bị từ chối — Khánh xác nhận]`, `[CHỜ: tỷ lệ từ chối đúng]`, `[CHỜ: kiểm chứng chấm tay trên một mẫu]`.

**3.5.5 Tốc độ.** `[CHỜ: p50/p95 TTFT lượt lạnh, p95 khi trúng bộ nhớ đệm]`. Không đưa số đo lẻ.
**3.5.6 So sánh S-Link** — hai phần:
- a) Câu trả lời và thời gian: `[CHỜ: chạy cùng tập kiểm tra trên S-Link]`.
- b) **Giao diện** (2.3.4 hứa "so sánh theo bảng tiêu chí khảo sát ở Chương 3"; Chương 1 chưa có bảng này). Tiêu chí lấy từ mục tiêu giao diện ở 1.1.3 và yêu cầu 2.3.4, không thêm tiêu chí khác: (1) ưu tiên màn hình điện thoại; (2) nhúng được vào ứng dụng của trường; (3) nguồn trích dẫn bấm xem được đoạn gốc; (4) câu hỏi gợi ý dạng nút bấm; (5) lịch sử hội thoại; (6) hiển thị dần câu trả lời; (7) trạng thái riêng khi đang tải, mất kết nối, lỗi máy chủ.
  Phía hệ thống (đã kiểm trên giao diện thật, ảnh mục 3): đạt cả 7 tiêu chí; tiêu chí (2) mới kiểm bằng trình duyệt mô phỏng WebView, chưa kiểm trên điện thoại thật.
  Phía S-Link: `[CHỜ: Khánh khảo sát giao diện S-Link theo 7 tiêu chí, kèm ảnh chụp]`. Viết dạng bảng tiêu chí × (S-Link, hệ thống).
**3.5.7 Phân tích trường hợp sai.** Có một ca đã biết: câu hỏi điểm cá nhân không bị từ chối (QT7) — **nay đã từ chối đúng**, xem mục 6b. `[CHỜ: các ca sai từ lượt đo chính]`.

## 6. Hạn chế (cho 3.6 và Phần kết luận) — chỉ ghi các điểm sau
- Chưa tạo bộ đoạn chia cố định nên chưa so được với RAG cơ bản đúng nghĩa.
- Chưa ưu tiên theo khóa/ngành và chưa yêu cầu LLM nêu đối tượng áp dụng, khuyến cáo đối chiếu văn bản gốc (QT4, QT5).
- Chưa từ chối câu đòi dữ liệu cá nhân (QT7).
- BM25 chưa tách từ tiếng Việt; xếp hạng lại mặc định chưa dùng cross-encoder.
- Khi Dịch vụ LLM lỗi, hệ thống trả các đoạn liên quan thay vì chỉ báo lỗi.
- Chưa phân biệt bản scan; tài liệu dài dễ chạm hạn mức của dịch vụ nhúng.
- Một số trạng thái lưu trong bộ nhớ máy chủ nên chỉ đúng khi chạy một tiến trình.
- Nạp tài liệu mới chưa hủy câu trả lời đệm cùng nhóm tri thức (chỉ hủy theo tài liệu); kích hoạt bản mới khi cập nhật phiên bản chưa gộp trong một giao dịch.
Danh sách này thu hẹp dần khi các việc trong checklist chung hoàn thành; Claude Code cập nhật file này, Cowork chỉ lấy bản mới nhất.

### 6b. A1 đã làm (2026-12-11) — các dòng hạn chế ở trên nay đã sai

Nhánh `feat/a1-rag-core`. Mỗi cải tiến có cờ riêng trên tab Tham số nên 3.5.3 bật/tắt được từng cái một. **Chỉ sửa tài liệu trong repo; nội dung quyển do nhóm viết cập nhật.**

| Dòng hạn chế cũ | Trạng thái | Ticket | Bằng chứng / nơi cài đặt |
|---|---|---|---|
| "Chưa tạo bộ đoạn chia cố định…" | Đã xử lý từ trước | ngoài A1 | `CHUNK_STRATEGY` (`app/ingestion/chunker.py`), truy xuất lọc theo chiến lược |
| "Chưa ưu tiên theo khóa/ngành…" (vế đầu) | Đã xử lý từ trước | PR #117 | `AUDIENCE_PRIORITY_ENABLED`, `app/retrieval/audience.py` |
| "…chưa yêu cầu LLM nêu đối tượng áp dụng…" | Đã xử lý | 05 | `AUDIENCE_CONTEXT_ENABLED`, `app/generation/prompts.py` (`build_context_prompt`) |
| "…khuyến cáo đối chiếu văn bản gốc (QT4, QT5)" | Đã xử lý | 06 | `ADVISORY_ENABLED`, `app/generation/answer_control.py` (`ADVISORY`, `build_advisory`) |
| "Chưa từ chối câu đòi dữ liệu cá nhân (QT7)" | Đã xử lý | 03 | `app/guardrails/patterns.py` (nhóm `personal_data`/`transaction`), `app/guardrails/refusal.py` |
| "BM25 chưa tách từ tiếng Việt" | Đã xử lý | 07 | `BM25_SEGMENTATION_ENABLED`, `app/retrieval/tokenization.py`, cột `chunks.tokenized_text` |
| "…xếp hạng lại mặc định chưa dùng cross-encoder" | Đã xử lý | 08 | `RERANKER_PROVIDER=cross-encoder`, `app/core/config.py` |
| "Khi Dịch vụ LLM lỗi, hệ thống trả các đoạn liên quan thay vì chỉ báo lỗi" | Đã xử lý | 04 | nhánh extractive đã bỏ; `app/generation/llm.py` ném lỗi, route trả `answer_status=error` |
| "Chưa phân biệt bản scan" | Đã xử lý | 12, 15 | `SCAN_DETECTION_ENABLED`, `app/parsers/scanned.py` (30 ký tự/trang), OCR theo từng lượt parse |
| (chưa có dòng) Câu không đủ căn cứ đoán bừa phòng ban | Đã xử lý | 11 | `RETRIEVAL_MIN_GROUP_VECTOR_SCORE` = 0.36, `select_group_document_id` |
| "…tài liệu dài dễ chạm hạn mức của dịch vụ nhúng" | **Vẫn còn** | — | ngoài phạm vi A1 |
| "Một số trạng thái lưu trong bộ nhớ máy chủ…" | **Vẫn còn** | — | ngoài phạm vi A1 (ticket 15 không đổi) |
| "Nạp tài liệu mới chưa hủy câu trả lời đệm cùng nhóm…" | Đã xử lý từ trước | Đợt 1 của Ngọc | `app/cache/answer_cache.py`, `invalidate_cache_for_document_groups` |

Giá trị đã chốt để chép vào 3.2.5/3.6 (cùng bảng ở `.scratch/a1-loi-rag/spec.md`):

- Câu từ chối QT7: "Trợ lý không tra cứu điểm, lịch thi cá nhân hay công nợ, và không thực hiện đăng ký học phần, nộp đơn hay thanh toán. Bạn xem trên cổng thông tin đào tạo (QLDT) hoặc liên hệ Phòng Đào tạo / Phòng Công tác sinh viên / Phòng Tài chính kế toán."
- Câu khuyến cáo QT5: "Lưu ý: thông tin trên chỉ mang tính tham khảo và có thể thay đổi. Bạn hãy đối chiếu văn bản gốc trước khi thực hiện các thủ tục quan trọng."
- Từ điển viết tắt: 32 mục (7 mục cũ + 25 mục miền PTIT), **không** có `hp`, `tc` vì đa nghĩa trong kho thật.
- Số N của bản scan: **30 ký tự/trang**, trung bình trên 5 trang đầu.
- Ngưỡng chọn nhóm (QT2): **0.36**, luôn thấp hơn ngưỡng căn cứ (0.37 với `text-embedding-3-small`); đo trên `ptit_no_answer_56` + `ptit_d26_v2` với `qwen3-embedding:0.6b`.

## 7. Lời nhắn dán cho Cowork
> Tiếp tục quyển từ `documents/quyen/Quyen_do_an_lan1.docx` (Chương 1, 2 giữ nguyên). Đọc `documents/quyen/quyet-dinh-viet-quyen.md` và `documents/quyen/ke-hoach-chuong-3.md`, dùng skill `create-docs`. Viết Chương 3 theo đúng mục lục và Phần kết luận, **chỉ dùng dữ kiện trong `ke-hoach-chuong-3.md`**; chỗ thiếu ghi `[CHỜ: …]` in đậm. Chèn ảnh từ `documents/quyen/anh-chuong-3/`. Không đọc code. Lưu thành `documents/quyen/Quyen_do_an_lan2_nhap.docx`.

## 8. Lời hứa từ Chương 1 mà Chương 3 phải trả lời
- 1.3.3 hứa "lựa chọn cuối cùng giữa LangChain và lớp kết nối do nhóm tự viết được trình bày ở Chương 3" → 3.1.2 ghi: **dùng lớp kết nối do nhóm tự viết**, lý do: cần thử lại một tầng, hạn thời gian theo lượt và đổi mô hình trên trang quản trị. Không nói xấu LangChain.
- 1.3.3 hứa "mô hình nhúng và xếp hạng lại được chọn bằng so sánh trên tập điều chỉnh, kết quả ở Chương 3" → `[CHỜ: so sánh mô hình nhúng/xếp hạng lại]`.
- 1.2.2 b) và 1.3.4 viết BM25 chạy trên văn bản đã tách từ tiếng Việt — **hiện chưa đúng** (tách theo khoảng trắng). Chương 3 ghi đúng hiện trạng ở 3.2.4 và hạn chế; không sửa Chương 1 trong lượt này (user quyết định khi sửa theo góp ý thầy).
