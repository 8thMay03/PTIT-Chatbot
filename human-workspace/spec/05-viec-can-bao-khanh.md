# Việc cần báo Khánh — đổi CSDL theo thiết kế Chương 2

> Nguồn thiết kế: `documents/chuong-2/import/2.6-csdl.sql` (14 bảng) và quyển mục 2.6, 2.7.1.
> Nhánh: `feat/schema-theo-quyen` (Ngọc). Mỗi mục có trạng thái: ⏳ chưa báo · 📨 đã báo · ✅ Khánh xác nhận.
> Ngọc thêm mục mới vào cuối file mỗi khi phát sinh việc liên quan lõi RAG.

## 1. Quy ước chung
| # | Nội dung | Trạng thái |
|---|---|---|
| 1.1 | Chỉ Ngọc tạo migration. Khánh cần cột/bảng gì thì báo Ngọc, không tự thêm migration. | ⏳ |
| 1.2 | Migration `0010` đổi **tên trong CSDL** theo quyển, **giữ tên thuộc tính Python** để code RAG không phải sửa (bảng 2). | ⏳ |
| 1.3 | Sau khi `0010` vào `dev`: Khánh pull và chạy `alembic upgrade head` **trước** khi chạy app hoặc script (ingest, eval). | ⏳ |
| 1.4 | `init_db()` không còn `create_all` (hàm vẫn giữ cho nơi gọi trong `pipeline.py`); bảng chỉ do Alembic tạo. CSDL chưa migrate sẽ báo lỗi thiếu cột thay vì tự tạo bảng. | ⏳ |
| 1.5 | Ràng buộc unique của `chunks` đổi thành (`document_id`, `chunk_strategy`, `chunk_index`) — cùng `chunk_index` được dùng lại cho bộ `fixed` và bộ `legal`. | ⏳ |

## 2. Tên đổi trong CSDL — thuộc tính Python giữ nguyên
| CSDL cũ | CSDL mới (theo quyển) | Thuộc tính Python (không đổi) |
|---|---|---|
| bảng `datasets` | `knowledge_groups` | lớp `Dataset` (bí danh của `KnowledgeGroup`) |
| `datasets.enabled` | `knowledge_groups.is_enabled` | `Dataset.enabled` |
| `documents.dataset_id` | `documents.group_id` | `Document.dataset_id` |
| `documents.source_path` | `documents.storage_path` | `Document.source_path` |
| `documents.parsed_text` | `documents.extracted_text` | `Document.parsed_text` |
| `chunks.text` | `chunks.content` | `Chunk.text` |
| `chunks.search_text` | `chunks.tokenized_text` | `Chunk.search_text` |

## 3. Cột mới lõi RAG cần điền khi chia đoạn (CN10, CN12)
| Cột | Ý nghĩa | Trạng thái |
|---|---|---|
| `chunks.chunk_strategy` | `fixed` \| `legal`; mỗi tài liệu lưu **cả hai bộ đoạn** (UC07 hậu điều kiện, Bảng 2.25). Đoạn cũ được gán `legal`. | ⏳ |
| `chunks.start_offset`, `end_offset` | Vị trí đoạn trong `documents.extracted_text` (phục vụ Recall@k theo span). | ⏳ |
| `chunks.section_path` | Đường dẫn Chương/Điều/Khoản — migration chép từ `metadata.section_path` có sẵn; đoạn mới ghi thẳng vào cột. | ⏳ |
| `chunks.academic_year`, `chunks.expiry_date` | Năm học áp dụng; hạn lấy theo tài liệu. | ⏳ |
| `chunks.tokenized_text` | Văn bản đã **tách từ tiếng Việt** (mục 1.2: BM25 trên văn bản đã tách từ). | ⏳ |
| bảng `audiences` | Khóa (`cohort`), ngành (`major`) áp dụng cho tài liệu/đoạn — tạo ở `0011`. | ⏳ |

## 4. Những gì lõi RAG cần đọc khi truy vấn
| # | Nội dung | Trạng thái |
|---|---|---|
| 4.1 | QT3: chỉ lấy `documents.status = 'active'` và chưa quá `expiry_date`. | ⏳ |
| 4.2 | QT4: ưu tiên đoạn đúng `cohort`/`major` của sinh viên qua `audiences`. | ⏳ |
| 4.3 | QT2: phòng ban lấy từ `knowledge_groups.department`, `contact` theo nhóm của đoạn điểm cao nhất; không có đoạn → nhóm `is_default`. | ⏳ |
| 4.4 | `answer_status` pipeline trả về: `answered` \| `out_of_scope` \| `injection` \| `no_context` \| `error`; Ngọc lưu vào `messages`. | ⏳ |
| 4.5 | 6 cờ Bảng 2.25, đúng tên: `NORMALIZATION_ENABLED`, `FOLLOW_UP_REWRITE_ENABLED`, `RETRIEVAL_MODE` (vector/bm25/hybrid), `RERANKER_ENABLED`, `CACHE_ENABLED`, `CHUNK_STRATEGY` (fixed/legal). Ngọc làm màn hình + lưu; Khánh đọc qua `settings`. | ⏳ |
| 4.6 | CN13: Ngọc viết module tra/ghi cache; Khánh gọi ở bước (4) và (10) của `rag_chain`. Giao diện hàm chốt sau. | ⏳ |
| 4.7 | `messages.rewritten_question`: pipeline trả câu đã viết lại để Ngọc lưu. | ⏳ |

## 5. Cần Khánh quyết / cung cấp
| # | Câu hỏi | Trạng thái |
|---|---|---|
| 5.1 | Quyển không có `chunks.metadata` (`parent_id`, `parent_text`, `heading`, `chunk_type`…). Giữ parent-child (Ngọc bổ sung cột vào quyển) hay bỏ cho khớp quyển? | ⏳ |
| 5.2 | Tên **phòng ban phụ trách** và kênh liên hệ thật cho 6 nhóm tri thức (migration tạo 6 nhóm, `department` đang để trống). Nhóm nào là **nhóm mặc định**? | ⏳ |
| 5.3 | Giá trị `status` tài liệu sẽ theo quyển: `processing`, `needs_review`, `active`, `superseded`, `deleted` (code đang dùng `parsed`). Chỗ nào trong ingestion phụ thuộc `parsed` cần đổi cùng Ngọc khi làm CN07. | ⏳ |

## 6. Lịch
| Mốc | Nội dung |
|---|---|
| `0010` | Đổi tên + thêm cột (không vỡ code) — Ngọc |
| `0011` | Bảng mới: `audiences`, `feedback`, `answer_cache`, `answer_cache_sources`, `suggested_questions` — Ngọc |
| `0012+` | Siết NOT NULL/CHECK, UUID, xóa cột thừa — sau khi Khánh điền xong mục 3 |

## 7. Bàn giao theo giai đoạn
### GĐ2 — `0011_bang_moi_theo_quyen` (Ngọc, 2026-11-26)
- Bảng mới: `audiences`, `feedback`, `answer_cache`, `answer_cache_sources`, `suggested_questions` (đúng `2.6-csdl.sql`, khóa chính tạm `String`).
- ORM mới trong `app/db/models.py`: `Audience`, `Feedback`, `AnswerCache`, `AnswerCacheSource`, `SuggestedQuestion`; quan hệ `Message.feedback`, `AnswerCache.sources`.
- Ràng buộc thêm trên bảng cũ: `chunks` có `uq_chunks_id_document (id, document_id)` — đích FK ghép của `audiences`; `uq_knowledge_groups_default` (tối đa một nhóm mặc định).
- Chỉ mục thêm: `ix_documents_group_status`, `ix_documents_expiry`, `uq_documents_supersedes`, `ix_documents_uploaded_by`, `ix_messages_status_time`.
- Lõi RAG: chưa phải sửa gì. Khi làm QT4 thì đọc `audiences` (dòng `chunk_id` rỗng = áp dụng cả tài liệu; `cohort`/`major` rỗng = mọi khóa/ngành).
- Test: upgrade → downgrade → upgrade trên bản copy DB ✅; `alembic check` chỉ lệch chỉ mục HNSW có sẵn; `pytest` 1708 passed, 24 skipped.

### GĐ3b — Hợp đồng pipeline RAG (Ngọc làm thay, 2026-11-26)
- `RagChain` tách 2 pha (`app/generation/rag_chain.py`):
  - `prepare_query(question, history, budget, user_context) -> PreparedQuery` — guardrail → sửa câu → viết lại. `PreparedQuery.answer_status` = `None` (được truy xuất) | `out_of_scope` | `injection`.
  - `iter_answer_context(prepared, top_k, dataset_ids, budget)` — multi-query → truy xuất → rerank → gate; event cuối `{"result": ...}`.
  - `iter_retrieve_context` / `retrieve_context` / `answer` giữ nguyên, nay gộp 2 pha; `result` thêm `rewritten_query`, `answer_status` (`None` khi đủ căn cứ, chờ bước kiểm sau sinh; `no_context`; trạng thái chặn).
  - `UserContext(cohort, major)` được truyền vào và ghi `retrieval_debug.user_context`; **chưa lọc theo `audiences`** — Khánh làm QT4 trong `Retriever`.
- Cờ Bảng 2.25 trong `Settings` (lưu `app_config_overrides`, `GET/PUT /config` mục `experiment`): `NORMALIZATION_ENABLED` (tắt = không sửa câu, không mở rộng viết tắt), `FOLLOW_UP_REWRITE_ENABLED` (tắt = không đưa lịch sử vào rewrite), `RETRIEVAL_MODE` (đã có tác dụng trong `Retriever.retrieve`), `RERANKER_ENABLED`, `CACHE_ENABLED`, `CHUNK_STRATEGY` (**mới đọc, chưa lọc** — Khánh lọc `chunks.chunk_strategy` khi có bộ `fixed`). Thêm `CACHE_TTL_DAYS`, `RELATED_QUESTIONS_COUNT`.
- `VietnameseQueryRewriter.rewrite(..., normalize=True)`: rag_chain chỉ truyền `normalize=False` khi tắt cờ.
- QT3 (`app/retrieval/validity.py`): bỏ tài liệu `superseded`/`deleted` và quá `expiry_date` (giờ VN) ở cả vector (`pgvector_store`, chỉ đi đường join khi có tài liệu hết hiệu lực) và BM25 (SQL lọc status; hạn xét lúc tìm). Đổi status tài liệu thì phải `invalidate_bm25_cache()`.
- Nguồn trích dẫn (`public_citations`) thêm `chunk_id`, `document_id`, `excerpt`; API gắn thêm `document_title`, `issued_date`.
- Bộ kiểm soát câu trả lời `app/generation/answer_control.py`:
  - QT1 `classify_answer`: không còn `[n]` hợp lệ → event stream `{"type":"replace","content":...,"answer_status":"no_context"}` trước `done`, lưu câu thay thế. **Đổi hành vi RAG-22**: câu không trích dẫn trước đây được giữ, nay bị thay (đúng QT1 trong quyển).
  - QT2 `no_context_answer(department, contact)`: phòng ban theo nhóm của đoạn điểm cao nhất, không có thì nhóm `is_default`. Ngưỡng gate giữ nguyên — Khánh làm 2 ngưỡng.
  - CN04 `generate_related_questions`: LLM sinh 2–3 câu sau câu `answered`, event `{"type":"related","questions":[...]}`; lỗi thì bỏ qua.
- `messages` được ghi: `rewritten_question` (tin user), `answer_status`, `related_questions`, `latency_ms`, `ttft_ms` (tin assistant); `message_sources.citation_no`.
- Test: `tests/test_answer_contract.py` (14 test); sửa test theo hợp đồng mới (`test_rag_chain`, `test_chat_stream_errors`, `test_legal_metadata`, fake `add_message`). `pytest` 1710 + 14 passed.
- **Chưa đo `eval_retrieval`**: kho tài liệu trên máy Ngọc đang trống. Khánh chạy `eval_retrieval --mode hybrid` + `eval_confidence` trên kho của mình để so với baseline trước khi merge.

### GĐ3c — API backend (Ngọc, 2026-11-26)
- Router mới `app/api/routes_quyen.py` (gắn `/api` trong `main.py`; route công khai khai báo ở `PUBLIC_ROUTES`):
  - CN01: `POST /auth/student-login` (mã SV + mật khẩu), `POST /auth/shell` (ứng dụng vỏ ký HMAC `SHELL_SHARED_SECRET` trên `mã SV|họ tên|timestamp`, hạn `SHELL_TOKEN_MAX_AGE_SECONDS`). Khóa/ngành suy từ mã SV: `B21DCCN567` → `D21` / `CN` (`app/core/student_identity.py`) — **ngành lưu theo mã 2 chữ**, `audiences.major` nhập cùng mã đó. `/auth/me` trả thêm `student_code`, `cohort`, `major`, `role`.
  - Chat bắt buộc đăng nhập (`REQUIRE_LOGIN_FOR_CHAT`, mặc định bật; admin vẫn thử được). Lượt chat mang `UserContext` của sinh viên vào pipeline.
  - CN03 `GET /sources/{chunk_id}` (đoạn gốc + tên văn bản, ngày ban hành, hạn, nguồn). CN04 `GET /suggested-questions`, `POST /suggested-questions/{id}/ask`, admin `GET/POST/PATCH /admin/suggested-questions`. CN06 `POST /messages/{id}/feedback` (mỗi SV 1 đánh giá/câu, gửi lại = sửa). CN09 `GET /admin/feedback` (lọc `rating`, `answer_status`, ngày).
  - CN07 `GET/PATCH /documents/{id}/metadata` (nguồn, `is_official`, `is_scanned`, ngày ban hành/hết hạn, `audiences`); `POST /documents/{id}/soft-delete`. CN08 `POST /documents/{id}/supersede {new_document_id}`: bản mới phải `active`, `version+1`, bản cũ `superseded`. Duyệt bản scan = luồng có sẵn: parse → `needs_review` → admin sửa Markdown → `POST /documents/{id}/chunk` → `active`.
  - QT2 `GET/PATCH /knowledge-groups/{id}` (`department`, `contact`, `is_default` — tối đa 1 nhóm). CN13 `GET /admin/cache`, `POST /admin/cache/clear`.
- CN13 `app/cache/answer_cache.py`: khóa = sha256(câu viết lại chuẩn hóa + khóa + ngành); chỉ dùng khi SV có đủ khóa/ngành và `CACHE_ENABLED`; ghi khi `answered`, có nguồn, `cache_epoch` các nhóm nguồn không đổi từ lúc truy xuất; `expires_at = min(+CACHE_TTL_DAYS, 00:00 ngày sau hạn sớm nhất của nguồn, giờ VN)`. Trúng đệm: event `step` `cache`, `done.from_cache = true`, `messages.from_cache = true`.
- Hủy đệm (QT6) tự động khi: sửa metadata, xóa mềm, thay phiên bản, chia đoạn lại (`replace_document_chunks`), xóa/chuyển tài liệu, bật/tắt hoặc xóa nhóm, nạp lại cả kho.
- Migration `0012`: `documents.status` `parsed` → `needs_review` (code, test BE và `frontend/src/lib/documentStatus.js` đã đổi theo).
- Script: `scripts/create_student.py`, `scripts/seed_suggested_questions.py` (vd. `tests/fixtures/ptit_faq.json`), `scripts/cleanup_legacy_users.py` (mặc định chỉ đếm, `--yes` mới xóa — **chưa chạy**).
- Test: `tests/test_quyen_api.py` (14 test, có luồng stream trượt → ghi đệm → trúng đệm).

### GĐ5 — `0013_siet_luoc_do_theo_quyen` (Ngọc, 2026-11-26)
- CHECK theo quyển: `ck_documents_status`, `ck_documents_dates`, `ck_chunks_strategy`, `ck_chunks_offsets`, `ck_messages_role`, `ck_messages_answer_status`, `ck_users_auth_source`, `ck_users_role`, `ck_model_profiles_kind`.
- NOT NULL `documents.file_name` (mặc định lấy tên tệp từ `storage_path`), `documents.issued_date` (mặc định ngày nạp, giờ VN).
- Đổi tên chỉ mục: `ix_conversations_user`, `ix_messages_conversation`, `ix_message_sources_message`, thêm `ix_message_sources_chunk`; `idx_chunks_embedding_hnsw` → `ix_chunks_embedding_hnsw` (nay khai báo trong ORM, `alembic check` sạch hoàn toàn); bỏ `idx_documents_group_id`, `idx_chunks_document_id` (trùng `ix_documents_group_status`, `uq_chunks_position`).
- **Chưa siết, chờ việc khác:** khóa chính UUID (id đoạn đang là `docid::chunk-n`, dùng trong parent-child — đổi cần Khánh đổi cách sinh id); FK `conversations.user_id → users` (còn hội thoại ẩn danh + đăng nhập email tới khi FE GĐ4 bỏ); NOT NULL `chunks.start_offset/end_offset`, `documents.source`, `uploaded_by`; xóa cột kỹ thuật ngoài quyển.
- Khánh: khi Khánh ghi `start_offset/end_offset` phải thỏa `ck_chunks_offsets` (`start >= 0`, `end > start`).
