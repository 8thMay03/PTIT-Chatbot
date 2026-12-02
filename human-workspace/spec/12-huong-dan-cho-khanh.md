# Hướng dẫn cho Khánh — nhánh `feat/schema-theo-quyen`: đổi gì, pull về chạy thế nào, cần làm thêm gì cho RAG

> Lập 2026-12-01 (Ngọc + Claude Code). Đọc từ trên xuống, làm theo mục 2 trước khi chạy bất cứ thứ gì.
> Chi tiết kỹ thuật từng giai đoạn: `human-workspace/spec/05-viec-can-bao-khanh.md`. Checklist chung còn lại: `07-checklist-chung.md`.

## 1. Tóm tắt thay đổi
Nhánh này đưa code về **đúng thiết kế Chương 2 của quyển** (CSDL mục 2.6, CN01–CN14, QT1–QT7) và làm lại toàn bộ giao diện.

| Phần | Đổi gì |
|---|---|
| **CSDL** | 5 migration `0010`–`0014`: đổi tên bảng/cột theo quyển (`datasets` → `knowledge_groups`, `chunks.text` → `content`…) nhưng **giữ tên thuộc tính Python** (`Dataset`, `Chunk.text`…); thêm 5 bảng `audiences`, `feedback`, `answer_cache`, `answer_cache_sources`, `suggested_questions`; CHECK/NOT NULL theo quyển; `documents.status` dùng `processing / needs_review / active / superseded / deleted` (bỏ `parsed`); `conversations.user_id` có FK tới `users` |
| **Đăng nhập (CN01)** | Sinh viên đăng nhập bằng **mã SV** (`POST /auth/student-login`) hoặc qua ứng dụng vỏ (`POST /auth/shell`, ký HMAC). Khóa/ngành suy từ mã SV: `B21DCCN567` → `D21` / `CN`. Chat **luôn bắt buộc đăng nhập** (đã bỏ biến `REQUIRE_LOGIN_FOR_CHAT` và chế độ ẩn danh). Đăng ký email cũ không dùng nữa |
| **API mới** (`app/api/routes_quyen.py`) | Nguồn trích dẫn `GET /sources/{chunk_id}`; câu hỏi phổ biến `/suggested-questions`; đánh giá `POST /messages/{id}/feedback`; admin xem phản hồi `/admin/feedback`; metadata tài liệu, xóa mềm, thay phiên bản `/documents/{id}/metadata|soft-delete|supersede`; phòng ban của nhóm `/knowledge-groups`; đệm `/admin/cache`, `/admin/cache/clear` |
| **Pipeline RAG** (Ngọc làm phần hợp đồng) | `RagChain` tách 2 pha `prepare_query` / `iter_answer_context`; mang `UserContext(cohort, major)` (chưa lọc); QT3 lọc tài liệu hết hiệu lực (`retrieval/validity.py`); kiểm soát câu trả lời `generation/answer_control.py` (QT1 thay câu không trích dẫn, QT2 phòng ban, CN04 câu hỏi liên quan); trả `answer_status`, `rewritten_query` |
| **Bộ nhớ đệm (CN13)** | `app/cache/answer_cache.py`: khóa = câu viết lại + khóa + ngành; chỉ ghi câu `answered` có nguồn; tự hủy khi tài liệu/nhóm đổi (QT6) |
| **6 cờ thực nghiệm (Bảng 2.25)** | `NORMALIZATION_ENABLED`, `FOLLOW_UP_REWRITE_ENABLED`, `RETRIEVAL_MODE`, `RERANKER_ENABLED`, `CACHE_ENABLED`, `CHUNK_STRATEGY` — sửa trên trang Cấu hình của admin, Khánh đọc qua `settings` |
| **LLM lỗi** (plan 11) | Không còn trả "đoạn liên quan nhất" khi LLM lỗi: lưu `answer_status = error`, client hiện thẻ lỗi + "Thử lại", không ghi đệm |
| **Nạp tài liệu** (plan 08) | Nhúng theo lô (`EMBEDDING_BATCH_SIZE`, `EMBEDDING_DOCUMENT_TIMEOUT_SECONDS`), chạy được với Ollama CPU; form tải lên chọn ngành từ danh sách, có tiến trình từng bước |
| **Frontend** | TypeScript, tách **2 app**: sinh viên `index.html` → `src/apps/chat/`, quản trị `admin.html` → `src/apps/admin/`; dùng chung `src/api`, `src/lib`, `src/components/{ui,common}`; Tailwind v4 + shadcn/ui + Sonner + Vaul + Motion, font Be Vietnam Pro. Toàn bộ là TypeScript (không còn `.js/.jsx`), có ESLint + knip |
| **Ứng dụng vỏ** | `shell/app` (Expo, WebView nhúng khung chat) + `shell/school-server` (máy chủ giả lập app trường, ký danh tính SV) |
| **Script** | `scripts/create_student.py`, `scripts/seed_suggested_questions.py`, `scripts/cleanup_legacy_users.py` |

## 2. Pull về và chạy
### 2.1 Trước khi pull: sao lưu CSDL
Migration `0014` **xóa hội thoại ẩn danh** và hội thoại của tài khoản không còn tồn tại. Kho tài liệu và đoạn không bị xóa, nhưng nên sao lưu:
```bash
docker compose exec postgres pg_dump -U ptit_user ptit_chatbot > backup-truoc-0010.sql
```

### 2.2 `.env`
So với `.env.example` và thêm các biến mới nếu thiếu (giá trị mẫu có sẵn trong file đó).

### 2.3 Chạy
```bash
PTIT_AUTO_INGEST=false docker compose up -d --build
docker compose exec frontend npm install      # gói FE mới (tailwind, shadcn, motion…) vào volume node_modules
docker compose logs backend --tail 30         # entrypoint tự chạy alembic upgrade head → phải thấy 0014
```
- Chạy tay ngoài Docker: `cd backend; alembic upgrade head` trước mọi script (ingest, eval).
- Địa chỉ: sinh viên http://localhost:5173 · quản trị http://localhost:5173/admin · API http://localhost:8000/api/health.

### 2.4 Tạo dữ liệu ban đầu
```bash
docker compose exec backend python -m scripts.create_student B24DCCN001 "Sinh vien Test" --password 12341234
docker compose exec backend python -m scripts.seed_suggested_questions tests/fixtures/ptit_faq.json --limit 12
docker compose exec backend python -m scripts.cleanup_legacy_users          # chỉ đếm; thêm --yes để xóa tài khoản email cũ
```
Tài liệu thử nhỏ: `data/test/so-tay-thu-nghiem-v1.docx` (và `v2.docx` để thử thay phiên bản: học phí 650.000 → 700.000).

## 3. Dùng phần mềm
### Sinh viên (http://localhost:5173)
1. Đăng nhập mã SV + mật khẩu (hoặc mở qua ứng dụng vỏ — tự đăng nhập).
2. Màn hội thoại mới: các ô câu hỏi phổ biến (bento) → bấm để hỏi, hoặc gõ câu hỏi.
3. Câu trả lời chạy dần, có số trích dẫn `[n]`; bấm số → panel/ngăn kéo nguồn (tên văn bản, Điều, Khoản, ngày ban hành) → "Xem cả Điều" / "Tệp gốc".
4. Dưới câu trả lời: "Áp dụng cho" (khóa/ngành), 👍/👎 (👎 mở ô góp ý), câu hỏi gợi ý "Hỏi tiếp".
5. Lịch sử bên trái (điện thoại: nút menu), đổi tên / xóa có "Hoàn tác".

### Quản trị (http://localhost:5173/admin)
1. **Tài liệu tri thức**: danh sách theo trạng thái, lọc nhóm.
2. **Tải lên**: chọn tệp PDF/DOCX, điền thông tin (nhóm, nguồn, ngày ban hành/hết hạn, chính thức, bản scan) và đối tượng (khóa, ngành) → hệ thống trích xuất → **Kiểm tra** (sửa Markdown nếu cần) → xác nhận → chia đoạn + nhúng → `active`.
   - **Bộ trích xuất:** mặc định Docling (chạy trên máy chủ, miễn phí). Muốn nạp dữ liệu demo bằng LlamaParse (bảng, bản scan ra Markdown gọn hơn): đặt `LLAMAPARSE_ENABLED=true` + `LLAMA_CLOUD_API_KEY` (cloud.llamaindex.ai) trong `.env`, chạy `PTIT_AUTO_INGEST=false docker compose up -d backend`; form Tải lên hiện ô **Bộ trích xuất** để chọn LlamaParse cho từng tệp (mức phí theo `LLAMAPARSE_TIER`, mặc định `cost_effective` = 3 credit/trang). Chưa bật thì ô này ẩn và mọi tệp đi Docling.
3. **Chi tiết tài liệu**: thông tin, đoạn theo Điều/Khoản hoặc chia cố định, sửa thông tin, xóa mềm, cập nhật phiên bản.
4. **Phản hồi**: các đánh giá của sinh viên, mở tài liệu nguồn.
5. **Cấu hình thực nghiệm**: bật/tắt 6 cờ Bảng 2.25, chọn mô hình. Xóa đệm: tắt rồi bật lại "Bộ nhớ đệm" (hoặc `POST /api/admin/cache/clear`).

### Ứng dụng vỏ (tùy chọn)
`node shell/school-server/server.mjs` (đọc `SHELL_SHARED_SECRET`, cổng `SCHOOL_SERVER_PORT`) rồi `cd shell/app; npm install; npx expo start`.

## 4. Thay đổi chạm vào lõi RAG (Khánh cần biết)
- **Tên trong CSDL đổi, tên Python giữ nguyên** — code RAG cũ không phải sửa tên (bảng ở `05` mục 2). Ràng buộc duy nhất của `chunks` là (`document_id`, `chunk_strategy`, `chunk_index`).
- `init_db()` **không còn `create_all`**: CSDL chưa migrate sẽ lỗi thiếu cột → luôn `alembic upgrade head` trước. Chỉ Ngọc tạo migration; cần cột/bảng thì báo Ngọc.
- `RagChain`: `prepare_query(question, history, budget, user_context)` → `iter_answer_context(prepared, top_k, dataset_ids, budget)`; `result` có `answer_status` (`None` / `no_context` / `out_of_scope` / `injection`) và `rewritten_query`. Hàm cũ `answer`, `retrieve_context` vẫn chạy.
- `answer_control.classify_answer`: câu trả lời **không có `[n]` hợp lệ bị thay** bằng câu "không đủ căn cứ" (QT1) — khác hành vi RAG-22 cũ.
- `llm.py`: LLM đã cấu hình mà lỗi → raise (`LLMStreamError` khi stream), **không còn câu dự phòng**. Chỉ khi chưa cấu hình LLM mới trả đoạn trích (đã bỏ ký hiệu Markdown). Script eval nào trước đây coi câu dự phòng là câu trả lời thì giờ nhận lỗi.
- QT3 đã có (`retrieval/validity.py`): bỏ tài liệu `superseded`/`deleted`/quá hạn ở cả vector và BM25. Đổi status tài liệu ngoài API → gọi `invalidate_bm25_cache()`.
- Nguồn trích dẫn có thêm `chunk_id`, `document_id`, `excerpt`, `is_official`, `audiences`. `locator` đổi dạng: "Điều 2. Thẻ sinh viên (Khoản 1, 2)" (trước là "… — Khoản 1, 2"); script eval nào so chuỗi `locator` cần cập nhật.
- **Chưa đo lại** `eval_retrieval` / `eval_confidence` sau các thay đổi trên — Khánh chạy trên kho của mình, so baseline trước khi merge.

## 5. Khánh cần bổ sung cho RAG
Thứ tự ưu tiên theo việc chặn Chương 3 (nguồn: `07-checklist-chung.md` mục A, B; `05` mục 3–5).

### Ưu tiên 1 — chặn đo thực nghiệm
1. **Bộ đoạn chia cố định** (hiện cờ `CHUNK_STRATEGY` trên trang Cấu hình **chưa có tác dụng**: mọi đoạn đều là `legal`, truy xuất không lọc theo cờ) cho mọi tài liệu (`chunk_strategy = fixed`, song song `legal`) và truy xuất lọc theo `CHUNK_STRATEGY` — cần cho bảng so sánh RAG cơ bản ↔ cải tiến (3.5.3).
2. **Gắn cho từng đoạn**: `start_offset`/`end_offset` (vị trí trong `extracted_text`, thỏa `start >= 0`, `end > start`), `section_path`, `academic_year`, `expiry_date` — cần cho Recall@k theo span.
3. **Chốt bộ mô hình đo** (qwen3-embedding hay gemini-embedding) và đo lại trên đúng CSDL hệ thống đang chạy; xác nhận lượt Ragas 27/11 đo trên chỉ mục nào.
4. **Chỉ số Bảng 7**: Recall@k, Precision@k, MRR theo nhãn văn bản gốc; tỷ lệ đúng / từ chối đúng; ma trận cấu hình bật từng cờ.

### Ưu tiên 2 — quy tắc nghiệp vụ còn thiếu
5. **QT4**: ưu tiên đoạn đúng khóa/ngành qua bảng `audiences` (dòng `chunk_id` rỗng = cả tài liệu; `cohort`/`major` rỗng = mọi khóa/ngành; ngành lưu **mã 2 chữ** như `CN`, `AT`); prompt nêu đối tượng áp dụng. `UserContext` đã được truyền vào `Retriever`.
6. **QT7**: từ chối câu đòi dữ liệu cá nhân/giao dịch (ca "điểm môn CSDL của em" đang trả lời sai).
7. **QT5**: ngữ cảnh gửi LLM kèm tên văn bản, ngày ban hành, năm học; khuyến cáo đối chiếu văn bản gốc.
8. **QT2 hai ngưỡng** (đủ căn cứ / chọn nhóm phòng ban); hiệu chỉnh `confidence gate` cho mô hình nhúng đang dùng (ngưỡng hiện tại chỉnh cho OpenAI, chưa chỉnh cho qwen3).

### Ưu tiên 3 — cải tiến truy xuất
9. **BM25 tách từ tiếng Việt** (pyvi/underthesea — quyết định D5), ghi vào `chunks.tokenized_text`. Chương 1 đã viết là có.
10. Cross-encoder làm mặc định + đo thời gian tăng thêm; ưu tiên nguồn `is_official`; mở rộng từ điển viết tắt (hiện 7 mục).
11. Nhận diện bản scan (gán `is_scanned`), OCR theo từng tệp.

### Cần Khánh trả lời
- `05` mục 5.1: giữ parent-child (`chunks.metadata`) hay bỏ cho khớp quyển?
- Phòng ban + liên hệ thật của 6 nhóm tri thức, nhóm nào mặc định (nhập trên admin hoặc `PATCH /knowledge-groups/{id}`).
- Sổ tay sinh viên (nhiều chủ đề): nạp nguyên cuốn vào một nhóm hay tách theo chương.
- Danh mục mã ngành chuẩn của PTIT (hiện tạm `CN` = Công nghệ thông tin, `AT` = An toàn thông tin trong `frontend/src/lib/majors.ts`).

## 6. Lỗi hay gặp
| Hiện tượng | Nguyên nhân / cách sửa |
|---|---|
| Thiếu cột / bảng khi chạy script | Chưa `alembic upgrade head` |
| Chat trả 401 sau khi khởi động lại backend | `USER_SESSION_SECRET` trống → đặt giá trị, đăng nhập lại |
| Trang trắng / lỗi import ở frontend | `docker compose exec frontend npm install` rồi tải lại trang |
| Hỏi lại vẫn ra câu cũ | Câu lấy từ đệm → xóa đệm trên trang Cấu hình |
