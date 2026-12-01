# Kế hoạch Frontend (GĐ4) — đã duyệt 2026-11-26

> Plan này user đã duyệt. Phiên sau làm theo đúng thứ tự, không cần hỏi lại plan; chỉ hỏi khi
> cần quyền (`npm install`, tạo project Expo, chạy script xóa dữ liệu) hoặc việc nằm ngoài plan.
> Đánh dấu ✅ vào bảng "Tiến độ" cuối file sau mỗi bước (file này agent được tự cập nhật).

## Quyết định đã chốt
1. **Bám thiết kế**: 29 màn ở `documents/chuong-2/ui/*.dc.html` (bản sao canvas
   https://claude.ai/artifact/BDtKPaf5qQXMiT12AQcaum, bản "Bám quyển Chương 2"); bản đồ màn ↔ tên ở
   `documents/chuong-2/ui/canvas.json` (mục `boards`, cột `title` có nguồn UC/CN/QT). Trước khi code
   một màn: mở đúng file `.dc.html`, liệt kê phần tử + nguồn; phần tử không có trong file thì không làm.
   Bỏ qua các bảng phong cách cũ (Main, ai-native, glass, dark, compact, y2k, recommended, fonts).
2. **Màu là biến CSS**: dùng hệ token 2 tầng có sẵn `frontend/src/styles/tokens.css`
   (primitive → semantic; component chỉ dùng semantic). Thêm bảng màu Calm vào tầng primitive, trỏ
   semantic sang màu Calm, thêm semantic mới cho thẻ bento (`--tile-rose`…). Giá trị màu lấy từ
   `documents/chuong-2/ui/calm-tokens.css` (đã tách từ canvas). **Không tạo hệ token song song,
   không ghi đè tokens.css** — sửa bằng Edit.
3. Font **Plus Jakarta Sans** (`@fontsource/plus-jakarta-sans`, cần user cho `npm install`).
4. **Hai app, hai router ở FE**: `index.html` → `src/chat/` (sinh viên, `/chat`, nhúng `?embed=1`,
   mobile-first + web 1440); `admin.html` → `src/admin/` (`/admin/*`, chỉ web). Vite dev + nginx
   (`frontend/nginx/`) trả đúng html theo đường dẫn. **BE không tách đường dẫn API.**
5. **TypeScript** cho file mới/viết lại (`tsconfig` `allowJs`), file giữ nguyên để JS.
6. Màn admin ngoài quyển (thử truy xuất, ngưỡng gate, kho mô hình chi tiết): **gỡ khỏi menu, giữ
   code + API** (Khánh dùng khi đo).
7. **Nhúng app** = URL `/chat?embed=1` mở trong WebView (không iframe/script). Ứng dụng vỏ có
   **máy chủ giả lập "app trường"** giữ `SHELL_SHARED_SECRET` và ký; token chuyển vào trang chat qua
   `postMessage`/`injectJavaScript`, không đặt trên URL.
8. Không commit, không tạo branch. Ưu tiên khi quota ít: FE0 → FE1 → FE2 trước.

## Hợp đồng API (BE đã xong — chi tiết `human-workspace/spec/05-viec-can-bao-khanh.md` mục 7)
- Đăng nhập SV: `POST /api/auth/student-login {student_code,password}`; `POST /api/auth/shell
  {student_code,full_name,timestamp,signature}`; `GET /api/auth/me` (có `student_code`, `cohort`,
  `major`, `role`); `POST /api/auth/logout`. Chat bắt buộc đăng nhập (401 nếu chưa).
- Admin: `POST /api/admin/login`, `GET /api/admin/session` (cookie `ptit_admin`).
- Chat: `POST /api/chat/stream` (NDJSON): `start` → `step` (guardrail, query_rewrite, multi_query,
  retrieve, rerank, generate, cache) → `delta`/`reasoning` → [`replace` {content, answer_status}] →
  [`related` {questions}] → `done` {answer, sources, answer_status, related_questions, from_cache} |
  `error`. `answer_status`: answered | out_of_scope | injection | no_context | error.
- Nguồn (`sources[]`): citation_id, chunk_id, document_id, document_title, issued_date, excerpt,
  source_name, section_path, article, clauses, points, locator. Đoạn gốc: `GET /api/sources/{chunk_id}`
  (có status → S6b "đã bị thay thế").
- Lịch sử: `GET/PATCH/DELETE /api/conversations[/{id}]`. Đánh giá: `POST /api/messages/{id}/feedback
  {rating: helpful|not_helpful, comment}`. Gợi ý: `GET /api/suggested-questions`,
  `POST /api/suggested-questions/{id}/ask`.
- Admin tài liệu: có sẵn `/api/documents*`, `/api/parse-jobs*`, `/api/datasets*`; mới:
  `GET/PATCH /api/documents/{id}/metadata`, `POST /api/documents/{id}/soft-delete`,
  `POST /api/documents/{id}/supersede {new_document_id}`; duyệt scan = `POST /api/documents/{id}/chunk`
  khi status `needs_review`. Phản hồi: `GET /api/admin/feedback`. Nhóm: `GET/PATCH /api/knowledge-groups`.
  Cấu hình: `GET/PUT /api/config` (mục `experiment` 6 cờ). Cache: `GET /api/admin/cache`,
  `POST /api/admin/cache/clear`. Gợi ý: `/api/admin/suggested-questions`.

## Các bước
| Bước | Việc | Kiểm |
|---|---|---|
| FE0 Nền | TS + `typecheck`; 2 entry Vite + nginx; token Calm vào `tokens.css`; font | `tsc --noEmit`, `npm run build`, mở được 2 app |
| FE1 API | `src/api/*.ts` có kiểu, parser stream đủ event mới | vitest |
| FE2 Sinh viên | S1a App vỏ · S1b WebView nhận danh tính · S1c khung chat nhúng · S1d đăng nhập mã SV (web) · S2 câu hỏi phổ biến (`bento-home`) · S3a đang tải · S3b hiển thị dần · S4 trả lời xong: nguồn, câu hỏi liên quan, đánh giá (`bento-chat`) · S4b hỏi nối tiếp · S5 danh sách nguồn · S6 đoạn gốc · S6b nguồn đã bị thay · S7 từ chối/không đủ căn cứ · S8 lỗi · S9 không hữu ích + góp ý · S9b đã đánh giá · S10 lịch sử (mở, đổi tên, xóa) · W1/W2 web 1440 (3 cột, nguồn mở bên phải) | vitest; trình duyệt 390px + 1440px đối chiếu từng `.dc.html` |
| FE3 Admin | A1 đăng nhập · A2 danh sách tài liệu · A3 tải lên/xử lý · A3b lỗi định dạng/trích xuất · A4 kiểm tra bản scan · A5 các đoạn đã chia · A5b xóa mềm · A6 cập nhật phiên bản · A7 phản hồi · A8 cấu hình thực nghiệm + mô hình | vitest; trình duyệt A1→A8 |
| FE4 App vỏ | `shell/app` (Expo + react-native-webview) + `shell/school-server` (ký HMAC) | Expo; chữ ký giả bị từ chối |
| FE5 Dọn BE | Bỏ đăng ký/đăng nhập email, ẩn danh, `/register`; `cleanup_legacy_users --yes` (**hỏi user trước**); migration `0014` FK `conversations.user_id → users` | pytest, upgrade/downgrade bản copy DB |
| FE6 E2E | Docker: nạp tài liệu → SV hỏi → trúng cache → đánh giá → admin thay phiên bản → hủy cache → xem phản hồi | tsc, vitest, build, pytest, trình duyệt |

## Lưu ý kỹ thuật
- Test BE: `docker compose run --rm --no-deps -T -v "$(pwd -W)/backend/tests:/app/backend/tests" -v "$(pwd -W)/.env.example:/app/.env.example:ro" --entrypoint sh backend -c 'pip install -q pytest pytest-asyncio >/dev/null 2>&1; cd /app/backend && python -m pytest -q -p no:cacheprovider'` (mốc: 1738 passed, 24 skipped).
- Test FE: `docker compose exec -T frontend sh -c 'npx vitest run'` (mốc: 422 passed; 2 fail có sẵn ở `scripts/nginx-csp.test.mjs` do `index.html` CRLF trên Windows — không phải lỗi mới).
- Chạy app: `PTIT_AUTO_INGEST=false docker compose up -d`; clone DB để test migration phải `docker compose stop backend` trước.
- Ngành trong mã SV lưu theo mã 2 chữ (`B21DCCN567` → khóa `D21`, ngành `CN`); canvas ghi "D24 · CNTT" chỉ là hiển thị.

## Tiến độ
| Bước | Trạng thái |
|---|---|
| FE0 | ✅ 2026-11-27: TS (`tsconfig.json`, `npm run typecheck`), `admin.html` + entry Vite + nginx `/admin`, token Calm trong `tokens.css`, font Plus Jakarta Sans, `src/ui/calm.css` |
| FE1 | ✅ `src/api/types.ts`, `http.ts`, `student.ts`, `adminApi.ts`; parser NDJSON có test (`student.test.ts`). BE bổ sung: `message_id` ở `done`, lịch sử có `answer_status`/`rating`, `group_name`, metadata ở danh sách tài liệu, `strategy_counts`, `experiment` ở `/config` (+ xóa đệm khi đổi), nguồn của phản hồi, `/sources/{id}/file` |
| FE2 | ✅ `src/chat/` S1b–S10, W1, W2; kiểm trên trình duyệt 390/1440 với tài liệu thật |
| FE3 | ✅ `src/admin/` A1–A8; nạp tài liệu thật qua A3, thay phiên bản qua A6 |
| FE4 | ✅ `shell/app` (Expo, tsc + bundle Android), `shell/school-server` (ký HMAC; `check.mjs`: thật 200, giả/sửa tên/hết hạn 401) |
| FE5 | 🟡 Xong: `cleanup_legacy_users --yes` (backup trước), `0014` FK `conversations.user_id → users`, owner key = `users.id`. Chưa: gỡ route đăng ký/đăng nhập email + mã phiên ẩn danh (39 chỗ test dùng `/auth/register`) |
| FE6 | ✅ Upload → hỏi → trúng đệm (484 ms) → đánh giá → thay phiên bản (bản cũ "đã bị thay thế", đệm 1 → 0) → A7 thấy phản hồi. pytest 1741 passed/24 skipped; vitest 426 passed; tsc, build sạch |
