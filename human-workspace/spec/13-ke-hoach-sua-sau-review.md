# Plan 13 — Sửa lỗi sau code review (toàn bộ thay đổi nhánh `feat/schema-theo-quyen`)

> **Trạng thái: Đã duyệt** (user, 2026-12-01: "đưa plan fix sau reviews đây để agy còn fix"). Lập 2026-12-01 (Claude Code). Antigravity làm liền một lượt R1 → R9, điền Tiến độ sau từng bước.
> Nguồn: `/code-review high` trên toàn bộ thay đổi chưa commit (backend), Claude Code đã kiểm lại các lỗi R1, R2, R4, R6 trên code thật. Phần frontend: mục "Frontend" bên dưới (bổ sung sau lượt review FE).
> Không sửa prompt LLM, không thêm chức năng ngoài quyển, không xóa file, không commit.

## Backend
### R1. Văn bản đã thay thế / đã xóa sống lại khi chia đoạn hoặc trích xuất lại (QT3) — quan trọng
- **Lỗi:** `repositories.replace_document_chunks` (~dòng 461) luôn đặt `status = "active"`; `save_parsed_document` (~dòng 439) đổi mọi tài liệu chưa `active` thành `needs_review`. `pipeline.chunk_documents` và `enqueue_dataset_parse` duyệt **mọi** tài liệu trong nhóm, không lọc trạng thái.
- **Hậu quả:** thay phiên bản A → B (A `superseded`), sau đó "chia đoạn lại" cả nhóm → A thành `active`, sinh viên nhận cả quy định cũ lẫn mới.
- **Sửa:** hai vòng lặp trong pipeline bỏ qua tài liệu có status thuộc `INACTIVE_DOCUMENT_STATUSES`; `save_parsed_document` và `replace_document_chunks` giữ nguyên `superseded`/`deleted` (không ghi đè).
- **Kèm (R8):** `pending_count` (~dòng 137) chỉ đếm `needs_review` (hiện đếm mọi status khác `active`, nên tài liệu đã xóa hiện là "chờ chia đoạn" mãi).
- **Test:** thay phiên bản rồi gọi chia đoạn lại cả nhóm → bản cũ vẫn `superseded`, không xuất hiện trong truy xuất; xóa mềm 1 tài liệu → `pending_count` không tăng.

### R2. `REQUIRE_LOGIN_FOR_CHAT=false` làm chat lỗi 500 trên PostgreSQL — quan trọng
- **Lỗi:** migration `0014` thêm FK `conversations.user_id → users.id`, nhưng phiên ẩn danh vẫn ghi owner `anon:<hash>` vào cột này (`routes.py` ~1639, `ensure_conversation`).
- **Quyết định:** CN01 của quyển bắt buộc đăng nhập → **bỏ chế độ ẩn danh**: bỏ biến `REQUIRE_LOGIN_FOR_CHAT` khỏi `config.py`, `config_store.py`, `.env.example`, `routes_quyen._require_chat_identity`; chat và API đọc nguồn luôn cần phiên SV (đọc nguồn giữ ngoại lệ admin như hiện tại).
- `tests/conftest.py` đang tắt cờ cho mọi test: thay bằng fixture đăng nhập 1 sinh viên thử (tạo user + cookie). Nếu số test phải sửa quá lớn (> 40 file), dừng và ghi "Câu hỏi cho Claude Code" kèm con số, không tự chọn cách khác.

### R3. Cờ `CHUNK_STRATEGY` chưa có tác dụng — chuyển Khánh
- Không chỗ nào trong ingestion/truy xuất đọc `settings.chunk_strategy`; mọi đoạn đều là `legal`. Đây là việc **B1 của Khánh** (bộ đoạn cố định + lọc theo cờ, `07-checklist-chung.md` mục B) → **không sửa trong plan này**.
- Chỉ làm: trang Cấu hình (A8) ghi chú dưới công tắc "Chia đoạn": "Chưa có tác dụng — đang chờ bộ đoạn chia cố định" để không ai đo nhầm. Đã ghi vào `12-huong-dan-cho-khanh.md`.

### R4. `message_sources.citation_no` lệch số `[n]` trong câu trả lời — quan trọng
- **Lỗi:** `add_message_sources` (`repositories.py` ~778) đánh số bằng `enumerate(sources)`, còn `numbered_contexts`/`public_citations` gộp nhiều đoạn cùng mục vào một số.
- **Sửa:** lấy `citation_no` theo `numbered_contexts(contexts)` (hoặc truyền mã trích dẫn từng đoạn từ nơi gọi).
- **Test:** 3 đoạn [Điều 5 con 1, Điều 5 con 2, Điều 7] → `citation_no` = 1, 1, 2.

### R5. Bộ nhớ đệm trả câu trả lời phụ thuộc lịch sử hội thoại của người khác — quan trọng
- **Lỗi:** khóa đệm chỉ gồm câu viết lại + khóa + ngành, nhưng LLM sinh câu trả lời có kèm lịch sử. Câu hỏi nối tiếp không được viết lại đầy đủ ("Điều kiện là gì?") bị dùng chung giữa các hội thoại khác chủ đề.
- **Sửa:** không tra và không ghi đệm khi lượt hỏi có lịch sử (`turn.history` khác rỗng). Câu hỏi đầu hội thoại vẫn dùng đệm như cũ.
- **Test:** hội thoại có lịch sử → không có bản ghi `answer_cache` mới, không trúng đệm.

### R6. Sinh viên bị khóa vẫn chat được bằng cookie cũ — quan trọng
- **Lỗi:** `user_auth.resolve_user` (~215) không kiểm `users.is_active` (chỉ kiểm khi đăng nhập).
- **Sửa:** `resolve_user` trả `None` khi `is_active` là false.
- **Test:** khóa tài khoản đang đăng nhập → `/chat/stream` trả 401.

### R7. Đệm sống quá hạn của văn bản — nhỏ
- `answer_cache.store` (~88) lấy `chunk_expiry or doc_expiry`. **Sửa:** lấy ngày sớm hơn trong hai ngày khác rỗng.

### R9. Lọc phản hồi theo ngày dùng giờ UTC — nhỏ
- `routes_quyen.py` ~446 `func.date(Message.created_at)`. **Sửa:** `func.date(func.timezone('Asia/Ho_Chi_Minh', Message.created_at))`.
- **Test:** đánh giá lúc 06:30 ngày 02/12 giờ VN → lọc `date_from=2026-12-02` thấy.

## Frontend
> Từ `/code-review high` phần FE (2026-12-01). Làm sau R1–R9, cùng cách. Mục "gói `cn` lạ" của review đã được Claude Code kiểm: **báo sai** — `cn@0.4.0` là gói chính thức của shadcn (repo `shadcn-ui/cn`, thay clsx + tailwind-merge) → giữ nguyên, không sửa.

### F1. Bản scan không dừng ở bước kiểm tra (UC07 3a) — quan trọng
- `admin/ingest.tsx:86` chỉ dừng khi `metadata.is_scanned` (lấy từ form), nhưng form tải lên không có ô này (board A3 cũng không: "Bản scan sẽ dừng ở bước kiểm tra" — hệ thống tự nhận).
- **Sửa:** sau bước trích xuất, đọc `is_scanned` của tài liệu từ backend (`GET /documents/{id}/metadata`) để quyết định dừng kiểm tra; không lấy từ form. Backend tự gán `is_scanned` là việc của Khánh (`12-huong-dan-cho-khanh.md` mục 5.11) — tới lúc đó giá trị luôn false, hành vi không đổi.
- Áp dụng cả `DocumentPage.tsx` (~428, hộp thoại cập nhật phiên bản).

### F2. Xóa ngày hết hạn / nguồn trong "Sửa thông tin" không có tác dụng — quan trọng
- `DocumentPage.tsx` ~275 gửi `expiry_date: undefined`; backend chỉ xóa khi có `clear_expiry: true`.
- **Sửa:** tài liệu đang có hạn mà quản trị viên xóa ngày → gửi `clear_expiry: true`. Nguồn: grep `PATCH /documents/{id}/metadata` (`routes_quyen.py` ~561) xem cách xóa `source`; chưa hỗ trợ thì ghi "Câu hỏi cho Claude Code", không tự thêm API.
- **Test:** xóa ngày → lưu → tải lại vẫn trống.

### F3. Lỗi ở bước lưu thông tin sau khi tải lên để lại tài liệu mồ côi — quan trọng
- `ingest.tsx` ~85: `updateMetadata` lỗi thì ném lỗi không kèm `documentId`/`stage` → UploadPage coi như tải lên thất bại, không đánh dấu bước lỗi, không có "Thử lại"/"Xóa tài liệu"; bấm Tải lên lần nữa tạo bản thứ hai.
- **Sửa:** bọc lời gọi, đánh dấu bước "Thông tin" lỗi, ném lỗi kèm `{ documentId, stage }` để UI hiện "Thử lại" (chỉ gửi lại metadata) và "Xóa tài liệu" như plan 08.

### F4. Cập nhật phiên bản không nguyên vẹn khi `supersede` lỗi — quan trọng
- `DocumentPage.tsx` ~443: tải bản mới + chia đoạn xong mà `supersede` lỗi → cả hai bản `active`; thử lại tải thêm bản thứ ba. `ReviewPage.tsx` ~52: thử lại chia đoạn lại cả khi đã chia xong, banner vẫn ghi "Chờ kiểm tra".
- **Sửa:** nhớ `documentId` bản mới; "Thử lại" chỉ gọi lại `supersede`. ReviewPage: bước chia đoạn đã xong thì thử lại bỏ qua bước đó, banner theo trạng thái thật.
- Ghi chú: làm nguyên vẹn ở backend (một giao dịch) là việc C của Ngọc trong `07-checklist-chung.md` — ngoài plan này.

### F5. Enter gửi câu hỏi khi bộ gõ tiếng Việt đang ghép chữ — quan trọng
- `chat/Panels.tsx` ~47. **Sửa:** bỏ qua khi `event.nativeEvent.isComposing || event.keyCode === 229`. **Test:** keydown Enter có `isComposing` → không gửi.

### F6. "Hoàn tác" xóa hội thoại khôi phục ảnh chụp cũ của cả danh sách — quan trọng
- `ChatApp.tsx` ~137. **Sửa:** hoàn tác chỉ chèn lại đúng hội thoại vừa xóa (giữ thứ tự theo thời gian); xóa thất bại cũng chỉ khôi phục hội thoại đó.
- **Test:** xóa A, xóa B, hoàn tác A → danh sách có A, không có B.

### F7. Đổi tên hội thoại lỗi mà tiêu đề vẫn đổi — quan trọng
- `ChatApp.tsx` ~131: `.catch` nuốt lỗi rồi vẫn `chat.setTitle`. **Sửa:** lỗi thì dừng, chỉ đổi tiêu đề khi API thành công.

### F8. "Thử lại" ở lượt cũ ghi đáp án sai chỗ — quan trọng
- `AnswerCard.tsx` ~254 hiện "Thử lại" ở mọi lượt lỗi; server nối câu hỏi + trả lời mới vào **cuối** hội thoại, còn UI điền vào chỗ cũ.
- **Sửa:** chỉ hiện "Thử lại" ở lượt lỗi **cuối cùng**; lượt lỗi cũ chỉ hiện thông báo lỗi.

### F9. `check:bundle` không còn chặn kích thước JS ban đầu của app chat — nhỏ
- `scripts/check-bundle.mjs` ~142 chỉ in tổng. **Sửa:** đặt lại ngưỡng gzip cho JS ban đầu của entry chat = số đo hiện tại (sau F1–F8) + 10%, vượt thì thoát lỗi; ghi số đo và ngưỡng vào Tiến độ.

## Lượt 2 (đã duyệt 2026-12-01: "ok gom vào plan 13 lượt 2 đi")
> **Làm sau khi plan 15 (refactor FE) xong** — tránh hai việc cùng sửa một file. Đường dẫn FE dưới đây là trước refactor; sau refactor tìm theo tên component.

### L1. Gợi ý "Hỏi tiếp" hiện chuỗi thô `{'chuoi': '…'}` (CN04) — quan trọng
- **Lỗi:** mô hình (qwen2.5:3b) trả JSON là danh sách object (`[{"chuoi": "…"}]`) thay vì danh sách chuỗi; `parse_related_questions` (`backend/app/generation/answer_control.py:96`) dùng `str(item)` → hiện nguyên object (ảnh `documents/chuong-2/ui/v2/baseline-truoc-refactor/web-05-sources.png`).
- **Sửa:** phần tử là `dict` → lấy giá trị chuỗi khác rỗng đầu tiên; phần tử là chuỗi dạng `{'khóa': '…'}` / `{"khóa": "…"}` → lấy phần giá trị trong nháy; bỏ phần tử không còn chữ. Không sửa prompt.
- **Test:** `parse_related_questions('[{"chuoi": "A?"}, {"q": "B?"}]', 3) == ["A?", "B?"]`; dòng `{'chuoi': 'C?'}` → `"C?"`; danh sách chuỗi như cũ không đổi.

### L2. Ô "Nguồn" trong "Sửa thông tin" không được để trống (trả lời câu hỏi F2)
- **Sửa (chỉ FE):** `EditMetadataSheet` (`DocumentPage.tsx`) — để trống ô Nguồn thì hiện lỗi dưới ô "Nguồn không được để trống", không gửi PATCH. Không thêm API.
- **Test:** xóa trống ô Nguồn → bấm Lưu → thấy lỗi, không gọi `updateMetadata`.

## Cách test
- BE: `cd backend; pytest` toàn bộ (ghi số pass/fail thật) + test mới nêu ở từng mục.
- FE (nếu có mục FE): `npm run typecheck`, `npx vitest run`, `npm run build`, `npm run check:bundle`.

## Tiến độ
| Bước | Trạng thái |
|---|---|
| R1 (+R8) | ✅ xong: bỏ qua `INACTIVE_DOCUMENT_STATUSES` trong `chunk_documents` và `enqueue_dataset_parse` ([pipeline.py](file:///C:/Users/Admin/personal/PTIT-Chatbot/backend/app/ingestion/pipeline.py)); giữ nguyên status `superseded`/`deleted` ở `save_parsed_document` và `replace_document_chunks` ([repositories.py](file:///C:/Users/Admin/personal/PTIT-Chatbot/backend/app/db/repositories.py)); R8 sửa `pending_count` chỉ đếm `Document.status == "needs_review"`. Test mới trong [test_document_repositories.py](file:///C:/Users/Admin/personal/PTIT-Chatbot/backend/tests/test_document_repositories.py), [test_dataset_repositories.py](file:///C:/Users/Admin/personal/PTIT-Chatbot/backend/tests/test_dataset_repositories.py), [test_dataset_ingestion.py](file:///C:/Users/Admin/personal/PTIT-Chatbot/backend/tests/test_dataset_ingestion.py) — chạy 8 tệp (`pytest`): **123 passed** (17.28s) |
| R2 | ✅ xong: gỡ `REQUIRE_LOGIN_FOR_CHAT` khỏi [config.py](file:///C:/Users/Admin/personal/PTIT-Chatbot/backend/app/core/config.py), [.env.example](file:///C:/Users/Admin/personal/PTIT-Chatbot/.env.example), `_require_chat_identity` ở [routes_quyen.py](file:///C:/Users/Admin/personal/PTIT-Chatbot/backend/app/api/routes_quyen.py) (giữ ngoại lệ admin cho API đọc nguồn), và `_open_chat_turn` ở [routes.py](file:///C:/Users/Admin/personal/PTIT-Chatbot/backend/app/api/routes.py) (`config_store.py` không chứa biến này); trả `None` trong `_user_context` khi tài khoản chưa có `cohort`/`major`; đổi [conftest.py](file:///C:/Users/Admin/personal/PTIT-Chatbot/backend/tests/conftest.py) bỏ tắt cờ ẩn danh, thêm `seed_student_user`, `issue_student_token`, `student_client_for`, fixture `student_client` và `make_student_client`; cập nhật 11 tệp test chat/hội thoại/rate-limit/privacy/startup (tổng 12 tệp test < 40). Chạy `pytest` 14 tệp: **260 passed, 1 failed** (duy nhất `test_safe_embedding_startup.py::test_ready_embedder_is_not_replaced_by_config_changes` — lỗi `PaddedEmbeddingModel.api_key` có sẵn ngoài R2) |
| R3 (ghi chú A8) | ✅ xong: thêm ghi chú `"Chưa có tác dụng — đang chờ bộ đoạn chia cố định"` dưới mục `Cách chia đoạn` trong [ConfigPage.tsx](file:///C:/Users/Admin/personal/PTIT-Chatbot/frontend/src/admin/pages/ConfigPage.tsx) + test trong [ConfigPage.test.tsx](file:///C:/Users/Admin/personal/PTIT-Chatbot/frontend/src/admin/pages/ConfigPage.test.tsx); `typecheck` ✅, `vitest` **64 tệp / 481 passed**, `build` 8.88s, `check:bundle` đạt (`chat` 248.28 kB / `admin` 274.37 kB gzip) |
| R4 | ✅ xong: `add_message_sources` ([repositories.py](file:///C:/Users/Admin/personal/PTIT-Chatbot/backend/app/db/repositories.py)) gán `citation_no` theo `citation_no`/`citation_id` hoặc `numbered_contexts(contexts)` thay vì `enumerate`; `_stream_cached_answer` ([routes.py](file:///C:/Users/Admin/personal/PTIT-Chatbot/backend/app/api/routes.py)) giữ `citation_id` chuẩn; test mới `test_add_message_sources_shares_citation_no_for_same_section` ([test_document_repositories.py](file:///C:/Users/Admin/personal/PTIT-Chatbot/backend/tests/test_document_repositories.py)) + suite R4–R9 5 tệp (`pytest`): **124 passed** (37.90s) |
| R5 | ✅ xong: `_ChatTurn.cacheable` ([routes.py](file:///C:/Users/Admin/personal/PTIT-Chatbot/backend/app/api/routes.py)) tắt tra/ghi đệm khi `self.history` khác rỗng (`and not self.history`); test `test_stream_skips_cache_when_conversation_has_history` ([test_quyen_api.py](file:///C:/Users/Admin/personal/PTIT-Chatbot/backend/tests/test_quyen_api.py)) nằm trong 5 tệp **124 passed** |
| R6 | ✅ xong: `resolve_user` ([user_auth.py](file:///C:/Users/Admin/personal/PTIT-Chatbot/backend/app/core/user_auth.py)) kiểm tra `not user.is_active` → trả `None`; test `test_deactivated_student_gets_401_on_chat_stream_with_existing_cookie` ([test_quyen_api.py](file:///C:/Users/Admin/personal/PTIT-Chatbot/backend/tests/test_quyen_api.py)) nằm trong 5 tệp **124 passed** |
| R7 | ✅ xong: `AnswerCache.store` ([answer_cache.py](file:///C:/Users/Admin/personal/PTIT-Chatbot/backend/app/cache/answer_cache.py)) gom mọi `chunk_expiry` và `doc_expiry` khác rỗng để `compute_expires_at` chọn ngày sớm nhất; test `test_cache_store_picks_earlier_of_chunk_and_doc_expiry` ([test_quyen_api.py](file:///C:/Users/Admin/personal/PTIT-Chatbot/backend/tests/test_quyen_api.py)) nằm trong 5 tệp **124 passed** |
| R9 | ✅ xong: thêm helper `_vn_created_date` ([routes_quyen.py](file:///C:/Users/Admin/personal/PTIT-Chatbot/backend/app/api/routes_quyen.py)) dùng `timezone('Asia/Ho_Chi_Minh', col)` cho PostgreSQL và `+7 hours` cho SQLite; test `test_admin_feedback_date_filter_uses_vn_timezone` ([test_quyen_api.py](file:///C:/Users/Admin/personal/PTIT-Chatbot/backend/tests/test_quyen_api.py)) nằm trong 5 tệp **124 passed** |
| F1 | ✅ xong: [ingest.tsx](file:///C:/Users/Admin/personal/PTIT-Chatbot/frontend/src/admin/ingest.tsx) đọc `is_scanned` từ `documentsApi.metadata(documentId)` thay vì `metadata.is_scanned` từ form (áp dụng cho cả UploadPage lẫn `VersionDialog` ở [DocumentPage.tsx](file:///C:/Users/Admin/personal/PTIT-Chatbot/frontend/src/admin/pages/DocumentPage.tsx)); thêm test trong [ingest.test.tsx](file:///C:/Users/Admin/personal/PTIT-Chatbot/frontend/src/admin/ingest.test.tsx) và [DocumentPage.test.tsx](file:///C:/Users/Admin/personal/PTIT-Chatbot/frontend/src/admin/pages/DocumentPage.test.tsx) (`typecheck` ✅, 4 tệp admin **20 passed**) |
| F2 | ✅ xong: `EditMetadataSheet` trong [DocumentPage.tsx](file:///C:/Users/Admin/personal/PTIT-Chatbot/frontend/src/admin/pages/DocumentPage.tsx) gửi `clear_expiry: true` khi tài liệu đang có `expiry_date` mà xóa ngày; thêm test trong [DocumentPage.test.tsx](file:///C:/Users/Admin/personal/PTIT-Chatbot/frontend/src/admin/pages/DocumentPage.test.tsx) (`typecheck` ✅, 4 tệp admin **20 passed**). Xóa `source` chưa được backend hỗ trợ (`DocumentMetadataUpdate` ở `routes_quyen.py` thiếu `clear_source`), đã ghi vào `Câu hỏi cho Claude Code` |
| F3 | ✅ xong: bọc `updateMetadata` + `metadata` trong [ingest.tsx](file:///C:/Users/Admin/personal/PTIT-Chatbot/frontend/src/admin/ingest.tsx) ném lỗi kèm `{ documentId, stage: "metadata" }`; [UploadPage.tsx](file:///C:/Users/Admin/personal/PTIT-Chatbot/frontend/src/admin/pages/UploadPage.tsx) đánh dấu bước "Lưu thông tin văn bản thất bại", khóa nút Tải lên khi đang chờ xử lý bản lỗi, hiện `Xóa tài liệu` + `Thử lại` (chỉ gửi lại metadata rồi chia đoạn); thêm test trong [ingest.test.tsx](file:///C:/Users/Admin/personal/PTIT-Chatbot/frontend/src/admin/ingest.test.tsx) và [UploadPage.test.tsx](file:///C:/Users/Admin/personal/PTIT-Chatbot/frontend/src/admin/pages/UploadPage.test.tsx) |
| F4 | ✅ xong: `VersionDialog` trong [DocumentPage.tsx](file:///C:/Users/Admin/personal/PTIT-Chatbot/frontend/src/admin/pages/DocumentPage.tsx) ghi nhớ `pendingDoc` (`documentId` + `stage`), nút `Thử lại` chỉ gọi tiếp bước lỗi (`supersede`) không upload/chunk lại; [ReviewPage.tsx](file:///C:/Users/Admin/personal/PTIT-Chatbot/frontend/src/admin/pages/ReviewPage.tsx) lưu `chunkDone` và cập nhật `meta.status` theo kết quả `chunk()`, banner lỗi không ghi `"Chờ kiểm tra"` khi đã `active` và bấm `Thử lại` bỏ qua `saveMarkdown`/`chunk`; thêm test trong [DocumentPage.test.tsx](file:///C:/Users/Admin/personal/PTIT-Chatbot/frontend/src/admin/pages/DocumentPage.test.tsx) và [ReviewPage.test.tsx](file:///C:/Users/Admin/personal/PTIT-Chatbot/frontend/src/admin/pages/ReviewPage.test.tsx) |
| F5 | ✅ xong: `Composer.handleKeyDown` ([Panels.tsx](file:///C:/Users/Admin/personal/PTIT-Chatbot/frontend/src/chat/Panels.tsx)) bỏ qua khi `event.nativeEvent.isComposing || event.keyCode === 229`; thêm test `F5` trong [ChatStatesHistory.test.tsx](file:///C:/Users/Admin/personal/PTIT-Chatbot/frontend/src/chat/ChatStatesHistory.test.tsx) (`typecheck` ✅, 2 tệp chat **10 passed**) |
| F6 | ✅ xong: thêm `restoreConversation` trong [ChatApp.tsx](file:///C:/Users/Admin/personal/PTIT-Chatbot/frontend/src/chat/ChatApp.tsx), cả hoàn tác lẫn khôi phục khi API xóa lỗi chỉ chèn lại đúng hội thoại đó theo thứ tự thời gian; thêm test `F6` trong [ChatStatesHistory.test.tsx](file:///C:/Users/Admin/personal/PTIT-Chatbot/frontend/src/chat/ChatStatesHistory.test.tsx) (`typecheck` ✅, 2 tệp chat **10 passed**) |
| F7 | ✅ xong: `ChatApp.rename` ([ChatApp.tsx](file:///C:/Users/Admin/personal/PTIT-Chatbot/frontend/src/chat/ChatApp.tsx)) chỉ gọi `chat.setTitle` và `refreshHistory()` khi `convApi.rename` thành công; thêm test `F7` trong [ChatStatesHistory.test.tsx](file:///C:/Users/Admin/personal/PTIT-Chatbot/frontend/src/chat/ChatStatesHistory.test.tsx) (`typecheck` ✅, 2 tệp chat **10 passed**) |
| F8 | ✅ xong: `AnswerCard` ([AnswerCard.tsx](file:///C:/Users/Admin/personal/PTIT-Chatbot/frontend/src/chat/AnswerCard.tsx)) chỉ dựng `retryButton` khi `latest === true` (cả lỗi trước delta và gián đoạn sau delta); cập nhật test cũ truyền `latest={true}` và thêm test `F8` trong [AnswerCard.test.tsx](file:///C:/Users/Admin/personal/PTIT-Chatbot/frontend/src/chat/AnswerCard.test.tsx) (`typecheck` ✅, 2 tệp chat **10 passed**) |
| F9 | ✅ xong: đặt ngưỡng gzip cho JS ban đầu của entry `chat (index.html)` trong [check-bundle.mjs](file:///C:/Users/Admin/personal/PTIT-Chatbot/frontend/scripts/check-bundle.mjs): số đo sau F1–F8 = **248.455 B (248.46 kB)**, ngưỡng +10% = **273.301 B (273.30 kB)**; đã xác minh vượt ngưỡng trả exit code 1. Suite FE đầy đủ: `typecheck` ✅, `vitest` **64 tệp / 492 passed**, `build` 8.17s, `check:bundle` đạt |
| L1 (lượt 2) | ✅ 2026-12-01 (Claude Code): `parse_related_questions` lấy chuỗi từ phần tử object (`_question_text`), đọc được list kiểu Python (`ast.literal_eval`) và dòng `{'khóa': '…'}`; test `test_parse_related_questions_takes_text_from_objects`; `test_answer_contract.py` 15 pass |
| L2 (lượt 2) | ✅ `EditMetadataSheet`: ô Nguồn trống → lỗi "Nguồn không được để trống" dưới ô, không gửi PATCH; test L2 trong `DocumentPage.test.tsx` |

## Câu hỏi cho Claude Code
- **F2 — Xóa `source` trong `PATCH /documents/{id}/metadata`:** Đã kiểm tra `DocumentMetadataUpdate` và `update_document_metadata` tại [routes_quyen.py](file:///C:/Users/Admin/personal/PTIT-Chatbot/backend/app/api/routes_quyen.py#L501-L580): hiện tại chỉ có `clear_expiry: bool = False`, còn vòng lặp `for field in ("title", "source", ...)` bỏ qua khi `value is None` và `value.strip()` nếu truyền chuỗi rỗng `""` sẽ lưu `""` vào DB thay vì `NULL`. Theo plan F2 chưa tự thêm API ở BE; đề xuất bổ sung `clear_source: bool = False` (hoặc coi `source == ""` là `None`) để BE xóa `source` về `NULL` giống `clear_expiry`.
  - **Trả lời (Claude Code, 2026-12-01):** không thêm API. Nguồn là thông tin bắt buộc của văn bản (2.6 định hướng `documents.source` NOT NULL), nên **không cho xóa trống**: trong "Sửa thông tin" để trống ô Nguồn thì báo lỗi dưới ô "Nguồn không được để trống" và không gửi PATCH. Làm ở lượt sửa sau (không chặn commit plan 14).
