# Plan 08 — Sửa UI nạp tài liệu (A3, A4) + gỡ chặn nhúng trên Ollama

> **Trạng thái: Đã duyệt** (user, 2026-12-01: "duyệt plan 08"). Antigravity code theo đúng các bước dưới đây.
> Lập 2026-12-01 (Claude Code). Nhánh `feat/schema-theo-quyen`, chưa commit.
> Không đổi CSDL, không đổi API, không đổi quyển. Luồng nạp chạy nền (`processing → active`, UC07/2.5.4) để plan sau.

## Mục tiêu
Admin nạp được một tài liệu từ đầu đến cuối và luôn biết chuyện gì đang xảy ra:
1. Nhúng bằng Ollama trên CPU không còn timeout.
2. Đối tượng áp dụng chọn từ danh sách (không gõ mã); ô Nguồn có hướng dẫn và danh sách chọn.
3. Chia đoạn/nhúng lỗi thì UI báo rõ, có nút thử lại; đang chạy thì có trạng thái rõ ràng.

## Hiện trạng (đã kiểm 2026-12-01)
- `backend/app/embeddings/api_clients.py:56-61`: lô 64 đoạn, timeout 60 s, 4 lần, viết cứng. Ollama CPU → `timeout sau 4 lần` → `POST /documents/{id}/chunk` 503.
- `frontend/src/admin/ingest.tsx:124-209` `AudiencePicker`: khóa = 5 khóa gần nhất + "+ chọn" ra ô gõ; ngành = "Tất cả ngành" + "+ chọn" ra ô gõ mã tự do. Gõ sai mã (vd `CNTT` thay vì `CN`) → không khớp `users.major` (suy từ mã SV, `app/core/student_identity.py:20-28`: `B21DCCN567` → `D21`, `CN`) → QT4 và khóa đệm sai im lặng. Khóa không có lựa chọn "Tất cả khóa" (rỗng = tất cả nhưng không hiển thị).
- `frontend/src/admin/pages/UploadPage.tsx:192-195`: "Nguồn" là ô nhập trống, không giải thích.
- `ingest.tsx:57-61` `ingestDocument`: bước 2, 3, 4 cùng đánh "done" sau một lời gọi `chunk`; bước "tạo vector" không bao giờ ở trạng thái chạy. `chunk` lỗi → `UploadPage.tsx:95-97` chỉ đặt `error` ở cuối form, bước 2 **quay mãi**, không có nút thử lại; tài liệu nằm lại "Chờ kiểm tra" (chính là ca sổ tay D21).
- `frontend/src/admin/pages/ReviewPage.tsx:29-64`: bấm "Xác nhận nội dung" chỉ làm mờ nút (request tới 600 s), lỗi là một dòng nhỏ đầu trang.

## Quyết định đã chốt (user, 2026-12-01)
1. Ngành và khóa là **ô chọn**: hiển thị tên, gửi mã, CSDL chỉ lưu mã (`audiences.major`, `audiences.cohort` như cũ).
2. Không thêm bảng, không thêm API.
3. Danh mục ngành là hằng số trong FE; BE chỉ kiểm định dạng mã.

## Các bước

### B1. Lô và timeout nhúng đọc từ `.env` (BE)
- `app/core/config.py`: thêm `embedding_batch_size: int | None` (`EMBEDDING_BATCH_SIZE`, trống = mặc định theo provider) và `embedding_document_timeout_seconds: float = 60.0` (`EMBEDDING_DOCUMENT_TIMEOUT_SECONDS`).
- `app/embeddings/api_clients.py`: `size = settings.embedding_batch_size or BATCH_SIZES[provider]`; timeout tài liệu lấy từ setting. Giữ nguyên `QUERY_TIMEOUT_SECONDS` (câu hỏi) và mặc định cũ cho mọi provider.
- `.env.example` (mục Embedding): thêm 2 biến + một dòng ví dụ cho Ollama CPU: `EMBEDDING_BATCH_SIZE=8`, `EMBEDDING_DOCUMENT_TIMEOUT_SECONDS=180`.
- Test: `tests/test_embedding_api_clients.py` thêm ca lô tùy chỉnh và timeout tùy chỉnh; ca cũ phải qua nguyên.

### B2. Danh mục ngành (FE)
- Tạo `frontend/src/admin/majors.ts`: `export const MAJORS: { code: string; name: string }[]` và `majorName(code)` (mã lạ → trả chính mã, để tài liệu cũ vẫn hiển thị).
- **Danh sách lấy ở mục "Danh mục ngành" cuối file này. Chưa có danh sách thì dừng B2–B3, ghi vào "Câu hỏi cho Claude Code".** Không tự đoán mã ngành.

### B3. `AudiencePicker` dạng chọn (FE)
File `frontend/src/admin/ingest.tsx`:
- **Khóa:** pill "Tất cả khóa" (bật khi danh sách rỗng) + pill các khóa từ `recentCohorts()` mở rộng thành **6 khóa** (năm nay − 5 … năm nay, để có D21 năm 2026) + các khóa đã lưu của tài liệu. Bỏ "+ chọn" và ô gõ.
- **Ngành:** pill "Tất cả ngành" + một `<select>` "Thêm ngành…" liệt kê `MAJORS` chưa chọn (hiển thị `Tên (MÃ)`), chọn xong thêm pill `Tên ngành ×` để bỏ. Bỏ ô gõ mã.
- Pill ngành đã chọn hiển thị `majorName(code)`. Dạng `compact` (màn sửa metadata) dùng cùng cách chọn.
- Xóa state `adding`/`draft` và hàm `commit` không còn dùng.
- `toAudienceItems`/`fromAudienceItems`/`sameAudience` giữ nguyên (dữ liệu gửi đi không đổi).

### B4. Ô "Nguồn" (FE)
File `UploadPage.tsx` (dòng 192-195) và `DocumentPage.tsx` (dòng 267) — tách thành một component dùng chung trong `ingest.tsx`:
- Nhãn "Nguồn ban hành", dòng phụ "Đơn vị ban hành hoặc nơi lấy văn bản".
- `<select>`: các giá trị `department` khác rỗng, không trùng, của nhóm tri thức (`useGroups()`, `KnowledgeGroup.department`), mặc định chọn phòng ban của nhóm đang chọn nếu có; thêm "Khác…" → hiện ô nhập (tối đa 255).
- Gửi đi vẫn là chuỗi `source` như cũ.

### B5. Tiến trình A3 đúng thực tế (FE)
File `ingest.tsx` (`ingestDocument`) và `UploadPage.tsx`:
- Bước 2 (chia đoạn) và 3 (nhúng) là **một** lời gọi: đặt cả hai "running" khi gọi, "done" khi xong; lỗi thì cả hai "failed". Không đánh "done" cho bước chưa chạy.
- Lỗi ở `chunk` (sau khi đã trích xuất): ném lỗi kèm `stage: "index"` và `documentId`. `UploadPage` hiện khung đỏ trong panel tiến trình (giống khung lỗi trích xuất) gồm: thông điệp từ BE **nguyên văn**, rồi câu chung "Tài liệu đã được lưu ở trạng thái Chờ kiểm tra. Có thể thử lại sau khi khắc phục." — **không** đoán nguyên nhân (503 gồm cả quá tải, timeout, sai số chiều, thiếu key; sửa 2026-12-01, xem B7); nút **Thử lại lập chỉ mục** (gọi lại `documentsApi.chunk(id)` rồi chuyển sang trang tài liệu) và **Xóa tài liệu**.
- Không còn spinner quay mãi khi đã có lỗi.

### B6. Màn kiểm tra A4 (FE)
File `ReviewPage.tsx`:
- Khi đang chạy: nút đổi thành spinner + "Đang chia đoạn và lập chỉ mục…", dưới tiêu đề hiện banner "Có thể mất vài phút với tài liệu dài. Đừng đóng trang." Khóa ô sửa nội dung.
- Lỗi: banner đỏ (`banner t-red`, như A3) ngay dưới tiêu đề, thông điệp BE nguyên văn + câu chung như B5 (không đoán nguyên nhân), nút xác nhận đổi chữ thành "Thử lại".
- Thành công: giữ hành vi cũ (chuyển sang trang tài liệu).

### B7. Sửa thông điệp lỗi + hiển thị tên ngành (bổ sung 2026-12-01, user đã đồng ý)
- **Lý do:** plan cũ bảo gắn "Dịch vụ nhúng quá tải hoặc hết thời gian chờ" cho mọi 503; thực tế gặp 503 do sai số chiều (`Mô hình nhúng trả vector 1024 chiều nhưng VECTOR_DIM=1536`) → thông điệp sai nguyên nhân. Lỗi do plan, không phải do code.
- `UploadPage.tsx`, `ReviewPage.tsx` (và hàm dùng chung nếu đã tách trong `ingest.tsx`): bỏ câu "Dịch vụ nhúng quá tải hoặc hết thời gian chờ."; hiện thông điệp BE nguyên văn + "Tài liệu đã được lưu ở trạng thái Chờ kiểm tra. Có thể thử lại sau khi khắc phục." Bỏ nhánh riêng cho 503 nếu chỉ còn dùng cho câu này.
- `frontend/src/admin/shared.tsx:43` (`audienceText`): `majors.map(majorName).join(", ")`.
- `frontend/src/admin/pages/FeedbackPage.tsx:88`: đổi `ngành ${current.major}` sang `majorName(current.major)` (chỉ hiển thị; dữ liệu giữ mã).
- Sửa test tương ứng (`UploadPage.test.tsx`, `ReviewPage.test.tsx`, test của `shared`/`FeedbackPage` nếu có).

## File sẽ sửa/tạo
| File | Bước |
|---|---|
| `backend/app/core/config.py` | B1 |
| `backend/app/embeddings/api_clients.py` | B1 |
| `backend/tests/test_embedding_api_clients.py` | B1 |
| `.env.example` | B1 |
| `frontend/src/admin/majors.ts` (mới) | B2 |
| `frontend/src/admin/ingest.tsx` | B3, B5 |
| `frontend/src/admin/pages/UploadPage.tsx` | B4, B5 |
| `frontend/src/admin/pages/ReviewPage.tsx` | B6 |
| `frontend/src/admin/pages/DocumentPage.tsx` (sửa metadata: ô Nguồn dòng 267, `AudiencePicker compact` dòng 279) | B3, B4 |
| `frontend/src/admin/shared.tsx`, `frontend/src/admin/pages/FeedbackPage.tsx` | B7 |
| Test FE liên quan (`*.test.tsx` cạnh file sửa, tạo mới nếu chưa có) | B3–B6 |

## Cách test
1. `cd backend; pytest tests/test_embedding_api_clients.py` rồi `pytest` toàn bộ (mốc 27/11: 1741 passed / 24 skipped).
2. `cd frontend; npx vitest run` (mốc 426 passed), `npm run typecheck`, `npm run build`.
3. Thủ công, `.env` có `EMBEDDING_BATCH_SIZE=8`, `EMBEDDING_DOCUMENT_TIMEOUT_SECONDS=180`, Ollama `qwen3-embedding:0.6b` (user đặt sẵn; agent không đọc `.env`):
   - A3 upload `data/test/so-tay-thu-nghiem-v1.docx`, khóa D24, chọn 1 ngành, nguồn chọn từ danh sách → bước chạy tuần tự → "Đang hiệu lực". Trang tài liệu hiện đúng khóa/ngành bằng tên.
   - Tắt Ollama rồi upload lại → khung đỏ ở bước lập chỉ mục, không spinner quay mãi; bật Ollama → "Thử lại lập chỉ mục" → "Đang hiệu lực".
   - A4 với sổ tay D21 (đang "Chờ kiểm tra") → xác nhận → thấy trạng thái đang chạy → "Đang hiệu lực" (hoặc banner lỗi rõ nếu thất bại).
   - Ảnh chụp: A3 lúc đang chạy, A3 lỗi, A4 đang chạy — lưu `documents/quyen/anh-chuong-3/` chỉ khi user yêu cầu.

## Tiêu chí xong
- Nạp được sổ tay thử nghiệm bằng Ollama CPU không timeout.
- Không còn ô gõ mã khóa/ngành; dữ liệu `audiences` gửi đi như cũ (mã).
- Mọi lỗi ở A3/A4 có thông điệp rõ + cách thử lại; không có spinner treo.
- pytest, vitest, typecheck, build sạch.

## Danh mục ngành (user/Khánh điền — mã = 2 chữ cuối trong khối chữ của mã SV, vd `B21DC`**`CN`**`567`)
> Tạm thời để test (user, 2026-12-01). Danh sách và mã chuẩn bổ sung sau — chỉ sửa `majors.ts`, không sửa chỗ khác.

| Mã | Tên ngành |
|---|---|
| CN | Công nghệ thông tin |
| AT | An toàn thông tin |

## Tiến độ
| Bước | Trạng thái |
|---|---|
| B1 | ✅ `config.py`, `api_clients.py`, `.env.example`, `test_embedding_api_clients.py` (41 passed) |
| B2 | ✅ `frontend/src/admin/majors.ts` (`MAJORS`, `majorName`, test trong `ingest.test.tsx`) |
| B3 | ✅ `ingest.tsx` (`recentCohorts` 6 khóa, `AudiencePicker` dạng chọn), `admin-app.css`; `ingest.test.tsx` + `DocumentPage.test.tsx` (xem câu hỏi về `shared.tsx:43`) |
| B4 | ✅ `ingest.tsx` (`SourceField`), `UploadPage.tsx`, `DocumentPage.tsx`; test trong `ingest.test.tsx`, `UploadPage.test.tsx`, `DocumentPage.test.tsx` |
| B5 | ✅ `ingest.tsx` (`ingestDocument` đồng bộ bước 2–3, lỗi `stage: "index"`), `UploadPage.tsx` (khung đỏ 503 + Thử lại lập chỉ mục + Xóa tài liệu); test trong `ingest.test.tsx`, `UploadPage.test.tsx` |
| B6 | ✅ `ReviewPage.tsx` (spinner + banner chờ + khóa textarea; banner đỏ 503 + nút Thử lại + giữ `content_hash` mới); `ReviewPage.test.tsx` |
| B7 | ✅ `ingest.tsx` (`formatIndexFailure`, bỏ `status`), `UploadPage.tsx`, `ReviewPage.tsx` (bỏ nhánh 503 đoán nguyên nhân, hiện thông điệp BE + câu chung), `shared.tsx` (`audienceText`), `FeedbackPage.tsx` (`majorName`); cập nhật `ingest.test.tsx`, `UploadPage.test.tsx`, `ReviewPage.test.tsx`, `DocumentPage.test.tsx` + thêm `FeedbackPage.test.tsx` (`vitest --maxWorkers=2`: 54 files / 440 passed, `typecheck` & `build` sạch) |

## Câu hỏi cho Claude Code
1. **Hiển thị tên ngành ở phần metadata đọc của `DocumentPage` (`shared.tsx:43`):**
   - **Vấn đề:** Mục Cách test (dòng 81) ghi *"Trang tài liệu hiện đúng khóa/ngành bằng tên"*, nhưng `frontend/src/admin/pages/DocumentPage.tsx:95` gọi `audienceText(meta.audiences, true)` trong `frontend/src/admin/shared.tsx:43` vẫn nối mã gốc (`majors.join(", ")` → hiện `"D24 · CN"`). `shared.tsx` không có trong bảng "File sẽ sửa/tạo" của plan nên chưa sửa. (Tương tự ở `frontend/src/admin/pages/FeedbackPage.tsx:88` đang hiện `ngành ${current.major}`.)
   - **Đề xuất:** Nếu chốt hiển thị bằng tên ở Trang tài liệu, cho phép sửa `shared.tsx:43` dùng `majors.map(majorName).join(", ")` (và xác nhận `FeedbackPage.tsx:88` giữ mã hay đổi sang `majorName`).
   - **Trả lời (Claude Code, 2026-12-01):** Đồng ý cả hai — hiển thị tên ở `shared.tsx:43` và `FeedbackPage.tsx:88`, dữ liệu vẫn là mã. Đã đưa vào **B7**.
