# Plan — Việc còn lại của Ngọc (B1, B2, B3, B4 trong `16-viec-con-lai.md`)

> **Trạng thái: ĐÃ DUYỆT 2026-12-11 (user).** Làm **Đợt 1** ngay; **Đợt 2 (1.7 xóa mềm) chưa làm** cho tới khi user báo Khánh đã đồng ý.
> **Câu trả lời đã chốt:** Q1 nonce lưu bộ nhớ · Q2 phương án B (dừng ngay, không lưu phần dở) · Q3 xóa mềm (Đợt 2) · Q4 tải lên xong tự trích xuất (chỉ sửa FE, Đợt 1) · Q5 không gỡ `/api/ingest`, không đưa lên giao diện · Q6 giữ nguyên backend suy luận · Q7 chỉ ghi chú hướng dẫn đo · Q8 không sửa `load_chat_stream.py` · Q9 không dọn hàm xóa trong `pipeline.py` · Q10 xóa nhóm vẫn xóa hẳn · Q11 không có "xóa vĩnh viễn". Quyết định kiến trúc: `agent-workspace/decisions/0001`–`0004`.
> Lập 2026-12-11 (Claude Code, vai BA), đối chiếu `dev @ 791ba48`. **Vòng 2 (2026-12-11):** sửa theo góp ý user, xem mục "Vòng 2" cuối file; chỗ khác nhau thì theo vòng 2.
> Người code: **Antigravity**. Chỉ code khi đầu file đổi thành "Đã duyệt" hoặc user nói rõ đã duyệt.
> Phạm vi: B1, B2, B3, B4 của `human-workspace/spec/16-viec-con-lai.md`. **Không** làm B5 (sửa chữ trong quyển), mục A, C (việc của Khánh).
> Hai mục "Chốt với Khánh" của B1 **không có bước code** trong plan này; xem mục "Câu hỏi cho user".
> Không commit, không tạo branch, không xóa file bằng lệnh shell (xóa code/test bằng công cụ sửa file). Comment trong code: mặc định không viết (rules.md rule 4).

## Mục tiêu
1. **B1 (bắt buộc, quyển đã viết hoặc đã hứa hội đồng):** backend khớp quyển ở 5 điểm: token ứng dụng vỏ 60 s + nonce dùng một lần (Q-9, 2.5.6); hủy đệm theo nhóm tri thức khi nạp mới/xóa (2.2.5, 2.5.4); kích hoạt phiên bản trong một giao dịch, bản mới trỏ bản cũ khi đang xử lý (2.5.5); chỉ lưu câu trả lời sau bước kiểm QT1 (2.2.5); gỡ đăng ký/đăng nhập email và phiên ẩn danh (CN01).
2. **B2 (làm và đưa vào quyển):** panel "Thử với câu hỏi" trong màn Cấu hình; nút Dừng khi đang hiển thị dần.
3. **B3 (làm thêm, không đưa vào quyển):** sao chép câu trả lời, chấm trạng thái `/health`, điền sẵn `?q=`, Ctrl+B, link "Tới nội dung chính", tìm kiếm + phân trang bảng tài liệu, tải nhiều tệp, sửa Markdown sau khi nạp, bảo trì toàn kho.
4. **B4 (bỏ hẳn):** xác nhận không còn code/endpoint/test/chuỗi sót của landing, đăng ký email, đăng nhập email chung, chat ẩn danh, chat trong trang quản trị, hộp thoại Cài đặt SV, panel suy luận; cập nhật `docs/so-sanh-giao-dien-refactor-vs-dev.md`.

## Quyết định đã chốt trong plan (BA đề xuất, user duyệt cùng plan)
| # | Quyết định | Lý do |
|---|---|---|
| D1 | Nonce lưu **trong bộ nhớ tiến trình** (dict nonce → hạn, tự dọn), không thêm bảng | Quyển 2.6 chốt 14 bảng; app chạy 1 worker (Dockerfile `uvicorn` không `--workers`), cùng cách với bộ chặn dò mật khẩu hiện có. Hệ quả ghi ở ADR nháp. **User chốt ở Q1.** |
| D2 | Kích hoạt phiên bản chạy **trong giao dịch chia đoạn** (`replace_document_chunks`): tài liệu có `supersedes_id` trỏ bản cũ đang `active` thì cùng giao dịch: tăng `cache_epoch` + hủy đệm của nhóm, bản mới `active`, bản cũ `superseded`. Gỡ endpoint `POST /documents/{id}/supersede` | Đúng 2.5.5 ("ba thao tác kích hoạt ... trong một giao dịch; lỗi thì hoàn tác và bản cũ vẫn hiệu lực"). Hiện tại bản mới `active` trước, gọi `supersede` sau ở request khác → có khoảng thời gian cả hai bản cùng hiệu lực. |
| D3 | Bản mới được tạo ngay lúc tải lên với `supersedes_id`, `version = cũ + 1`, `status = processing` (qua `POST /documents/store` thêm trường `supersedes_id`) | 2.5.5: "bản mới được lưu với số phiên bản tăng 1, trỏ tới bản cũ và ở trạng thái đang xử lý"; chỉ mục duy nhất `uq_documents_supersedes` có sẵn chặn hai bản thay cùng lúc (3b). |
| D4 | Hủy đệm khi nạp/kích hoạt/xóa/chuyển nhóm tài liệu = hủy **theo nhóm** (tăng epoch trước, xóa đệm sau). Sửa thông tin tài liệu (metadata) giữ hủy theo tài liệu như hiện tại | 2.2.5 gạch 3, 2.5.4 bước cuối, 2.6.1 ("tăng cache_epoch trước rồi mới xóa"). 3.2.7 chỉ nêu metadata ở mức tài liệu. |
| D5 | Client ngắt kết nối hoặc bấm Dừng: **không lưu phần câu trả lời dở dang**; lưu tin nhắn trợ lý rỗng kèm `metadata.interrupted = true`. LLM lỗi giữa chừng: lưu tin nhắn rỗng, `answer_status = error`, không lưu phần dở | 2.2.5 gạch 4. **User chốt ở Q2** (phương án khác: máy chủ sinh tiếp tới hết, kiểm QT1 rồi lưu). |
| D6 | Gỡ hẳn `/auth/register`, `/auth/login`, cookie `ptit_sid`, owner `anon:`; giữ `/auth/me`, `/auth/logout`, `/auth/student-login`, `/auth/shell`, `/admin/login|logout|session` | CN01 + 2.5.6: SV vào bằng mã SV hoặc ứng dụng vỏ; admin vào trang quản trị riêng. FE không còn gọi hai endpoint này (đã grep `frontend/src`). |
| D7 | Panel "Thử với câu hỏi" là **tab thứ tư** của màn Cấu hình (`/admin/config/test`), chỉ chạy cấu hình đã lưu, không có ngưỡng nháp | Quyển 3.3.2 gọi là "màn hình cấu hình thực nghiệm"; giữ đơn giản cho quyển. |
| D8 | "Bảo trì toàn kho" chỉ gồm **Chia lại đoạn toàn kho** (`POST /ingest/chunk`) và **Nhúng lại toàn kho** (`POST /embeddings/reembed`). **Không** đưa `POST /ingest` lên giao diện | `/ingest` gọi `replace_knowledge_base` (`repositories.py:382`): xóa mọi bản ghi `documents` rồi tạo lại từ tệp trên đĩa → mất tên văn bản, ngày ban hành, đối tượng áp dụng, chuỗi phiên bản, nguồn trích dẫn của hội thoại cũ. |
| D9 | Tệp của bản mới trùng tên tệp bản cũ trong cùng nhóm → lưu dưới tên `<tên>-v<N>.<đuôi>` | `store_upload` (`pipeline.py:269`) từ chối tên trùng trong nhóm; luồng phiên bản hiện tại (`ingestDocument` → `POST /documents`) với tệp trùng tên còn **ghi đè tại chỗ chính bản cũ** (`_save_parsed`, `pipeline.py:436-445`) rồi `supersede` báo 422 — lỗi có thật cần bỏ. |
| D10 (**vòng 2: đã chốt giữ**) | Dữ liệu `reasoning` (event `reasoning` của stream, `ChatRequest.reasoning_effort`, `LLM_REASONING_STREAM_ENABLED`) **giữ nguyên** ở backend trong plan này | Thuộc lớp LLM/tham số (PR #113 vừa đưa lên tab Tham số), FE đã bỏ qua event. **User chốt ở Q6.** |

## File sẽ sửa / tạo (tóm tắt; chi tiết trong từng bước)
**Backend:** `app/core/config.py`, `app/core/student_identity.py`, `app/core/auth.py`, `app/core/user_auth.py`, `app/api/routes.py`, `app/api/routes_quyen.py`, `app/api/schemas.py`, `app/cache/answer_cache.py`, `app/db/repositories.py`, `app/ingestion/pipeline.py`.
**Backend test:** `tests/conftest.py`, `test_quyen_api.py`, `test_user_auth.py`, `test_user_conversations.py`, `test_conversation_sessions.py`, `test_chat_db_lifecycle.py`, `test_chat_rate_limit.py`, `test_conversation_bulk_delete.py`, `test_admin_auth.py`, `test_document_repositories.py`, `test_dataset_repositories.py` (thêm ca), `test_configuration_doc.py` (chỉ chạy lại).
**Ứng dụng vỏ:** `shell/school-server/server.mjs`, `shell/school-server/check.mjs`, `shell/app/App.tsx` (kiểu `Identity`).
**Frontend:** `api/types.ts`, `api/student.ts`, `api/admin.ts`, `apps/chat/ChatRoot.tsx`, `apps/chat/hooks/useChat.ts`, `apps/chat/lib/chatTurns.ts`, `apps/chat/components/Composer.tsx`, `apps/chat/components/AnswerCard/AnswerCard.tsx`, `AnswerPostDone.tsx`, `apps/chat/pages/ChatPage.tsx`, `apps/admin/lib/nav.ts`, `apps/admin/lib/ingest.ts`, `apps/admin/pages/ConfigPage.tsx`, `apps/admin/components/VersionDialog.tsx`, `apps/admin/pages/ReviewPage.tsx`, `apps/admin/pages/DocumentsPage.tsx`, `apps/admin/components/DocumentsTable.tsx`, `apps/admin/pages/UploadPage.tsx`, `apps/admin/components/UploadDropzone.tsx`, `apps/admin/pages/DocumentPage.tsx`, `apps/admin/components/DocumentMarkdownPane.tsx`.
**Frontend tạo mới:** `apps/admin/pages/config/RetrievalTestTab.tsx` (+ test), `apps/chat/hooks/useServerHealth.ts` (+ test), `apps/admin/components/MaintenanceMenu.tsx` (+ test), `apps/chat/lib/clipboard.ts` (+ test). Trước khi tạo phải Glob đúng đường dẫn (learn.md 2026-11-26).
**Tài liệu:** `docs/configuration.md`, `README.md` (mục xác thực), `docs/so-sanh-giao-dien-refactor-vs-dev.md`.

---

## Phase 1 — B1 backend (bắt buộc)
Thứ tự khuyến nghị: 1.1 → 1.2 → 1.3 → 1.4 → 1.5. Mỗi bước tự chạy test riêng rồi điền Tiến độ.

### Bước 1.1 — Token ứng dụng vỏ hạn 60 s + nonce dùng một lần (Q-9, 2.5.6)
**Hiện trạng:** `config.py:317` `shell_token_max_age_seconds` mặc định 300; `student_identity.py:31-44` ký `mã|họ tên|thời điểm`, không nonce; `/auth/shell` ở `routes_quyen.py:134`. Bên ký là `shell/school-server/server.mjs` (`signIdentity`), ứng dụng vỏ `shell/app/App.tsx` lấy danh tính mới mỗi lần khung chat báo `ptit-chat-ready`.
**Làm:**
1. `config.py`: `shell_token_max_age_seconds` mặc định `60` (giữ `ge=30`). Cập nhật dòng `SHELL_TOKEN_MAX_AGE_SECONDS` ở `docs/configuration.md` (mặc định 60, ghi "kèm nonce dùng một lần").
2. `student_identity.py`:
   - `shell_signature(student_code, full_name, timestamp, nonce, secret)`: payload `MÃ|họ tên|timestamp|nonce`.
   - Thêm bộ nhớ nonce trong tiến trình (class nhỏ, có `threading.Lock`): `consume(nonce, expires_at) -> bool` trả False nếu nonce đã có và chưa hết hạn; mỗi lần gọi dọn nonce hết hạn. Hạn giữ nonce = `timestamp + max_age` (đủ phủ cửa sổ `abs(now - timestamp) <= max_age`). Có `reset()` cho test.
   - `verify_shell_identity(...)` thêm tham số `nonce`; thứ tự: có secret → còn hạn → chữ ký đúng (`compare_digest`) → **sau cùng** mới `consume(nonce)` (để chữ ký giả không đốt được nonce thật).
3. `routes_quyen.py`: `ShellIdentityRequest` thêm `nonce: str = Field(min_length=16, max_length=64, pattern=r"^[A-Za-z0-9_-]+$")`; truyền vào `verify_shell_identity`. Thông điệp 401 giữ nguyên ("không hợp lệ hoặc đã hết hạn"), không tách lý do.
4. `shell/school-server/server.mjs`: `signIdentity` sinh `nonce = randomUUID()` (từ `node:crypto`), ký `${code}|${name}|${timestamp}|${nonce}`, trả kèm `nonce`. `check.mjs`: thêm ca `replay` (gửi lại đúng `identity` đã dùng ở ca `real`) kỳ vọng 401; ca `expired` lùi 3600 s vẫn 401.
5. `shell/app/App.tsx`: interface `Identity` thêm `nonce: string`. FE: `api/types.ts` `ShellIdentity` thêm `nonce`; `ChatRoot.tsx` `isShellIdentity` kiểm thêm `typeof item.nonce === "string"`.
**Test:**
- `test_quyen_api.py::test_shell_login_creates_student_from_signed_identity` sửa theo chữ ký mới; thêm `test_shell_identity_nonce_cannot_be_replayed` (lần 2 cùng body → 401), `test_shell_identity_older_than_60s_is_rejected` (timestamp −61 → 401), `test_forged_signature_does_not_burn_nonce` (gửi chữ ký sai với nonce N → 401, sau đó chữ ký đúng với N → 200). Reset bộ nhớ nonce trong fixture (giống `auth.reset_login_attempts`).
- `cd backend; pytest tests/test_quyen_api.py -k shell`.
- Thủ công (nếu máy có node + backend chạy): `node shell/school-server/server.mjs` rồi `node shell/school-server/check.mjs` → `{"real":200,"forgedSignature":401,"changedName":401,"expired":401,"replay":401}`.

### Bước 1.2 — Hủy đệm theo nhóm tri thức khi nạp mới / kích hoạt / xóa / chuyển nhóm (2.2.5, 2.5.4, 2.6.1)

> **Vòng 2:** giữ ý, điểm móc chỉ ở `db/repositories.py` + `cache/answer_cache.py`, không sửa `pipeline.py` — xem V2.3 mục 1.2. Đợt 1.

**Hiện trạng:** `answer_cache.invalidate_documents` (`answer_cache.py:131`) chỉ xóa đệm có nguồn thuộc chính tài liệu đó rồi tăng epoch; `invalidate_groups` (`:145`) chỉ gọi khi bật/tắt nhóm (`repositories.py:150-160`). Nạp tài liệu **mới** gọi `invalidate_cache_for_documents([id mới])` trong `replace_document_chunks` (`repositories.py:547-557`) → tăng epoch nhưng không xóa đệm nào (tài liệu mới chưa là nguồn của đệm nào) → câu trả lời đệm cũ cùng nhóm vẫn được trả.
Các chỗ tài liệu đổi tập đoạn được truy xuất (đã grep `status = "active"` và `invalidate_cache_for_documents`): `replace_document_chunks` (`:547`, gọi từ `pipeline.chunk_document:499` và `chunk_documents:582`), `delete_document` (`:578`, gồm khôi phục bản cũ `:604-608`), `delete_dataset_records` (`:691`, nhóm bị xóa cả), `apply_document_move` (`:615`), `routes_quyen.supersede_document` (`:652`, bị thay ở bước 1.3), `replace_knowledge_base` (`:382`, đã `clear_all`).
**Làm:**
1. `answer_cache.py`: `invalidate_groups(session, group_ids)` làm đúng thứ tự 2.6.1: `bump_epochs(group_ids)` **trước**, rồi xóa mọi `AnswerCache` có `AnswerCacheSource.chunk_id` thuộc đoạn của tài liệu trong các nhóm đó (một câu `DELETE ... WHERE id IN (SELECT cache_id ... JOIN chunks JOIN documents WHERE documents.dataset_id IN ...)`). Trả số bản ghi đã xóa. `invalidate_documents` giữ cho đường sửa metadata (`routes_quyen.py:601`), đổi thứ tự thành tăng epoch trước, xóa sau.
2. `repositories.py`: thêm `invalidate_cache_for_document_groups(session, document_ids)` = lấy `dataset_id` distinct của các tài liệu rồi gọi `invalidate_groups`. Thay `invalidate_cache_for_documents` bằng hàm này ở: `replace_document_chunks`, `delete_document`, `delete_dataset_records`. `apply_document_move`: hủy nhóm cũ trước khi đổi `dataset_id` **và** nhóm đích (truyền thẳng `[nhóm cũ, target_id]` vào `invalidate_cache_for_groups`).
3. Nếu `invalidate_cache_for_documents` không còn nơi gọi thì xóa nó (không để code chết); kiểm bằng grep `backend/app backend/scripts backend/tests`.
4. Sửa docstring đầu `answer_cache.py` và docstring các hàm vừa đổi cho khớp hành vi (rule 4).
**Test:** thêm vào `test_quyen_api.py` (hoặc file test đệm đang có cùng chỗ với `test_cache_store_skips_when_epoch_changed...`):
- `test_new_document_in_group_invalidates_group_cache`: seed nhóm G có tài liệu A + một đệm có nguồn là đoạn của A; gọi `replace_document_chunks` cho tài liệu mới B cùng nhóm G → đệm bị xóa, `cache_epoch` của G tăng 1; đệm của nhóm H khác còn nguyên.
- `test_delete_document_invalidates_group_cache` (xóa B → đệm nguồn A cùng nhóm bị xóa).
- `test_move_document_invalidates_both_groups`.
- `test_group_invalidation_bumps_epoch_before_delete` (kiểm `store` với `epochs_before` cũ trả False sau khi hủy).
- Chạy: `pytest tests/test_quyen_api.py tests/test_document_repositories.py tests/test_dataset_repositories.py tests/test_bulk_documents.py tests/test_dataset_ingestion.py`.

### Bước 1.3 — Cập nhật phiên bản: bản mới trỏ bản cũ khi đang xử lý, kích hoạt trong một giao dịch (UC08, 2.5.5)

> **Vòng 2:** thay phần backend mục 1–5: không sửa `pipeline.store_upload`; kiểm tra, đổi tên tệp, gán `supersedes_id` ở tầng route; chặn chuyển nhóm ở route — xem V2.3 mục 1.3. Đợt 1.

**Hiện trạng:** `supersede_document` (`routes_quyen.py:630-659`) yêu cầu bản mới đã `active` rồi mới gán `supersedes_id`, chuyển bản cũ sang `superseded` → bản mới và bản cũ cùng hiệu lực giữa hai request; FE gọi ở `VersionDialog.tsx:116` và `ReviewPage.tsx:62`. `VersionDialog` dùng `ingestDocument` (`lib/ingest.ts:36`) → `POST /documents` (tệp trùng tên ghi đè bản cũ, xem D9).
**Làm (backend):**
1. `routes.py` `store_document` (`:1138`): thêm `supersedes_id: str | None = Form(default=None)`. Khi có:
   - Bản cũ tồn tại (404), `status == "active"` (409 "Chỉ thay được văn bản đang hiệu lực."), cùng nhóm với `dataset_id` gửi lên (422).
   - Đã có tài liệu khác trỏ `supersedes_id` vào bản cũ → 409 với thông điệp đúng 3b: "Văn bản này đã có một bản thay đang xử lý. Mỗi lần chỉ một bản thay."
   - Đối tượng áp dụng cấp tài liệu (`audiences.chunk_id IS NULL`) của bản cũ phải trùng tập (cohort, major) gửi lên, không phân biệt thứ tự/hoa thường → khác thì 422 (3a): "Đối tượng áp dụng khác bản cũ. Chỉ thay được văn bản cùng đối tượng áp dụng; hãy nạp văn bản này như tài liệu mới."
2. `pipeline.store_upload` (`pipeline.py:269`): nhận `supersedes: Document | None` (hoặc id + version); ghi `supersedes_id`, `version = old.version + 1`; nếu tên tệp trùng tài liệu khác trong nhóm thì đặt tên `<stem>-v<version><suffix>` (D9), vẫn trùng thì 409 như cũ. `IntegrityError` do `uq_documents_supersedes` → `DocumentStateError` với thông điệp 3b.
3. `repositories.replace_document_chunks` (`:547`): sau khi thay đoạn, nếu `document.supersedes_id` khác rỗng và bản cũ đang `active`: bản cũ `status = "superseded"`, `updated_at = now`. Hủy đệm theo nhóm (bước 1.2) đã nằm trong cùng hàm; toàn bộ commit một lần ở `pipeline.chunk_document:500` / `chunk_documents:583`. Gán `uploaded_by` nếu rỗng như code cũ của `supersede_document` (dùng `admin_user_id` ở nơi gọi API, không gọi từ repo nếu gây vòng import — nếu vướng thì bỏ, `store_document` đã ghi `uploaded_by`).
4. `apply_document_move` / `pipeline.move_documents`: tài liệu có `supersedes_id` mà bản cũ còn `active` (bản thay đang chờ) → từ chối chuyển nhóm (409 "Bản thay đang xử lý không chuyển nhóm được.").
5. Gỡ endpoint `POST /documents/{document_id}/supersede`, `SupersedeRequest` (`routes_quyen.py:626-659`). Grep đã xác nhận nơi dùng: FE `api/admin.ts:105`, `VersionDialog.tsx`, `ReviewPage.tsx`, test `ReviewPage.test.tsx`, `test_quyen_api.py:178`, `:229`. Danh sách route trong `test_admin_auth.py` nếu có `supersede` cũng phải bỏ.
**Làm (frontend):**
6. `api/admin.ts`: `store(file, groupId, metadata, supersedesId?)` gắn `supersedes_id` vào form; bỏ `supersede`.
7. `lib/ingest.ts`: viết lại `ingestDocument` thành `store` (kèm `supersedesId`) → `parse(docId)` (job nền chạy `extract_document`: trích xuất rồi chia đoạn + lập chỉ mục, trừ bản scan) → `waitForJob` → đọc `metadata` để biết `is_scanned`/`status`. Bỏ bước `updateMetadata` vì `store` đã nhận đủ metadata. Giữ kiểu `IngestResult`. Cập nhật `ingest.test.tsx`.
8. `VersionDialog.tsx`: gọi `ingestDocument(file, meta.group_id, payload, onStep, meta.id)`; bỏ gọi `supersede` và stage `"supersede"`; 409 → hiện 3b, 422 kèm thông điệp đối tượng → hiện 3a. Thử lại khi lỗi sau khi đã lưu: chỉ còn chạy lại `parse` cho `pendingDoc.id`. Câu ghi chú cuối hộp thoại giữ nguyên ý (bản cũ vẫn trả lời tới khi bản mới xử lý xong).
9. `ReviewPage.tsx`: bỏ `documentsApi.supersede` và nhánh "Đang thay thế bản cũ…"; xác nhận = (lưu Markdown nếu sửa) → `chunk` (kích hoạt tự động trong giao dịch). Tham số `replaces` trên URL chỉ còn dùng để hiện dòng "Bản thay của: …" nếu muốn; nếu không dùng nữa thì bỏ khỏi `nav.ts` (`review(id, replaces)`) và các nơi gọi — chọn bỏ nếu không còn chỗ đọc. Cập nhật `ReviewPage.test.tsx` (ca F4 hiện kiểm `supersede`).
**Test:**
- Viết lại `test_supersede_invalidates_cache_and_old_version` thành `test_version_upload_then_chunk_activates_in_one_transaction`: store bản mới có `supersedes_id` → bản mới `processing`, bản cũ vẫn `active`, `GET metadata` bản cũ có `superseded_by_id`; gọi `chunk` bản mới → bản mới `active`, bản cũ `superseded`, `version == 2`, đệm nhóm bị hủy.
- `test_version_chunk_failure_keeps_old_active`: monkeypatch để `replace_document_chunks` ném lỗi sau khi đổi trạng thái (hoặc commit lỗi) → bản cũ vẫn `active`, bản mới không `active`.
- `test_rechunk_group_activates_pending_version` (chia lại cả nhóm cũng kích hoạt bản thay đang chờ), `test_move_pending_version_is_409`.
- `test_second_pending_version_is_409`, `test_version_with_different_audience_is_422`, `test_version_same_file_name_gets_version_suffix`.
- Viết lại `test_delete_replacement_restores_previous_version_for_supersede` theo luồng mới (xóa bản mới đã kích hoạt → bản cũ về `active`; xóa bản mới đang `processing` → bản cũ giữ `active`, mất liên kết).
- FE: `npx vitest run src/apps/admin` (VersionDialog, ReviewPage, ingest).
- `pytest tests/test_quyen_api.py tests/test_document_api.py tests/test_document_repositories.py tests/test_bulk_documents.py`.

### Bước 1.4 — Chỉ lưu câu trả lời sau bước kiểm QT1 (2.2.5 gạch 4) — theo D5, chờ user chốt Q2

> **Vòng 2:** xác nhận chỉ sửa `api/routes.py` + FE, không sửa `rag_chain`/`llm` — V2.3 mục 1.4. Đợt 1.

**Hiện trạng:** `routes.py:2236-2240` khi LLM lỗi giữa chừng lưu `answer = raw_answer.strip()` (phần dở, chưa qua `classify_answer`) với `ERROR`; `_finish_chat_stream` (`routes.py:2437-2473`) khi client ngắt lưu `"".join(state.deltas)` kèm `metadata.interrupted`.
**Làm:**
1. Nhánh `stream_error is not None` (`:2236`): `answer = ""`, `sources = []`, `state.sources = []`; giữ `answer_status = ERROR`, metadata `error`. Event `error` gửi client giữ nguyên (client vẫn hiện phần chữ đã nhận + thẻ gián đoạn như hiện tại, chỉ không lưu).
2. `_finish_chat_stream`, nhánh `failure is None` (client ngắt): lưu `answer=""`, `contexts` giữ để debug, `sources` rỗng, `metadata.interrupted = True`, `answer_status=None`. Nhánh `failure` (lỗi bất ngờ): cũng `answer=""`, `ERROR`. Sửa comment dòng 2466-2471 và docstring `chat_stream` (`:2483-2490`: "phần trả lời đã sinh được lưu với metadata.interrupted") cho đúng hành vi mới.
3. Không đổi `/chat` (đồng bộ): đã chỉ lưu sau `classify_answer`. Không đổi bộ nhớ đệm (đã chỉ ghi khi `ANSWERED`).
4. FE `api/types.ts` `ConversationMessage` thêm `interrupted?: boolean` (backend đã trả, `routes.py:2636`); `chatTurns.ts`: thêm phase `"stopped"` vào `TurnPhase`; `turnsFromMessages` gặp `message.interrupted` → `phase: "stopped"`, `answer: ""`, `sources: []`. `AnswerCard.tsx`: phase `stopped` không có chữ → `StatusCard tone="neutral"` tiêu đề "Đã dừng", nội dung "Câu trả lời chưa hoàn tất nên không được lưu. Bạn có thể hỏi lại." kèm nút Hỏi lại (dùng `retry` sẵn có).
**Test:**
- Sửa `test_chat_db_lifecycle.py`: `test_interrupted_stream_saves_partial_answer` → kỳ vọng `content == ""`, `interrupted` true; `test_disconnect_during_send_saves_without_gc` tương tự; `test_llm_stream_error_is_saved_before_error_event` → `content == ""`, `answer_status == "error"`; `test_interrupted_answer_is_excluded_from_next_turn_history`, `test_disconnect_before_delta_keeps_question` chạy lại, sửa kỳ vọng nếu đọc nội dung phần dở.
- FE: test `chatTurns.test.ts` thêm ca `interrupted` → `stopped`; `AnswerCard.test.tsx` thêm ca thẻ "Đã dừng".
- `pytest tests/test_chat_db_lifecycle.py tests/test_chat_rate_limit.py tests/test_quyen_api.py`; `npx vitest run src/apps/chat`.

### Bước 1.5 — Gỡ đăng ký / đăng nhập email và phiên ẩn danh ở backend (CN01) — gộp phần backend của B4

> **Vòng 2:** đã kiểm script đo (V2.1): không script đo nào dùng HTTP/cookie; giữ nguyên bước, Đợt 1.

**Đã grep** `backend/app`, `backend/scripts`, `backend/tests`, `frontend/src`, `README.md`, `docs/`, `.env.example` (không có biến liên quan trong `.env.example`). FE chỉ gọi `auth/me`, `auth/logout`, `auth/student-login`, `auth/shell`, `admin/login|logout|session`.
**Làm (backend):**
1. `routes.py`: xóa `register_user` (`:355-385`), `login_user` (`:388-423`), `_sign_in` (`:343-352`), `EMAIL_TAKEN_DETAIL`; bỏ hai dòng `("POST", "/api/auth/register")`, `("POST", "/api/auth/login")` trong `PUBLIC_ROUTES` (`:218-219`); `logout_user` chỉ xóa cookie `ptit_user` (bỏ `issue_fresh_anon_session`); `_auth_session_payload` bỏ `registration_enabled`. Import thừa (`RegisterRequest`, `LoginRequest`, `get_user_by_email`, `create_user`, `claim_anonymous_conversations`) bỏ theo. Docstring `admin_login` (`:287` "trang đầy đủ dùng /auth/login") sửa lại.
2. `schemas.py`: xóa `RegisterRequest` (`:884`), `LoginRequest` (`:933`), `_validate_email` nếu không còn nơi dùng; `AuthSessionResponse` bỏ `registration_enabled`, `admin`, `admin_expires_at`.
3. `user_auth.py`: xóa `normalize_email`, `is_valid_email`, `is_allowed_email_domain`, `EMAIL_MAX_LENGTH`, `_EMAIL_RE` nếu không còn nơi dùng (giữ `hash_password`, `verify_password`, `burn_password_check`, cookie `ptit_user`).
4. `config.py`: xóa `user_registration_enabled`, `user_email_domains`, property `allowed_email_domains` và hai tên trong `_RESET_EXCLUDED_FIELDS` (`:434-435`); `docs/configuration.md` xóa hai dòng `:251-252` (test `test_configuration_doc.py` đối chiếu setting ↔ tài liệu). Kiểm `scripts/materialize_env_overrides.py` + `test_materialize_env_overrides.py` không liệt kê cứng hai biến này.
5. `auth.py`: xóa `user_register_limiter`; khối "Phiên ẩn danh ptit_sid" (`:56-65`, `:326-425`): bỏ `ANON_*`, `_is_valid_sid`, `anon_owner_key`, `issue_fresh_anon_session`. `ClientSession` rút gọn còn `owner_key`, `user_id` (không còn `sid`, `issued`, `apply`, `cookie_header`); `get_client_session(request, session)` trả `ClientSession` khi có `ptit_user` hợp lệ, ngược lại `None`. Docstring đầu module (`:1-23`) viết lại: còn `ptit_admin` và tham chiếu `ptit_user`, bỏ đoạn `/auth/login` dùng chung.
6. Nơi dùng `get_client_session` (`routes.py:1895`, `:2584`, `:2661`, `:2693`, `:2717`, `:2731`, `routes_quyen.py:102`): không có phiên SV → `HTTPException(401, LOGIN_REQUIRED/CHAT_LOGIN_REQUIRED_DETAIL)`; bỏ mọi `client.apply(response)` và header `Set-Cookie` của stream (`routes.py:2532-2533`). `routes_quyen._sign_in_student` bỏ `client.apply`. `_ChatTurn.client` giữ kiểu `ClientSession` mới.
7. `repositories.py`: xóa `get_user_by_email` (`:1114`), `create_user` (`:1119`), `claim_anonymous_conversations` (`:1126`) sau khi grep lại không còn nơi dùng ngoài test sẽ xóa. **Giữ** `scripts/cleanup_legacy_users.py` (công cụ dọn dữ liệu cũ, đọc tiền tố `anon:` trong CSDL, không phụ thuộc code bị gỡ) — nếu nó import hàm bị xóa thì dừng và ghi câu hỏi.
8. `rate_limit.py:213` comment nhắc `ptit_sid`: sửa câu cho đúng (hạn mức theo IP chống người dùng nhiều tài khoản).
9. `README.md`: mục xác thực (`:365`, `:388-408`) bỏ register/login email, `USER_REGISTRATION_ENABLED`, `USER_EMAIL_DOMAINS`, `registration_enabled`, `ptit_sid`; README còn nhắc ChromaDB là việc khác, không sửa.
**Làm (frontend):** `api/types.ts` `MeResponse` bỏ `admin?`; grep `frontend/src` không còn `registration_enabled`, `ptit_sid`.
**Test phải sửa / xóa (đã đếm):**
- `conftest.py`: xóa fixture `register_user`, `login_user` (`:199-231`); nơi dùng chuyển sang `seed_student_user` / `student_client_for` / `make_student_client` có sẵn (`:234-330`).
- `test_user_auth.py` (30 test): **xóa** các test đăng ký/đăng nhập email: `test_register_*` (8 test, `:87-198`), `test_login_success_sets_cookie_and_updates_last_login`, `test_wrong_password_and_unknown_email_get_identical_401`, `test_unknown_email_still_runs_a_password_hash`, `test_login_bruteforce_is_throttled_without_locking_others`, `test_login_throttle_behind_trusted_proxy_uses_real_client_ip`, `test_forwarded_for_is_ignored_from_untrusted_peer`, `test_successful_login_clears_failure_counter`, `test_auth_login_with_admin_email_issues_admin_session_only`, `test_auth_login_wrong_admin_password_matches_user_error`, `test_auth_login_admin_is_throttled`, `test_auth_login_for_user_still_works_with_admin_configured`, `test_admin_email_cannot_be_registered`, `test_admin_email_is_plain_user_when_admin_not_configured`. Các ca chống dò/proxy tin cậy: **chuyển** sang `/auth/student-login` nếu `test_quyen_api.py` chưa có ca tương đương (kiểm trước, không viết trùng). **Giữ, đổi fixture sang SV seed:** hash/verify (`:54`, `:80`), `test_me_*`, `test_token_for_other_user_id_cannot_be_forged`, `test_logout_clears_user_cookie_and_rotates_anonymous_session` (đổi tên + bỏ kiểm `ptit_sid`), `test_logout_without_session_still_succeeds`, `test_user_cookie_cannot_open_admin_routes`, `test_admin_login_throttle_behind_trusted_proxy_does_not_lock_other_clients`.
- `test_user_conversations.py`: `test_other_account_and_anonymous_get_404` → người chưa đăng nhập nhận 401; xóa `test_anonymous_conversations_are_claimed_on_login_without_touching_others`; `test_deleted_user_cookie_falls_back_to_anonymous` → kỳ vọng 401; các test còn lại đổi `register_user/login_user` sang SV seed.
- `test_conversation_sessions.py`: xóa phần đặt cookie `ptit_sid` (`:72`) và `test_malformed_sid_is_replaced_with_new_session`; `test_admin_sees_all_conversations_with_owner` bỏ kiểm `startswith("anon:")` (giữ kiểm owner có giá trị).
- `test_chat_db_lifecycle.py:258`: bỏ `assert "ptit_sid" in response.cookies`.
- `test_chat_rate_limit.py`: `test_owner_limit_follows_account_not_cookie` → viết lại không dùng `ptit_sid`/`register_user` (cùng tài khoản trên hai TestClient vẫn chung hạn mức); `test_ip_limit_cannot_be_bypassed_by_rotating_cookie` → hai tài khoản SV khác nhau cùng IP vẫn bị hạn mức IP.
- `test_conversation_bulk_delete.py`: đổi `register_user` sang SV seed.
- `test_admin_auth.py`: kiểm danh sách route công khai còn khớp (`PUBLIC_ROUTES`).
**Test chạy:** `cd backend; pytest` (toàn bộ). Ghi số passed/failed thật; lỗi có sẵn ngoài phạm vi (ví dụ `test_safe_embedding_startup`) ghi rõ là có từ trước bằng cách chạy lại trên code chưa sửa nếu cần.

### Bước 1.6 — Hai mục "Chốt với Khánh": KHÔNG code

> **Vòng 2:** Q3 đã chốt xóa mềm → bước mới 1.7 (Đợt 2) ở V2.3. Q4 vẫn chờ.

Chỉ đọc mục Q3, Q4 dưới đây. Antigravity không sửa gì cho hai mục này.

---

## Phase 2 — B2 giao diện đưa vào quyển

### Bước 2.1 — Panel "Thử với câu hỏi" (tab Cấu hình, D7)
**Nguồn:** backend `POST /retrieval/test` (`routes.py:897-912`) trả `{query, contexts, retrieval_debug, strong_context}`; `retrieval_debug` gồm `rewritten_query`, `retrieval_queries`, `selected_chunks` (`rank`, `document_id`, `source_name`, `section_path`, điểm `*_score`, `evidence_text`…), `confidence.{reason, signals{vector,bm25_norm,bm25_folded_norm,rerank}, thresholds}`, `guardrail` (`rag_chain.py:446-470`; khi guardrail chặn thì không có `confidence`, `rag_chain.py:364-378`). Hành vi FE cũ để tham khảo: `git show 9a1f20c:frontend/src/settings/RetrievalTestPanel.jsx` (bảng tín hiệu với vạch ngưỡng, câu lý do `REASON_COPY`).
**Làm:**
1. Backend nhỏ: `schemas.RetrievalTestRequest.top_k` mặc định `None`; route dùng `request.top_k or settings.retrieval_default_top_k` để kết quả khớp lượt chat thật (`ChatRequest.effective_top_k`, `schemas.py:73`). Không thêm trường khác.
2. `nav.ts`: thêm `{ tab: "test", segment: "test", label: "Thử câu hỏi" }` vào `CONFIG_TABS`.
3. Tạo `pages/config/RetrievalTestTab.tsx` (shadcn: `Card`, `Textarea`, `Select`, `Button`, `Badge`, `Table`; token màu sẵn có, không thêm màu cứng mới):
   - Ô câu hỏi (bắt buộc), chọn nhóm tri thức ("Tất cả nhóm đang bật" hoặc một nhóm → `dataset_ids`), nút "Chạy thử" (Ctrl+Enter cũng chạy). Hủy request cũ khi chạy lại/rời tab (`AbortController`).
   - Kết quả: nhãn kết luận "Sẽ trả lời" / "Sẽ từ chối" theo `strong_context`; câu lý do theo `confidence.reason` (`passed`, `passed_uncalibrated_model`, `no_context`, `below_bm25_norm`, `below_vector`, `below_rerank`; lý do lạ thì hiện mã); guardrail chặn → "Bị chặn ở bước kiểm tra phạm vi/chèn lệnh" + `guardrail.reason`.
   - Bảng tín hiệu: tên, điểm cao nhất, ngưỡng, đạt/không đạt; ngưỡng `null` → "không áp dụng".
   - Câu đã viết lại + các truy vấn con (`retrieval_queries`).
   - Danh sách k đoạn đã chọn: hạng, tên văn bản (`source_name`), `section_path`, các điểm, đoạn trích rút gọn; bấm mở tài liệu `paths.document(document_id)`.
   - Lỗi API: hiện `errorMessage(err)` nguyên văn (learn.md 2026-12-01, không đoán nguyên nhân theo mã 503).
   - Dòng hướng dẫn: "Chạy với cấu hình đã lưu. Đổi ngưỡng ở tab Tham số, lưu rồi chạy lại."
4. `api/admin.ts` thêm `retrieval.test(query, datasetIds?)`; `api/types.ts` thêm kiểu kết quả (chỉ trường dùng tới).
5. `ConfigPage.tsx`: render tab mới; ghi đúng đoạn mô tả đầu trang nếu cần (không thêm câu nhắc lịch sử).
**Test:** `RetrievalTestTab.test.tsx`: chạy thành công hiện "Sẽ trả lời" + bảng tín hiệu; `strong_context=false` với `below_vector` hiện câu lý do; guardrail chặn; lỗi 503 hiện nguyên văn detail; đổi nhóm gửi `dataset_ids`. Sửa `ConfigPage.test.tsx` nếu kiểm số tab. Backend: thêm ca `test_retrieval_test_uses_default_top_k` (monkeypatch `rag_chain.retrieve_context` ghi lại `top_k`).

### Bước 2.2 — Nút Dừng khi đang hiển thị dần (phụ thuộc bước 1.4)
**Hiện trạng:** `useChat.ts` có `abortRef` (`:23`), `run` khi `controller.signal.aborted` thì `return` im lặng (`:91`) → lượt treo ở `streaming`; `Composer.tsx` chỉ có nút Gửi.
**Làm:**
1. `useChat.ts`: thêm `stop()` = đặt cờ "dừng do người dùng" cho `key` đang chạy rồi `abortRef.current?.abort()`; nhánh `catch` khi `aborted` và cờ dừng bật → `patch(key, { phase: "stopped", sources: [], related: [] })`, giữ phần chữ đã hiện. `reset`/`open` vẫn abort mà không đánh dấu dừng. Trả `stop` từ hook.
2. `Composer.tsx`: prop `onStop?: () => void`; khi `busy` và có `onStop` → nút thay nút Gửi: icon `Square` (lucide), `aria-label="Dừng"`, luôn bấm được (không `disabled`), màu theo token hiện có. Phím Esc trong ô nhập khi `busy` cũng gọi `onStop`.
3. `ChatPage.tsx`: truyền `onStop={chat.stop}` cho cả hai `Composer` (`:213`, `:281`).
4. `AnswerCard.tsx`: phase `stopped` **có** chữ → hiện phần chữ đã nhận + dòng nhỏ "Đã dừng. Phần trả lời này chưa được kiểm tra nguồn nên không được lưu vào lịch sử." + nút Hỏi lại; **không** có chữ → thẻ "Đã dừng" của bước 1.4. Không hiện nút đánh giá, nguồn, câu hỏi liên quan khi `stopped`.
**Câu cho quyển (để B5 dùng, Antigravity không sửa quyển):** 3.3.1 — "Khi câu trả lời đang hiển thị dần, sinh viên có thể bấm Dừng; phần đã hiển thị chưa qua kiểm tra trích dẫn nên không được lưu vào lịch sử hội thoại."
**Test:** `useChat.test.tsx`: `stop()` khi đang stream → phase `stopped`, giữ chữ; `reset()` khi đang stream không tạo phase `stopped`. `Composer` test: `busy` + `onStop` hiện nút "Dừng", bấm gọi `onStop`, Esc gọi `onStop`. `AnswerCard.test.tsx`: ca `stopped` có chữ / không chữ.

---

## Phase 3 — B3 làm thêm (không đưa vào quyển)
Các bước độc lập, làm theo thứ tự bất kỳ.

### Bước 3.1 — Nút Sao chép câu trả lời
- `AnswerPostDone.tsx`: thêm nút icon `Copy` (`aria-label="Sao chép câu trả lời"`), đổi sang `Check` 2 giây sau khi chép; chỉ hiện khi `phase === "done"` và có chữ.
- Tạo `apps/chat/lib/clipboard.ts`: `copyText(text)` dùng `navigator.clipboard.writeText` khi có và `window.isSecureContext`, ngược lại dùng `textarea` ẩn + `document.execCommand("copy")` (WebView của ứng dụng vỏ chạy qua http trong mạng LAN không phải secure context). Thất bại → `notify.error("Không sao chép được")`.
- Nội dung chép: câu trả lời Markdown nguyên văn (giữ ký hiệu `[n]`).
- Test: `clipboard.test.ts` (hai nhánh), test nút trong `AnswerCard.test.tsx`.

### Bước 3.2 — Chấm trạng thái máy chủ `/health`
- Tạo `apps/chat/hooks/useServerHealth.ts`: gọi `GET /api/health` khi mở trang, mỗi 60 giây và khi trình duyệt có lại mạng (`online`); trạng thái `ok` (`status === "ok"`), `degraded` (`status === "degraded"`), `down` (lỗi mạng/HTTP). Dừng gọi khi tab ẩn (`document.visibilityState`).
- Hiện chấm 8 px + `title`/`sr-only` ("Máy chủ sẵn sàng" / "Máy chủ đang suy giảm" / "Mất kết nối máy chủ") ở đầu thanh bên (desktop, `DesktopSidebar.tsx`) và cạnh tiêu đề `MobileChatHeader.tsx`. Màu: dùng token có sẵn trong `styles/theme.css` (success/warning/destructive nếu có; không có token phù hợp thì ghi câu hỏi, không tự thêm màu cứng).
- Không gắn nguyên nhân cụ thể cho `degraded` (route công khai chỉ trả `embedding` state).
- Test: `useServerHealth.test.ts` với fake timers (ok → degraded → down).

### Bước 3.3 — Điền sẵn câu hỏi từ `?q=`
- `ChatPage.tsx`: khi mount đọc `q` từ `window.location.search`, cắt 2000 ký tự (`CHAT_MESSAGE_MAX_CHARS` mặc định), truyền vào `Composer` qua prop `initialText`; **không** tự gửi. Sau khi đọc, `history.replaceState` bỏ `q` và giữ các tham số khác (`embed=1`).
- `Composer.tsx`: prop `initialText?: string` làm giá trị đầu của `useState`.
- Test: `ChatPage.test.tsx` mở `/chat?q=học%20phí&embed=1` → ô nhập có "học phí", URL còn `?embed=1`, chưa gọi `streamChat`.

### Bước 3.4 — Ctrl+B thu gọn thanh bên, link "Tới nội dung chính"
- `ChatPage.tsx` (chỉ bố cục desktop có thanh bên): lắng nghe `keydown` Ctrl+B / Cmd+B → `setSidebarOpen(!sidebarOpen)`, `preventDefault`; bỏ qua khi đang gõ IME (`isComposing`).
- Link bỏ qua: phần tử đầu tiên của trang chat `<a href="#noi-dung-chinh" className="sr-only focus:not-sr-only …">Tới nội dung chính</a>`; `<main>` (`:194`, `:266`) gắn `id="noi-dung-chinh"` + `tabIndex={-1}` (chỉ một `<main>` được render tại một thời điểm — kiểm lại khi code, nếu cả hai cùng render thì chỉ gắn id cho cái đang hiện).
- Tooltip nút thu gọn thanh bên ghi phím tắt "Ctrl+B".
- Test: `ChatPage.test.tsx` nhấn Ctrl+B đổi trạng thái thanh bên; link có `href="#noi-dung-chinh"`.

### Bước 3.5 — Tìm kiếm và phân trang bảng tài liệu
- `DocumentsPage.tsx`: ô tìm (shadcn `Input`, icon `Search`) lọc phía client theo tên văn bản, tên tệp, nguồn (không phân biệt hoa thường, bỏ dấu tiếng Việt bằng `normalize("NFD")` + bỏ dấu kết hợp, đ → d), áp dụng **sau** lọc nhóm + trạng thái. Phân trang 20 dòng/trang (nút Trước / Sau + "Trang x / y · n tài liệu"), về trang 1 khi đổi bộ lọc/ô tìm.
- Chọn nhiều: giữ hành vi hiện có của `useDocumentSelection`; danh sách id truyền vào là các dòng **đang lọc** (mọi trang), ô "chọn tất cả" chọn đúng các dòng đang lọc; ghi rõ số đã chọn. Khóa reset lựa chọn thêm chuỗi tìm kiếm.
- `DocumentsTable.tsx` nhận `rows` đã cắt trang; không đổi cột.
- Test: `DocumentsPage.test.tsx` tìm không dấu ("hoc phi") ra "Học phí…"; 25 tài liệu → 2 trang; đổi tab trạng thái về trang 1.

### Bước 3.6 — Tải nhiều tệp một lần
- `UploadDropzone.tsx`: `input multiple`, nhận mảng tệp, liệt kê từng tệp (tên, cỡ, nút bỏ), tệp sai định dạng đánh dấu đỏ và không gửi.
- `UploadPage.tsx`: 1 tệp → như hiện tại. Nhiều tệp → ô "Tên văn bản" ẩn, mỗi tệp lấy tên văn bản = tên tệp bỏ đuôi; nhóm, nguồn, ngày ban hành, hết hạn, chính thức, đối tượng áp dụng dùng chung. Gửi tuần tự `documentsApi.store` từng tệp, hiện trạng thái từng dòng (chờ / đang tải / xong / lỗi + thông điệp BE nguyên văn); xong hết → `notify` tổng kết "Đã tải x/y tệp" và về trang nhóm; có lỗi thì ở lại trang để thử lại các tệp lỗi.
- Không đổi backend (mỗi tệp một request `/documents/store`). Luồng "tải lên rồi bấm trích xuất riêng" giữ như hiện tại cho tới khi user chốt Q4; nếu Q4 chọn "trích xuất ngay" thì bước này sửa theo plan khác.
- Test: `UploadPage.test.tsx` 3 tệp (1 sai định dạng) → gọi `store` 2 lần với tiêu đề theo tên tệp; một lần lỗi → hiện lỗi dòng đó, không điều hướng.

### Bước 3.7 — Sửa Markdown sau khi đã nạp

> **Vòng 2:** chỉ gọi endpoint có sẵn; cảnh báo không chạy trên máy đo khi đang đo — V2.3 mục 3.7.

**Hệ quả phải hiện cho admin (đã kiểm code):** `save_markdown` (`pipeline.py:382`) lưu nội dung mới và chuyển tài liệu `active` sang `needs_review` (`repositories.save_parsed_document:530-532`); **các đoạn cũ vẫn phục vụ sinh viên** tới khi chia đoạn lại; chia đoạn lại (`POST /documents/{id}/chunk`) nhúng lại toàn bộ đoạn của tài liệu (tốn thời gian, gọi mô hình nhúng) và hủy đệm của cả nhóm (bước 1.2). Tài liệu `superseded` không sửa được.
- `DocumentPage.tsx` tab Markdown: nút "Sửa nội dung" (ẩn khi `superseded` hoặc chưa có bản trích xuất). `DocumentMarkdownPane.tsx` thêm chế độ sửa: `Textarea` font mono với nội dung hiện tại; nút "Hủy" và "Lưu và lập chỉ mục lại".
- Hộp xác nhận trước khi lưu nêu 3 hệ quả trên (một đoạn ngắn).
- Lưu = `saveMarkdown(id, text, content_hash)` → `chunk(id)`. Lỗi 409 hash lệch → hiện thông điệp BE, đề nghị tải lại. Lưu được nhưng chia đoạn lỗi → báo "Đã lưu nội dung nhưng chưa lập chỉ mục; tài liệu ở trạng thái Chờ kiểm tra, các đoạn cũ vẫn đang dùng" + nút Thử lập chỉ mục (chỉ gọi `chunk`).
- Test: `DocumentPage.test.tsx` sửa → gọi `saveMarkdown` rồi `chunk`; `chunk` lỗi → hiện thông báo trên và nút thử lại; `superseded` không có nút Sửa.

### Bước 3.8 — Bảo trì toàn kho (D8)

> **Vòng 2:** chỉ gọi endpoint có sẵn; thêm câu cảnh báo đo thực nghiệm vào hộp xác nhận — V2.3 mục 3.8.

- Endpoint còn: `POST /api/ingest/chunk` (đồng bộ, một giao dịch, nhúng lại mọi đoạn, `routes.py:926`), `POST /api/embeddings/reembed?all=` (job nền 202, `routes.py:1638`), `GET /api/embeddings/status`, `GET /api/parse-jobs`.
- Tạo `apps/admin/components/MaintenanceMenu.tsx`: nút "Bảo trì kho" (DropdownMenu) ở đầu màn lưới nhóm tri thức (`DocumentsPage.tsx`, khi chưa mở nhóm) với 2 mục:
  1. "Chia lại đoạn toàn kho" → hộp xác nhận nêu: chạy lại chia đoạn + nhúng cho mọi tài liệu chưa bị thay thế, có thể mất nhiều phút, toàn bộ bộ nhớ đệm bị hủy; trong lúc chạy không đóng trang. Gọi `api("ingest/chunk", { method: "POST", timeout: 1_800_000 })`; kết quả "x tài liệu, y đoạn, bỏ qua z".
  2. "Nhúng lại toàn kho" → chọn "Chỉ đoạn cần nhúng" (mặc định) / "Mọi đoạn" (`all=true`); gọi `embeddings/reembed`, theo dõi tiến trình bằng panel job sẵn có (`ExtractJobsPanel` hoặc `documentsApi.job` polling).
- Không có mục nào gọi `/api/ingest`.
- `api/admin.ts` thêm `maintenance.chunkAll()`, `maintenance.reembed(all)`.
- Test: `MaintenanceMenu.test.tsx`: xác nhận mới gọi API; hủy không gọi; lỗi hiện thông điệp BE.

---

## Phase 4 — B4 dọn phần bỏ hẳn
Phần backend đã nằm ở bước 1.5. Bước này chỉ kiểm và cập nhật tài liệu.
1. Grep xác nhận (ghi kết quả vào Tiến độ):
   - `frontend/src`: không còn `register`, `landing`, `/auth/login`, `ptit_sid`, `StudentSettings`, `ReasoningEffortPicker`, `AdminShell`, chat trong admin (`streamChat` chỉ được import ở `apps/chat`).
   - `backend/app`, `backend/tests`, `README.md`, `docs/configuration.md`: không còn `auth/register`, `auth/login"`, `ptit_sid`, `anon:` (trừ `scripts/cleanup_legacy_users.py`), `USER_REGISTRATION_ENABLED`, `USER_EMAIL_DOMAINS`.
   - `frontend/src/apps/chat/main.tsx`/router: mọi đường dẫn lạ về `/chat` (không còn landing).
2. Không gỡ: `reasoning` ở backend và tab Tham số (D10, chờ Q6); miễn hạn mức chat cho cookie admin (`_is_admin_request`, `routes.py:1842`) — không phải "chat trong trang quản trị" (admin không có phiên SV thì chat vẫn 401), ghi lại để user biết.
3. `docs/so-sanh-giao-dien-refactor-vs-dev.md`: thêm cột/ghi chú "Quyết định" cho từng dòng mục 1 và 2: "Bỏ theo quyển (CN01 / không có trong quyển)" cho landing, đăng ký email, đăng nhập email chung, chat ẩn danh, chat trong trang quản trị, hộp thoại Cài đặt SV, panel suy luận, chọn mức suy luận, chế độ tối; "Đã làm (B2)" cho Thử với câu hỏi, nút Dừng; "Đã làm (B3, ngoài quyển)" cho các mục 3.1–3.8; mục đã có sẵn trước đó (dataset dạng thẻ, quản lý mô hình, job nền, xem tệp gốc, tô đoạn, tải Markdown, chọn nhiều) ghi "Đã có". Sửa câu "Xoá mềm tài liệu, cập nhật phiên bản (supersede)" ở mục 3 cho đúng hiện trạng (xóa hẳn đang chờ Q3; phiên bản kích hoạt khi chia đoạn). Cập nhật dòng ngày/commit đầu file.

---

## Cách test tổng
**Backend:** `cd backend; pytest` (cần môi trường đã cài; project.md ghi máy dev chưa cài phụ thuộc vào Python hệ thống — chạy trong venv/Docker như các plan trước). Báo số passed/failed/skipped thật.
**Frontend:** `cd frontend; npm run typecheck` (`tsc -b`), `npx vitest run`, `npm run build`, `npm run check:bundle`, `npm run lint`.
**Ứng dụng vỏ:** `node shell/school-server/check.mjs` (cần backend + school-server chạy, `SHELL_SHARED_SECRET` có giá trị — hỏi user, không đọc `.env`).
**Chạy dự án:** `PTIT_AUTO_INGEST=false docker compose up -d` (backend 8000, frontend 5173). Cần backend build lại sau khi sửa Python.

### Kịch bản QA trên trình duyệt
Chat: `http://localhost:5173/chat` (đăng nhập bằng mã SV thử). Admin: `http://localhost:5173/admin`.
1. **Nút Dừng (B2.2):** hỏi một câu dài → khi chữ đang chạy, nút Gửi thành nút Dừng → bấm → chữ dừng, dòng "Đã dừng…" hiện, có Hỏi lại → tải lại trang, mở lại hội thoại → lượt đó hiện thẻ "Đã dừng", **không** có phần chữ dở. Esc khi đang trả lời cũng dừng. Hỏi câu tiếp theo bình thường (lịch sử không chứa câu dở).
2. **Đóng tab giữa chừng (B1.4):** hỏi rồi đóng tab khi chữ đang chạy → mở lại → lượt đó là "Đã dừng".
3. **Thử với câu hỏi (B2.1):** Admin → Cấu hình → tab "Thử câu hỏi" → nhập "học phí một tín chỉ là bao nhiêu" → thấy kết luận, bảng tín hiệu có ngưỡng, câu viết lại, danh sách đoạn; nhập "thời tiết hôm nay" → "Sẽ từ chối"/bị chặn; chọn một nhóm → chỉ đoạn của nhóm đó; tắt embedding/hỏng mô hình → thông điệp lỗi BE nguyên văn.
4. **Cập nhật phiên bản (B1.3):** mở một tài liệu đang hiệu lực → Cập nhật phiên bản → tải tệp mới cùng đối tượng → trong lúc xử lý, danh sách có bản mới "Chưa trích xuất/đang xử lý", bản cũ vẫn "Đang hiệu lực", chat vẫn trả lời theo bản cũ → xong: bản mới "Đang hiệu lực" phiên bản N+1, bản cũ "Đã bị thay thế". Mở lại hộp thoại trên bản cũ khi đang có bản thay → báo 3b. Đổi đối tượng → báo 3a. Tệp trùng tên bản cũ → bản mới có tên `-v2`.
5. **Hủy đệm theo nhóm (B1.2):** hỏi một câu (SV có khóa, ngành) → hỏi lại cùng câu thấy trả từ bộ nhớ đệm → admin tải + trích xuất một tài liệu mới vào **cùng nhóm** → hỏi lại → không còn trả từ đệm. Làm lại với tài liệu thuộc nhóm khác → vẫn trả từ đệm.
6. **Sao chép (B3.1):** bấm Sao chép dưới câu trả lời → dán ra nơi khác đúng nội dung; icon đổi dấu tích.
7. **Trạng thái máy chủ (B3.2):** chấm xanh khi bình thường; dừng backend (`docker compose stop backend`) → trong ≤ 60 s chấm đổi "Mất kết nối"; bật lại → về xanh.
8. **`?q=` (B3.3):** mở `/chat?q=điều kiện tốt nghiệp` → ô nhập có sẵn câu, chưa gửi, URL không còn `q`.
9. **Ctrl+B, link bỏ qua (B3.4):** desktop: Ctrl+B thu/mở thanh bên; tải lại trang, nhấn Tab lần đầu thấy "Tới nội dung chính", Enter → focus vào vùng hội thoại.
10. **Bảng tài liệu (B3.5):** mở một nhóm nhiều tài liệu → gõ "quy che" thấy "Quy chế…"; qua trang 2; chọn tất cả rồi xóa hàng loạt chỉ áp dụng các dòng đang lọc.
11. **Tải nhiều tệp (B3.6):** chọn 3 tệp (1 tệp .txt) → .txt bị đánh đỏ; tải lên 2 tệp còn lại, mỗi tệp thành một tài liệu tên theo tên tệp.
12. **Sửa Markdown (B3.7):** tài liệu đang hiệu lực → tab Markdown → Sửa → thêm một câu → Lưu và lập chỉ mục lại → xác nhận → các đoạn bên phải cập nhật, tài liệu "Đang hiệu lực". Hỏi chat câu liên quan thấy câu mới.
13. **Bảo trì kho (B3.8):** Bảo trì kho → Nhúng lại toàn kho (chỉ đoạn cần nhúng) → thấy job và tiến trình; Chia lại đoạn toàn kho → xác nhận → kết quả số tài liệu/đoạn.
14. **Ứng dụng vỏ (B1.1):** mở ứng dụng vỏ (Expo) → Trợ lý hỏi đáp → tự đăng nhập. Gửi lại cùng danh tính bằng `check.mjs` → 401.
15. **Đăng nhập (B1.5):** `/chat` chưa đăng nhập → màn đăng nhập mã SV; đăng xuất → về màn đăng nhập, không có cookie `ptit_sid` mới (DevTools → Application → Cookies). `/admin` đăng nhập bằng ADMIN_EMAIL/ADMIN_PASSWORD vẫn được. `POST /api/auth/register` → 404/405.

## Tiêu chí xong
- Mọi bước Phase 1–4 có trạng thái ✅ trong bảng Tiến độ kèm kết quả test thật (lệnh + số passed/failed).
- `pytest` toàn bộ không có lỗi mới so với trước khi sửa; `vitest`, `typecheck`, `build`, `check:bundle`, `lint` đạt.
- Không còn endpoint `/auth/register`, `/auth/login`, `/documents/{id}/supersede`; không còn cookie `ptit_sid`.
- Kịch bản QA 1–15 chạy được (ghi bước nào QA đã làm).
- Các câu sau trong quyển sẽ lỗi thời khi xong (để B5 sửa, Antigravity không sửa quyển): 3.2.7 câu "Việc hủy theo cả nhóm … chưa được cài đặt"; 3.4 dòng 1528 "hủy câu trả lời đệm theo nhóm tri thức và kích hoạt phiên bản trong một giao dịch chưa được cài đặt"; mục 3.6 tương ứng; 3.3.1 thêm câu nút Dừng; 3.3.2 thêm panel Thử với câu hỏi.

## Rủi ro
| Rủi ro | Giảm thiểu |
|---|---|
| Nonce trong bộ nhớ: chạy nhiều worker hoặc nhiều bản backend thì một token có thể dùng lại ở worker khác trong 60 s; restart làm mất danh sách nonce (vẫn chặn bởi hạn 60 s) | Ghi trong ADR nháp + README; Q1 cho user chọn bảng CSDL nếu cần |
| Đồng hồ máy chủ ứng dụng vỏ lệch > 60 s → mọi đăng nhập qua vỏ bị 401 | Cả hai chạy cùng máy/Docker khi demo; nêu trong README |
| Hủy đệm theo nhóm làm tỷ lệ trúng đệm giảm khi admin nạp nhiều (số đo 3.5.5 "p95 khi trúng đệm") | Đo sau khi nạp xong kho; đúng thiết kế 2.2.5 |
| Chia lại đoạn toàn kho chạy đồng bộ, có thể vượt timeout proxy (nginx production) hoặc khóa bảng lâu | Hộp xác nhận cảnh báo; timeout FE 30 phút; khuyên dùng ngoài giờ demo; nếu nginx cắt thì ghi câu hỏi để đổi thành job nền (ngoài plan) |
| Kích hoạt phiên bản gắn vào `replace_document_chunks`: chia lại đoạn cả nhóm (`chunk_documents`) cũng kích hoạt bản thay đang chờ | Chấp nhận: bản mới đã được chia đoạn nghĩa là sẵn sàng; ghi rõ trong test `test_rechunk_group_activates_pending_version` (thêm) |
| Gỡ phiên ẩn danh có thể làm vỡ test ngoài danh sách đã đếm | Chạy `pytest` toàn bộ trước và sau; test mới vỡ ngoài danh sách thì sửa theo cùng nguyên tắc (thay bằng SV seed), không đổi hành vi |
| Không lưu phần dở (D5): sinh viên mất phần câu trả lời đã đọc khi mạng chập chờn | Thông điệp "Đã dừng … hỏi lại"; Q2 để user chọn phương án sinh tiếp phía máy chủ |
| Bản cũ và bản mới khác nhóm (nếu admin chuyển nhóm bản mới khi đang xử lý) | `store_document` ép cùng nhóm; `apply_document_move` cho tài liệu có `supersedes_id` đang chờ → 409 (thêm kiểm, ca test) |
| Clipboard trong WebView không phải secure context | Nhánh `execCommand` dự phòng; QA thử trên ứng dụng vỏ |

## Quyết định kiến trúc
Có — xem `adr-draft.md` cùng thư mục: (1) nonce trong bộ nhớ tiến trình; (2) kích hoạt phiên bản trong giao dịch chia đoạn, gỡ endpoint `supersede`; (3) chính sách lưu khi ngắt kết nối/dừng.

## Câu hỏi cho user
**Q1. Nơi lưu nonce của ứng dụng vỏ.** (a) *Đề xuất:* bộ nhớ tiến trình — không đổi CSDL/quyển (2.6 giữ 14 bảng), đúng khi chạy 1 worker như hiện tại; (b) bảng mới `shell_nonces` (migration `0016`) — đúng cả khi nhiều worker/restart, nhưng quyển phải sửa 2.6 (15 bảng, Hình 2.11) và Bảng 2.x danh sách bảng. Chọn (a) hay (b)?

**Q2. Lưu gì khi khung chat ngắt kết nối / bấm Dừng (2.2.5 gạch 4).** Câu quyển: "Máy chủ chỉ lưu câu trả lời vào hội thoại sau bước kiểm tra trích dẫn, kể cả khi khung chat đã ngắt kết nối giữa chừng" đọc được hai cách:
- (B) *Đề xuất:* ngắt/Dừng thì máy chủ dừng sinh ngay, **không lưu phần dở**, chỉ lưu dấu "đã dừng". Rẻ (không tốn LLM), nút Dừng đúng nghĩa.
- (A) máy chủ **sinh tiếp tới hết** dù client đã ngắt, kiểm QT1 rồi lưu câu đầy đủ (mở lại hội thoại thấy câu trả lời hoàn chỉnh). Tốn LLM; nút Dừng chỉ dừng hiển thị, quyển 3.3.1 phải nói rõ "máy chủ vẫn hoàn tất và lưu".
Chọn (B) hay (A)? Plan viết theo (B); chọn (A) thì bước 1.4 và 2.2 phải viết lại.

**Q3. (Chốt với Khánh) Xóa tài liệu: xóa hẳn hay xóa mềm.** — **Vòng 2: user chốt xóa mềm (a); bước 1.7, Đợt 2.**
- Quyển nói xóa mềm ở: 2.2.4 (dòng 869 "tài liệu chuyển sang trạng thái đã xóa … các đoạn của nó vẫn được giữ để sinh viên mở lại hội thoại cũ vẫn xem được nguồn"), UC03 ngoại lệ 4a (dòng 982), 2.5.2 (dòng 1042 "đã xóa bị loại"), Bảng 2.x `documents.status` có `deleted` (dòng 1167), 2.1.x/1.x so sánh pgvector (dòng 784 "xóa mềm"), 3.2.4 (dòng 1414), ca kiểm thử 12 (dòng 1525 "Xóa tài liệu chuyển trạng thái đã xóa — Đạt").
- Code: migration `0015_xoa_han_tai_lieu` (commit `4c4b7fa`) bỏ `deleted` khỏi `ck_documents_status`, xóa bản ghi cũ; `delete_document` (`repositories.py:578`) xóa hẳn tài liệu, đoạn (CASCADE), đối tượng áp dụng, tệp nguồn; `message_sources.chunk_id` bị `SET NULL` (`models.py:359`) → hội thoại cũ mất liên kết tới đoạn gốc (nút "xem đoạn gốc" của UC03 sẽ 404, chỉ còn đoạn trích lưu trong `messages.metadata`); endpoint `/documents/{id}/soft-delete` (`routes_quyen.py:607`) thực chất xóa hẳn.
- Phương án: (a) **sửa code về xóa mềm**: migration `0016` thêm lại `deleted` vào CHECK + chỉ mục `uq_documents_supersedes` loại trừ `deleted`, `delete_document` chỉ đổi trạng thái + hủy đệm nhóm, giữ đoạn/tệp; truy xuất đã lọc theo `INACTIVE_DOCUMENT_STATUSES` (thêm `deleted`); danh sách admin cần tab "Đã xóa" hoặc ẩn; tốn ~1 phase code + test; quyển giữ nguyên. (b) **sửa quyển theo xóa hẳn**: sửa 6–7 chỗ trên + UC03 4a (bỏ trường hợp "đã xóa", hoặc ghi "đoạn trích vẫn hiển thị từ lịch sử nhưng không mở được văn bản gốc") + ca 12; code giữ nguyên, nên đổi tên endpoint `soft-delete` cho khỏi gây hiểu nhầm. Chọn (a) hay (b)?

**Q4. (Chốt với Khánh) Luồng nạp "tải lên rồi bấm trích xuất riêng" (PR #95) so với UC07 / 2.5.4.**
- Quyển 2.5.4: sau khi lưu tệp + thông tin ở trạng thái đang xử lý (A), API **gọi luôn** bộ trích xuất (B), rồi chia đoạn (D), lập chỉ mục (E), kích hoạt — một luồng liền; 3.3.2 (Hình 3.6): "màn hình tải lên … đồng thời hiển thị tiến trình xử lý".
- Code: `UploadPage.tsx` chỉ gọi `POST /documents/store` (lưu tệp, `status=processing`), thông báo "Bấm Trích xuất tài liệu khi muốn trích xuất"; admin phải bấm nút Trích xuất trên từng dòng (`ParseDocumentDialog`, job nền `extract_document` = trích xuất + chia đoạn + lập chỉ mục trừ bản scan). Tab "Chưa trích xuất" ở danh sách (`DocumentsPage.tsx:119`).
- Phương án: (a) **sửa code theo quyển**: sau `store` gọi luôn `parse` và hiện tiến trình job ngay trên trang tải lên (giữ nút Trích xuất lại cho trường hợp lỗi/đổi bộ trích xuất) — nhỏ, chỉ FE; (b) **sửa quyển**: 2.5.4 thêm bước quản trị viên bấm trích xuất, Hình 2.7 vẽ lại, Hình 3.6 chụp lại, UC07 thêm bước. Chọn (a) hay (b)? (Bước 3.6 tải nhiều tệp sẽ theo lựa chọn này.)

**Q5. Gỡ `POST /api/ingest`?** Endpoint này xóa toàn bộ bảng `documents` rồi nạp lại từ đĩa (mất metadata, phiên bản, liên kết nguồn của hội thoại cũ); FE không dùng; `scripts/ingest.py` và entrypoint Docker (tự nạp khi chưa có embedding) dùng cùng hàm `ingest_documents`. Plan này **không** gỡ (chỉ không đưa lên UI). Có muốn gỡ endpoint (giữ script) trong plan khác không?

**Q6. Phần suy luận ở backend.** — **Vòng 2: chốt giữ nguyên, không đụng.** FE đã bỏ panel suy luận và chọn mức suy luận. Backend vẫn phát event `reasoning` khi `LLM_REASONING_STREAM_ENABLED`, nhận `ChatRequest.reasoning_effort`, có ô trên tab Tham số (PR #113). Quyển 2.5/3.2.7 không có event này. Giữ (mặc định tắt) hay gỡ (đụng lớp LLM — nên hỏi Khánh)?

## Tiến độ (vòng 1 — đã thay bằng bảng Tiến độ ở cuối mục Vòng 2)
| Bước | Trạng thái | Kết quả test / ghi chú |
|---|---|---|
| 1.1 Token vỏ 60 s + nonce | ⬜ | |
| 1.2 Hủy đệm theo nhóm | ⬜ | |
| 1.3 Kích hoạt phiên bản một giao dịch | ⬜ | |
| 1.4 Chỉ lưu sau QT1 | ⬜ | chờ Q2 |
| 1.5 Gỡ email + ẩn danh (backend B4) | ⬜ | |
| 1.6 Hai mục chốt với Khánh | ⛔ không code | chờ Q3, Q4 |
| 2.1 Panel Thử với câu hỏi | ⬜ | |
| 2.2 Nút Dừng | ⬜ | sau 1.4 |
| 3.1 Sao chép | ⬜ | |
| 3.2 Chấm `/health` | ⬜ | |
| 3.3 `?q=` | ⬜ | |
| 3.4 Ctrl+B, link bỏ qua | ⬜ | |
| 3.5 Tìm kiếm + phân trang | ⬜ | |
| 3.6 Tải nhiều tệp | ⬜ | theo Q4 |
| 3.7 Sửa Markdown sau nạp | ⬜ | |
| 3.8 Bảo trì toàn kho | ⬜ | |
| 4 Dọn B4 + cập nhật tài liệu so sánh | ⬜ | |

## Vòng 2 — sửa theo góp ý user (2026-12-11)

> Góp ý: (1) ưu tiên cao nhất là **ít ảnh hưởng nhất tới lõi RAG của Khánh** (`backend/app/retrieval/`, `generation/`, `ingestion/` gồm `pipeline.py`, `chunker.py`, `llm/`, `backend/evaluation/`, `backend/scripts/` đo) vì mọi số đo cho quyển đang chạy trên máy Khánh; (2) chia hai đợt; (3) Q3 user chốt **xóa mềm theo 2.6**; (4) Q6 chốt **giữ nguyên backend suy luận**; Q1, Q2, Q4, Q5 vẫn chờ.
> Nội dung vòng 1 phía trên giữ làm lịch sử. **Chỗ nào vòng 1 và vòng 2 khác nhau thì làm theo vòng 2.** Bảng Tiến độ dùng bảng ở cuối mục này.

### V2.0 Nguyên tắc chạm lõi
- Không sửa logic bên trong `rag_chain`, retriever, BM25, vectordb, `llm/`, `pipeline.py`, `chunker.py`, `evaluation/`, `scripts/` đo.
- Được: sửa tầng API (`api/routes.py`, `api/routes_quyen.py`, `api/schemas.py`), tầng repository/CSDL (`db/repositories.py`, `db/models.py`, migration), `cache/answer_cache.py`, `core/*`, frontend, `shell/`. Gọi hàm pipeline/retriever **có sẵn** từ tầng API là được.
- `db/repositories.py` có hàm được pipeline gọi trong giao dịch của pipeline (`replace_document_chunks`, `apply_document_move`). Sửa các hàm này là móc nối ở tầng repository, không đổi đoạn, vector hay chỉ mục → tính là **không chạm lõi**, nhưng ghi rõ ở cột "Chạm lõi".
- Bước nào chạm lõi (dù một dòng) hoặc có thể đổi số đo → **Đợt 2**, chờ Khánh đo xong hoặc đồng ý.

### V2.1 Kiểm tra script đo (cho bước 1.5)
Đã grep `backend/evaluation/`, `backend/scripts/`, `backend/tests/`:
- `backend/evaluation/` (`benchmark.py`, `answers.py`, `ragas_eval.py`, `retrieval.py`, `confidence.py`) gọi thẳng `rag_chain` trong tiến trình (`benchmark.py:425-429`, `answers.py:12`, `ragas_eval.py:16`); `benchmark.py:564` tự dựng lại luồng `/chat/stream` trong tiến trình (không gọi HTTP). **Không dùng cookie, không dùng `/chat` qua HTTP → gỡ email/ẩn danh không ảnh hưởng.**
- `backend/scripts/load_chat_stream.py` (load test BE-11, LLM giả, không phải script đo cho quyển) gọi `/api/chat/stream` **không đăng nhập**, dựa vào phiên ẩn danh (`:128`). Script này **đã hỏng từ trước** (chat bắt buộc đăng nhập từ plan 13 R2, `routes.py:1896-1898` trả 401). Gỡ ẩn danh không làm nó hỏng thêm. Không sửa trong plan này (thuộc `scripts/`); ghi câu hỏi Q8 để Khánh/Ngọc quyết sửa (đăng nhập SV seed rồi gửi cookie) sau.
- `scripts/cleanup_legacy_users.py` chỉ đọc tiền tố `anon:` trong CSDL, không import hàm bị gỡ → giữ.
- Đo TTFT "qua API thật" (mục C 3.5.5) phải đăng nhập SV bằng `/auth/student-login` hoặc `/auth/shell` — cả hai **giữ nguyên**.
- Kết luận: **bước 1.5 làm ở Đợt 1**, không cần giữ đường riêng cho script.

### V2.2 Kiểm tra lọc trạng thái khi truy xuất (cho xóa mềm)
- Truy xuất **không** lọc `status = 'active'`; nó loại theo hằng `INACTIVE_DOCUMENT_STATUSES = ("superseded",)` ở `backend/app/retrieval/validity.py:13` (comment `:12` ghi "Xóa tài liệu là xóa hẳn khỏi kho nên chỉ còn bản bị thay thế").
- Hằng này được dùng ở: BM25 nạp đoạn (`retrieval/bm25.py:160`), vector (`vectordb/pgvector_store.py:164`, `:232`), `is_document_valid` (`validity.py:16`), `pipeline.chunk_documents` + `enqueue_dataset_parse` (bỏ qua khi chia lại/trích lại), `repositories.save_parsed_document`/`replace_document_chunks` (không ghi đè trạng thái), `scripts/backfill_chunks.py`, `evaluation/benchmark.py:512`.
- Vì vậy xóa mềm **bắt buộc** sửa đúng 1 dòng lõi: `INACTIVE_DOCUMENT_STATUSES = ("superseded", "deleted")` (+ sửa comment `:12`). Mọi nơi trên tự loại tài liệu đã xóa, không sửa gì thêm trong retriever/vectordb/pipeline. Không đổi số đo nếu kho đo không có tài liệu `deleted` (benchmark dùng cùng hằng nên vẫn nhất quán).
- Không có cách tránh: nếu không thêm `deleted` vào hằng, đoạn của tài liệu đã xóa (được giữ lại để xem nguồn) vẫn được truy xuất → sai QT3. → **Xóa mềm xếp Đợt 2**, cần Khánh đồng ý (đảo lại PR #97 của nhánh `feat/hard-delete-documents`).

### V2.3 Bước sửa lại

#### 1.1 Token vỏ 60 s + nonce — giữ nguyên vòng 1
Chạm lõi: **không** (`core/`, `api/routes_quyen.py`, `shell/`, FE). Đợt 1.

#### 1.2 Hủy đệm theo nhóm — làm lại ở tầng repository/cache, không sửa `pipeline.py`
- Giữ nội dung vòng 1 về `answer_cache.invalidate_groups` (tăng epoch trước, xóa sau) và hàm mới `repositories.invalidate_cache_for_document_groups`.
- Điểm móc: thay lời gọi trong các hàm **repository** `replace_document_chunks` (`repositories.py:547`, nơi tài liệu chuyển `active`, chạy trong giao dịch mà `pipeline.chunk_document:500` commit), `delete_document` (`:578`), `delete_dataset_records` (`:691`), `apply_document_move` (`:615`). **Không** sửa `pipeline.py`.
- Lý do không đặt ở tầng route: tài liệu chuyển `active` cả trong job nền (`extract_document` → `chunk_document`) không đi qua route chia đoạn; đặt sau khi pipeline trả về thì không cùng giao dịch với việc kích hoạt (sai 2.5.4 "bước cuối chạy trong một giao dịch") và để hở khoảng đệm cũ còn được trả.
- Ảnh hưởng số đo: không đổi truy xuất/sinh/chỉ mục. Khánh chia lại đoạn/nạp lại thì đệm của nhóm bị xóa → khi đo "p95 khi trúng đệm" (C 3.5.5) phải hâm đệm **sau** lần nạp cuối (vốn đã phải vậy).
- Chạm lõi: **không** (repository được pipeline gọi; không đổi đoạn/vector). Đợt 1.

#### 1.3 Cập nhật phiên bản — không sửa `pipeline.py`
Thay mục "Làm (backend)" 1–5 của vòng 1 bằng:
1. **Tải bản mới** qua `POST /documents/store` có thêm `supersedes_id` (tầng route, `routes.py:1138`):
   - Kiểm trước khi gọi pipeline: bản cũ tồn tại (404), `active` (409), cùng nhóm (422), chưa có bản thay đang chờ (409 – 3b), đối tượng áp dụng cấp tài liệu trùng (422 – 3a).
   - **Đổi tên tệp ở tầng route** trước khi gọi `ingestion_pipeline.store_upload` (hàm giữ nguyên chữ ký): tên trùng một tài liệu bất kỳ trong nhóm (kể cả tài liệu `deleted` sau Đợt 2) → `<stem>-v<version><suffix>`; dùng truy vấn tên tệp trong route/repository (không gọi `_same_name_document` của pipeline). Vẫn trùng → 409 như cũ.
   - Sau khi `store_upload` trả về: mở phiên mới, gán `supersedes_id`, `version = cũ + 1` cho bản mới, commit. `IntegrityError` của `uq_documents_supersedes` (đua hai request) → xóa bản vừa lưu bằng repository + `delete_source_file` (hàm có sẵn ở `ingestion/uploads.py:180`, chỉ gọi), trả 409 – 3b.
2. **Kích hoạt** trong hàm repository `replace_document_chunks` như vòng 1 mục 3 (bản mới có `supersedes_id`, bản cũ `active` → bản cũ `superseded` + hủy đệm nhóm trong cùng giao dịch chia đoạn). Không sửa `pipeline.py`.
3. **Vì sao không giữ endpoint `/supersede` như gợi ý:** truy xuất chỉ loại `superseded` (V2.2), không lọc `active`. Đoạn của bản mới được truy xuất ngay khi `chunk_document` commit, bất kể trạng thái. Nếu kích hoạt ở request `/supersede` sau đó thì luôn có khoảng hai bản cùng được trả lời (đúng lỗi hiện tại). Muốn giữ `/supersede` mà vẫn một giao dịch thì phải đổi retriever sang lọc `status = 'active'`. Việc đó chạm lõi, lại làm hỏng hành vi đang dùng: tài liệu `needs_review` sau khi sửa Markdown vẫn phục vụ bằng đoạn cũ. → Gỡ `/supersede`. Không có nơi gọi ngoài FE và test đã liệt kê ở vòng 1.
4. Chặn chuyển nhóm bản thay đang chờ: kiểm ở **route** `move_documents` (`routes.py:1352`) trước khi gọi `ingestion_pipeline.move_documents` (vòng 1 ghi ở `pipeline.move_documents`, bỏ).
5. **Lỗi ghi đè bản cũ khi tệp trùng tên** (D9): xuất hiện khi FE gọi `POST /documents` (`_save_parsed`, `pipeline.py:436-445`). Phần frontend vòng 1 (mục 6–9) chuyển `VersionDialog` sang `store` + `parse`, nên luồng phiên bản không còn đi qua nhánh này. Không sửa `pipeline.py`. `POST /documents` vẫn còn nhưng FE không gọi nữa (Q5 mở rộng: gỡ ở plan sau).
- Phần frontend và test: giữ vòng 1. Bỏ test `test_move_pending_version_is_409` ở tầng pipeline, viết ở tầng API.
- Chạm lõi: **không** (route + repository + FE; job nền dùng `extract_document` có sẵn). Đợt 1.

#### 1.4 Chỉ lưu sau QT1 — xác nhận chỉ tầng route
Mọi sửa nằm trong `api/routes.py` (`_iter_chat_stream_events` nhánh `stream_error` `:2236-2240`, `_finish_chat_stream` `:2437-2473`) + FE. Không sửa `rag_chain`, `generation/llm.py`, `llm/` stream. `benchmark.py:564` tự dựng luồng riêng, không bị ảnh hưởng. Chạm lõi: **không**. Đợt 1 (chờ Q2).

#### 1.5 Gỡ email + ẩn danh — giữ nguyên vòng 1, Đợt 1
Kết quả kiểm script đo: V2.1. Chạm lõi: **không**. `scripts/load_chat_stream.py` đã hỏng từ trước, không sửa (Q8).

#### 1.7 (mới) Xóa mềm theo 2.6 — **Đợt 2, cần Khánh đồng ý** (Q3 đã chốt)
**Nguồn quyển:** 2.2.3 (dòng 869: tài liệu chuyển "đã xóa", không còn được truy xuất, các đoạn được giữ để hội thoại cũ còn xem được nguồn; hủy đệm cùng nhóm); UC03 ngoại lệ 4a (dòng 982); 2.5.2 (dòng 1042); 2.6 `documents.status` có `deleted` (dòng 1167); 3.2.4 (dòng 1414); ca kiểm thử 12 (dòng 1525); UC07 3b ("trích xuất lỗi: quản trị viên xóa và tải lại", dòng 1010); 3.3.2 ("danh sách tài liệu lọc được theo nhóm tri thức và trạng thái").
**Làm:**
1. **Migration `0016_xoa_mem_tai_lieu`** (Glob `backend/alembic/versions/` trước): `ck_documents_status` thêm lại `'deleted'`; tạo lại `uq_documents_supersedes` với điều kiện `supersedes_id IS NOT NULL AND status <> 'deleted'` (đúng nhánh `downgrade` của `0015`). Dùng `batch_alter_table` như `0015` (SQLite chạy được). `downgrade`: xóa hẳn bản ghi `deleted` như `0015.upgrade`. `models.py:166-178`: CHECK và chỉ mục cho khớp, sửa comment `:173` ("Xóa là xóa hẳn …").
2. **Lõi, 1 dòng:** `retrieval/validity.py:13` thêm `"deleted"` + sửa comment `:12` (V2.2). Đây là chỗ duy nhất chạm lõi của 1.7.
3. **Repository** `delete_document` (`repositories.py:578`): đổi thành xóa mềm. Đặt `status = "deleted"`, `updated_at`. **Giữ** đoạn, vector, đối tượng áp dụng, `supersedes_id`, tệp nguồn. Hủy đệm theo nhóm (bước 1.2). Giữ luật khôi phục bản cũ (`:593-608`). Bỏ đoạn gỡ `supersedes_id` của bản mới hơn (`:600-602`) vì không còn xóa dòng nên khóa ngoại không vướng. Thêm `soft_delete_documents(session, ids)` cho xóa hàng loạt, dùng chung luật.
4. **Route, không sửa pipeline:**
   - `DELETE /documents/{id}` (`routes.py:1341`): kiểm chặn (bản `superseded`; parse job đang chạy qua `parse_jobs.active_for_document` có sẵn; đã `deleted` → 404). Gọi repository, commit, rồi `invalidate_bm25_cache()` (hàm có sẵn).
   - `POST /documents/bulk-delete` (`:1366`): làm như trên, quyết định bỏ qua theo trạng thái **ban đầu** của toàn bộ lựa chọn. Giữ nguyên hợp đồng `BulkDeleteResponse` để FE không đổi nhiều.
   - `POST /documents/{id}/soft-delete` (`routes_quyen.py:607`): gọi cùng hàm. Sửa docstring "xóa hẳn" thành đúng nghĩa.
   - `ingestion_pipeline.delete_ingested_document` và `bulk_delete_documents` (`pipeline.py:675`, `:698`) sẽ không còn route gọi. **Không sửa, không xóa trong plan này** vì thuộc `pipeline.py`; ghi Q9 cho Khánh dọn.
   - Xóa **nhóm** (`delete_dataset_records`, `pipeline.delete_dataset`) giữ xóa hẳn: quyển không đặc tả xóa nhóm, nên ghi Q10.
5. **Danh sách admin ẩn tài liệu đã xóa** (lý do PR #97 bỏ xóa mềm là danh sách rối):
   - `GET /documents` (`routes.py:938`) nhận `include_deleted: bool = False`. Mặc định loại `deleted` (lọc ở route/repository `list_documents` `repositories.py:418`; nơi gọi duy nhất là route `:948`).
   - `get_dataset_stats` (`:173`) không đếm tài liệu `deleted` vào số tài liệu, số đoạn, dung lượng của thẻ nhóm.
   - FE `DocumentsPage.tsx`: tab trạng thái **không** có "Đã xóa" trong các tab mặc định. Thêm tab "Đã xóa (n)" ở cuối, chỉ hiện khi n > 0 (giống tab "Chưa trích xuất" `:119`). Bấm tab mới gọi API với `include_deleted=true`. Dòng đã xóa chỉ xem được: không sửa, không trích xuất lại, không cập nhật phiên bản, không chọn hàng loạt. Đếm "Tất cả" không gồm đã xóa.
   - `api/types.ts` `DocumentStatus` thêm `"deleted"`. `StatusBadge.tsx`, `ReplacedBanner.tsx` thêm nhãn "Đã xóa" (PR #97 đã gỡ 1 dòng ở mỗi file, xem `git show 4c4b7fa`). `DeleteDocumentDialog.tsx`, `BulkActionDialogs.tsx`, `lib/bulkDocuments.ts` sửa câu chữ từ "xóa vĩnh viễn" thành "chuyển sang đã xóa; hội thoại cũ vẫn xem được đoạn trích".
6. **Tải lại tệp cùng tên sau khi xóa (UC07 3b):** `store_upload` từ chối tên trùng, kể cả với tài liệu đã xóa (`_same_name_document` không lọc trạng thái). Xử lý ở **route** `store_document`: trùng với tài liệu `deleted` thì đổi tên tệp mới thành `<stem>-<n><suffix>` trước khi gọi pipeline. Dùng chung hàm đặt tên với 1.3.
7. **Không có thao tác "xóa vĩnh viễn"** cho admin: quyển không có. Ghi trong "Câu hỏi" (Q11) nếu user muốn thêm.
8. Không động tới `embed_chunks`, `bulk_parse`. FE không cho chọn tài liệu đã xóa nên các thao tác này không chạm tới nó. Nhúng lại toàn kho (3.8) sẽ nhúng cả đoạn của tài liệu đã xóa. Việc này tốn thời gian nhưng vô hại, ghi ở rủi ro.

**Đối chiếu luật của commit `6544e3f` / PR #97 với quyển:**
| Luật | Có trong quyển? | Ghi chú |
|---|---|---|
| Xóa là xóa mềm, giữ đoạn để xem lại nguồn | **Có** — 2.2.3 dòng 869, UC03 4a, 2.6 | Lý do của 1.7 |
| Xóa tài liệu hủy đệm cùng nhóm | **Có** — 2.2.3 dòng 869, 2.2.5 gạch 3 | Bước 1.2 |
| Danh sách lọc theo trạng thái | **Có** — 3.3.2 | Tab "Đã xóa" dựa vào đây |
| Mặc định ẩn tài liệu đã xóa khỏi danh sách | **Bổ sung** (UI) | Giải quyết lý do PR #97 |
| Xóa bản thay đang hiệu lực → bản cũ về `active` | **Bổ sung** — UC08 chỉ có 6a (giao dịch lỗi thì bản cũ vẫn hiệu lực), không nói xóa bản mới | Giữ vì nếu không, bản cũ kẹt ở `superseded`, nhóm mất văn bản |
| Chặn xóa tài liệu `superseded` | **Bổ sung** — quyển không nói | Giữ để chuỗi phiên bản không đứt |
| Chặn xóa tài liệu đang có parse job | **Bổ sung** — quyển không nói | Giữ vì job đang ghi vào chính dòng đó |
| Xóa hàng loạt, quyết định bỏ qua theo trạng thái ban đầu | **Bổ sung** — quyển không có xóa hàng loạt | Giữ để kết quả không phụ thuộc thứ tự |
| Không có "xóa vĩnh viễn" | Theo quyển (không có) | Q11 |

**Test cần sửa (các test của PR #97 + `6544e3f`, tên lấy từ `git show 4c4b7fa 6544e3f -- backend/tests`):**
- `test_answer_contract.py::test_document_validity_qt3` — thêm lại `deleted` là không hợp lệ.
- `test_bulk_documents.py::test_bulk_delete_removes_documents_and_skips_superseded` — đổi kỳ vọng thành chuyển `deleted`, còn đoạn, bỏ qua `superseded`. `test_bulk_delete_keeps_superseded_version_selected_with_its_replacement` (giữ luật, kỳ vọng bản mới `deleted`, bản cũ về `active`). Các ca chặn parse job.
- `test_document_repositories.py::test_delete_document_removes_chunks` → `..._keeps_chunks_and_marks_deleted`. `test_inactive_document_status_is_not_overwritten_on_reparse_or_rechunk` thêm `deleted`. `test_delete_document_clears_supersedes_link_on_replacement` → liên kết được giữ. Chuỗi v1/v2/v3 (`:250-277`) chạy lại.
- `test_dataset_ingestion.py::test_rechunk_and_reparse_dataset_skip_superseded_documents` → thêm lại tài liệu `deleted` bị bỏ qua và không được truy xuất.
- `test_dataset_repositories.py` (`pending_count`, thống kê nhóm không đếm `deleted`).
- `test_quyen_api.py::test_soft_delete_endpoint_hard_deletes_and_returns_snapshot` → `..._marks_deleted`. `test_delete_replacement_restores_previous_version_for_supersede` (viết lại theo 1.3). Thêm: xem đoạn gốc (`GET /sources/{chunk_id}`) của tài liệu đã xóa vẫn 200 với `status = "deleted"`. Tải lại cùng tên sau khi xóa được đổi tên.
- `test_document_api.py`: `GET /documents` mặc định không có `deleted`; `include_deleted=true` có.
- `test_document_pipeline.py::test_delete_ingested_document_blocks_superseded_and_active_parse_job` — **không sửa** (pipeline giữ nguyên, test vẫn đúng với hàm pipeline).
- Kiểm migration lên/xuống trên SQLite nếu có test chu trình migration (grep `alembic` trong `backend/tests`).
- FE: `DocumentActions.test.tsx`, `DocumentsBulk.test.tsx`, `DocumentsPage.test.tsx` (tab "Đã xóa" ẩn khi 0, hiện khi có), `common.test.tsx` (nhãn), `Sources.test.tsx` (banner đã xóa).
- Tài liệu thiết kế PR #97 đã sửa theo xóa hẳn (`documents/chuong-2/import/2.6-csdl.sql`, `2.6-csdl-chi-muc.sql`, `specs/2.2-usecase.md`, `specs/2.6-csdl.md`, `specs/truy-vet.md`, `ui/a2-docs.dc.html`, `ui/a5b-delete.dc.html`): **không sửa trong plan code**. Ghi để Claude Code khôi phục theo quyển ở bước tài liệu riêng (xem `git show 4c4b7fa -- documents/`).
**Chạm lõi:** **có**, `retrieval/validity.py:13` (1 dòng hằng số), không tránh được (V2.2). Migration chạy trên CSDL của máy đo. → **Đợt 2.**

#### 3.7 Sửa Markdown sau khi nạp — giữ vòng 1 (chỉ FE)
Chỉ gọi endpoint có sẵn `PUT /documents/{id}/markdown` (`routes.py:1329`) và `POST /documents/{id}/chunk` (`:1264`). Không sửa backend. **Cảnh báo:** không thao tác trên máy đo của Khánh khi đang đo. Sửa Markdown đổi đoạn và vector của tài liệu, làm lệch nhãn span/offset của bộ câu đánh giá. Chạm lõi: **không** (chỉ gọi). Đợt 1.

#### 3.8 Bảo trì toàn kho — giữ vòng 1 (chỉ FE)
Chỉ gọi `POST /ingest/chunk`, `POST /embeddings/reembed`, `GET /embeddings/status` có sẵn. Backend đủ endpoint, không cần hoãn. **Cảnh báo:** không chạy trên máy đo của Khánh khi đang đo, vì chia lại toàn kho thay toàn bộ đoạn và nhúng lại thay vector. Hộp xác nhận của "Chia lại đoạn toàn kho" thêm câu: "Không chạy khi đang đo thực nghiệm: kết quả đo trước và sau sẽ không so được." Chạm lõi: **không**. Đợt 1.

#### 2.1 Panel Thử với câu hỏi
Chỉ đổi `schemas.RetrievalTestRequest.top_k` + route (tầng API), gọi `rag_chain.retrieve_context` có sẵn. Chạm lõi: **không**. Đợt 1.

#### Q6 — đã chốt
Giữ nguyên backend suy luận (event `reasoning`, `ChatRequest.reasoning_effort`, `LLM_REASONING_STREAM_ENABLED`, ô ở tab Tham số). Không đụng. D10 thành quyết định đã chốt.

### V2.4 Câu hỏi bổ sung (vòng 2)
- **Q3 — đã chốt: xóa mềm** (user, 2026-12-11). **Phải báo Khánh trước khi làm 1.7** vì đảo lại PR #97 (`4c4b7fa`, `6544e3f`, nhánh `feat/hard-delete-documents`) và sửa 1 dòng `retrieval/validity.py`. Cần Khánh xác nhận: (a) kho đo hiện không có tài liệu nào bị xóa trong lúc đo (để hằng mới không đổi số), (b) đồng ý chạy migration `0016` trên CSDL máy đo khi đo xong.
- **Q7 (mới).** Bước 1.2 làm thay đổi tỷ lệ trúng đệm khi Khánh nạp thêm tài liệu giữa các lượt đo. Có cần đưa 1.2 sang Đợt 2 không? Đề xuất: Đợt 1, vì không đổi truy xuất/sinh, chỉ cần hâm đệm sau lần nạp cuối.
- **Q8 (mới).** `scripts/load_chat_stream.py` đã hỏng từ khi chat bắt buộc đăng nhập (gửi không cookie, dựa phiên ẩn danh). Có sửa không (đăng nhập SV seed, thuộc `scripts/`)? Đề xuất: plan sau, không chặn plan này.
- **Q9 (mới, cho Khánh).** Sau 1.7, `pipeline.delete_ingested_document` / `bulk_delete_documents` không còn route gọi. Khánh xóa hay giữ (dùng cho script)?
- **Q10 (mới).** Xóa cả nhóm tri thức vẫn xóa hẳn tài liệu, đoạn, tệp. Quyển không đặc tả xóa nhóm. Giữ như vậy?
- **Q11 (mới).** Có cần thao tác "xóa vĩnh viễn" cho tài liệu đã xóa không? Đề xuất **không**, vì quyển không có.
- Q1, Q2, Q4, Q5 giữ nguyên đề xuất: Q1 bộ nhớ tiến trình; Q2 phương án B; Q4 sửa FE tự trích xuất sau khi tải lên (chỉ FE, chạm lõi: không, Đợt 1 khi user chốt); Q5 để plan sau.

### V2.5 Rủi ro bổ sung
| Rủi ro | Giảm thiểu |
|---|---|
| Xóa mềm giữ đoạn → "Nhúng lại toàn kho" và thống kê phủ embedding vẫn tính đoạn của tài liệu đã xóa | Chấp nhận (không ảnh hưởng truy xuất); thống kê nhóm ở 1.7 mục 5 không đếm `deleted` |
| Migration `0016` chạy trên CSDL máy đo khi Khánh đang đo | Đợt 2, chỉ chạy khi Khánh xác nhận |
| Hằng `INACTIVE_DOCUMENT_STATUSES` đổi giữa hai lượt đo | Số đo không đổi nếu không có tài liệu `deleted`; Khánh xác nhận (Q3) |
| Kho tệp lớn dần vì giữ tệp của tài liệu đã xóa | Chấp nhận trong phạm vi đồ án (UC03 cần mở văn bản nguồn) |

## Tiến độ
(Bảng này thay bảng "Tiến độ (vòng 1)". Antigravity điền sau từng bước.)
| Bước | Đợt | Chạm lõi RAG | Trạng thái | Kết quả test / ghi chú |
|---|---|---|---|---|
| 1.1 Token vỏ 60 s + nonce | 1 | không | ⬜ | chờ Q1 (mặc định bộ nhớ) |
| 1.2 Hủy đệm theo nhóm | 1 | không (móc ở `db/repositories.py`, hàm được pipeline gọi; không sửa `pipeline.py`) | ⬜ | Q7 |
| 1.3 Phiên bản: trỏ bản cũ khi xử lý, kích hoạt một giao dịch | 1 | không (route + repository; đổi tên tệp ở route) | ⬜ | |
| 1.4 Chỉ lưu sau QT1 | 1 | không (chỉ `api/routes.py`) | ⬜ | chờ Q2 |
| 1.5 Gỡ email + ẩn danh (backend B4) | 1 | không (script đo không dùng HTTP/cookie, V2.1) | ⬜ | |
| 1.6 Luồng tải lên (Q4) | 1 khi chốt | không (chỉ FE) | ⛔ | chờ Q4 |
| 1.7 Xóa mềm theo 2.6 | **2** | **có**: `retrieval/validity.py:13`, 1 dòng hằng, không tránh được; migration `0016` trên CSDL máy đo | ⛔ | chờ Khánh đo xong + đồng ý (Q3) |
| 2.1 Panel Thử với câu hỏi | 1 | không (gọi `rag_chain.retrieve_context` có sẵn) | ⬜ | |
| 2.2 Nút Dừng | 1 | không | ⬜ | sau 1.4 |
| 3.1 Sao chép | 1 | không | ⬜ | |
| 3.2 Chấm `/health` | 1 | không | ⬜ | |
| 3.3 `?q=` | 1 | không | ⬜ | |
| 3.4 Ctrl+B, link bỏ qua | 1 | không | ⬜ | |
| 3.5 Tìm kiếm + phân trang | 1 | không | ⬜ | |
| 3.6 Tải nhiều tệp | 1 | không | ⬜ | theo Q4 |
| 3.7 Sửa Markdown sau nạp | 1 | không (chỉ gọi endpoint có sẵn) | ⬜ | không chạy trên máy đo khi đang đo |
| 3.8 Bảo trì toàn kho | 1 | không (chỉ gọi endpoint có sẵn) | ⬜ | không chạy trên máy đo khi đang đo |
| 4 Dọn B4 + cập nhật tài liệu so sánh | 1 | không | ⬜ | ghi thêm "xóa mềm (chờ Đợt 2)" |

## Câu hỏi cho Claude Code
(Antigravity ghi vào đây khi gặp việc ngoài plan, plan sai với code thật, hoặc thiết kế thiếu: vấn đề, chỗ trong code, đề xuất.)
