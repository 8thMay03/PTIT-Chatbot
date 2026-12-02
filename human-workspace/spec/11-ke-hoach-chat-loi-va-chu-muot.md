# Plan 11 — Lỗi LLM hiện đúng thẻ lỗi, chat không lỗi 500 khi thiếu phiên SV, chữ trả lời chạy mượt

> **Trạng thái: Đã duyệt** (user, 2026-12-01: "ok viết plan 11 đi").
> Lập 2026-12-01 (Claude Code). Nhánh `feat/schema-theo-quyen`, chưa commit. Antigravity code, làm **liền một lượt** B1 → B6, điền Tiến độ sau từng bước, xong báo user để Claude Code review.
> Không sửa prompt LLM. Không thêm chức năng ngoài quyển. Không xóa file. B1 chạm `generation/llm.py` (phần CN14 của Khánh): chỉ đổi đường lỗi, không đổi cách sinh câu trả lời khi LLM chạy bình thường.

## Bối cảnh (đã investigate, 2026-12-01)
1. **LLM lỗi vẫn ra câu "trả lời".** Gemini 503 / Ollama không kết nối → `stream_answer_deltas_with_llm` (`backend/app/generation/llm.py:131-137`) và `answer_with_llm` (`llm.py:79-81`) trả `_extractive_answer(..., FALLBACK_UNAVAILABLE)`: 3 đoạn tài liệu thô. Đoạn có `[n]` nên `classify_answer` cho `ANSWERED` → UI hiện như câu trả lời thật (Áp dụng cho, 👍/👎) và **bị ghi đệm 7 ngày** (`routes.py:2025`). Spec 09 mục 6 + board M8: lỗi LLM phải hiện thẻ lỗi + "Thử lại", không có đoạn thay thế.
2. **Chữ đậm trong câu dự phòng.** `_extractive_answer` gộp dòng rồi thêm `- `: đoạn bắt đầu `##### Điều 6…` thành `<li><h5>…</h5></li>` (đã kiểm DOM) → cả đoạn đậm.
3. **Lỗi 500 khi hỏi.** `_open_chat_turn` (`routes.py:1636-1650`) cho request có cookie admin đi qua dù không có phiên SV → owner `anon:<hash>` → `INSERT conversations` vi phạm `fk_conversations_user` → 500. Xảy ra khi admin đã đăng nhập cùng trình duyệt và cookie SV hết hiệu lực (ví dụ `USER_SESSION_SECRET` trống → khóa ngẫu nhiên mỗi lần backend khởi động, `core/user_auth.py:60`). Admin v2 không có màn chat (A1–A8).
4. **Chữ trả lời giật cục.** Đo bằng Playwright mỗi 50 ms (qwen2.5:3b CPU, ~40 ký tự/s, mỗi gói 3–5 ký tự): số ký tự hiện ≈ số ký tự nhận suốt lượt, đứng yên 50–200 ms giữa các từ. `useSmoothText.ts` chạy cố định `CHARS_PER_FRAME_BASE = 3` (~180 ký tự/s) → xả hết bộ đệm ngay rồi chờ gói sau; còn giữ cả từ dở (`snapToWordBoundary` với `allowPartialTail=false`) nên hiện theo cụm từ. `useEffect` phụ thuộc `text` → mỗi gói mạng hủy và tạo lại vòng `requestAnimationFrame`. Khung trả lời tụt 38 px đúng lúc chữ đầu hiện (skeleton 72 px + "Đã tìm N đoạn" thu gọn cùng lúc). Con trỏ `▍` nằm ở dòng riêng dưới đoạn chữ (span sau các block `div`), không ở cuối chữ.

## Quyết định đã chốt
1. LLM **đã cấu hình nhưng lỗi** (trước hay sau token đầu) → `answer_status = error`, không trả đoạn thay thế, không ghi đệm; client nhận event `error` (đã có `_chat_error_event`) → thẻ lỗi M8 + "Thử lại".
2. LLM **chưa cấu hình** (`FALLBACK_NOT_CONFIGURED`, chế độ dev/eval) giữ trả đoạn trích, nhưng bỏ ký hiệu Markdown đầu dòng (`#`, `>`, `-`, `*`, `1.`) trước khi ghép và **không ghi đệm**.
3. Hỏi đáp chỉ cho phiên sinh viên: không còn ngoại lệ cookie admin trong `_open_chat_turn` → thiếu phiên SV trả **401** (`CHAT_LOGIN_REQUIRED_DETAIL`). Giữ ngoại lệ admin ở các API chỉ đọc (`routes_quyen._require_chat_identity`).
4. Hiện chữ theo **tốc độ đến thực tế** + bộ đệm trễ ~200 ms (cách Claude/ChatGPT làm), không theo số ký tự cố định mỗi khung hình. Giữ nguyên các quy tắc còn lại của spec 09 mục "Hiển thị câu trả lời mượt" (không lộ `**`, không cắt `[n`, xả ≤ 280 ms khi `done`, cache ~560 ms, reduced-motion).

## Các bước
### B1. BE — lỗi LLM không trả câu dự phòng (`backend/app/generation/llm.py`, `backend/app/api/routes.py`)
- `stream_answer_deltas_with_llm`: nhánh `emitted == 0` (dòng 131-137) **raise `LLMStreamError`** như nhánh sau token (giữ log warning, chỉ tên lớp + mã HTTP). `routes.py:1954` đã bắt `LLMStreamError` → `answer_status = ERROR`, lưu message, phát event `error` — kiểm lại đường này khi `state.deltas` rỗng (answer rỗng, không gọi `classify_answer`, không sinh câu hỏi liên quan).
- `answer_with_llm` (POST `/chat`): lỗi provider → raise (bỏ `return _extractive_answer(..., FALLBACK_UNAVAILABLE)`); `routes.py:1784` đã bắt → lưu `ERROR` + 503 chung.
- Bỏ `FALLBACK_UNAVAILABLE` khỏi `_FALLBACK_INTROS` nếu không còn nơi dùng (grep cả `scripts/`, `tests/`).
- Grep mọi chỗ gọi `answer_with_llm` / `stream_answer_with_llm` / `stream_answer_deltas_with_llm` ngoài `routes.py` (`rag_chain.py`, `scripts/evaluate*.py`, `scripts/load_chat_stream.py`…): nơi nào đang dựa vào câu dự phòng thì bắt lỗi tại chỗ (eval ghi câu đó là lỗi), ghi rõ trong Tiến độ.
### B2. BE — câu "chưa cấu hình LLM" sạch Markdown, không vào đệm
- `_extractive_answer`: với mỗi dòng của đoạn, bỏ tiền tố `^\s{0,3}(#{1,6}\s+|>\s*|[-*+]\s+|\d+[.)]\s+)` rồi mới gộp; giữ `[n]` cuối.
- Thêm hàm `is_extractive_fallback(answer: str) -> bool` (so tiền tố `_FALLBACK_INTROS[FALLBACK_NOT_CONFIGURED]`); `routes.py:2025` và đường `/chat` không gọi `_store_cached_answer` khi hàm trả True.
### B3. BE — thiếu phiên SV trả 401, không 500 (`backend/app/api/routes.py`)
- `_open_chat_turn`: bỏ điều kiện `and not _is_admin_request(http_request)` ở khối `require_login_for_chat`. Grep `_is_admin_request` các chỗ khác giữ nguyên (rate limit…).
- Grep FE admin (`frontend/src/admin/**`) xác nhận không gọi `/chat` hay `/chat/stream`; nếu có thì ghi Câu hỏi cho Claude Code, không tự đổi.
- FE: kiểm `useChat.ts` (dòng ~220, ~308) nhận 401 từ `/chat/stream` → `onUnauthorized()` → về màn đăng nhập (M1/W1), không hiện thẻ lỗi.
### B4. FE — hiện chữ theo tốc độ đến (`frontend/src/chat/useSmoothText.ts`)
- **Một vòng `requestAnimationFrame` duy nhất** sống suốt lượt stream; đọc `text`, `isStreaming` qua ref. `useEffect` không phụ thuộc `text` nữa (chỉ bắt đầu/kết thúc theo `isStreaming`/mode).
- **Ước lượng tốc độ đến**: mỗi khi `text` dài thêm, ghi `(thời điểm, độ dài)`; tốc độ = EMA (α ≈ 0.3) của ký tự/giây trên cửa sổ ~1 s.
- **Tốc độ hiện** = tốc độ đến + `(backlog − mục tiêu) / 0.5 s`, mục tiêu backlog = tốc độ đến × 0.2 s (tối thiểu 6 ký tự); kẹp trong [20, 1500] ký tự/s. Cộng dồn phần lẻ ký tự giữa các khung hình (không làm tròn mất).
- **Khởi động**: chưa hiện cho tới khi có ≥ 12 ký tự hoặc đã chờ 150 ms từ gói đầu.
- **Ranh giới**: khi tốc độ hiện < 120 ký tự/s, hiện **từng ký tự** (không giữ cả từ), chỉ không cắt giữa ký tự gốc và dấu tổ hợp `\p{M}`; ≥ 120 ký tự/s dùng `snapToWordBoundary` như hiện tại. Giữ chặn `[n` dở, `**` dở (`stabilizeMarkdown`).
- `done` (xả ≤ 280 ms), cache (~560 ms), reduced-motion: giữ nguyên hành vi.
### B5. FE — khung không nhảy, con trỏ ở cuối chữ (`StreamingMarkdown.tsx`, `AnswerCard.tsx`)
- Chuyển skeleton → chữ: giữ `min-height` 72 px tới khi chữ cao hơn; dòng "Đã tìm N đoạn" thu gọn bằng `motion` (`layout` / animate `height`) trong 180 ms, không đổi chiều cao tức thời.
- Trong lúc stream, chiều cao khối trả lời **không giảm** (đã có `peakHeightRef` — sửa để áp cả cho phần đầu thẻ).
- Con trỏ `▍` chèn **vào cuối phần tử chữ cuối** của block cuối (ví dụ thêm `<span class="v2-cursor">` trước thẻ đóng của `p`/`li` cuối trong HTML đã render, sau DOMPurify), không phải span đứng riêng sau các block.
- Tự cuộn: chỉ cuộn khi phần cuối chữ vượt mép dưới vùng nhìn; dùng `scrollTo({ top, behavior: "auto" })` một lần mỗi khung hình tối đa.
### B6. FE — thẻ lỗi khi LLM lỗi trước chữ đầu (`AnswerCard.tsx`, `useChat.ts`)
- Event `error` khi chưa có `delta` → thẻ lỗi M8 (đỏ, "Thử lại"), không skeleton treo, không "Áp dụng cho", không 👍/👎, không "Hỏi tiếp". Lịch sử tải lại (`answer_status = error`, answer rỗng) hiện cùng thẻ đó.
- Event `error` sau khi đã có chữ: giữ chữ đã hiện + thẻ lỗi nhỏ "Câu trả lời bị gián đoạn" + "Thử lại" (đúng chú thích `routes.py:2031`).

## File sẽ sửa
- BE: `backend/app/generation/llm.py`, `backend/app/api/routes.py`; test trong `backend/tests/` (`test_chat_stream_errors.py`, `test_rag_chain.py`, file khác nếu đang assert câu dự phòng).
- FE: `frontend/src/chat/useSmoothText.ts`, `StreamingMarkdown.tsx`, `AnswerCard.tsx`, `useChat.ts` (nếu cần) + test cùng thư mục.

## Cách test
1. BE: `cd backend; pytest tests/test_chat_stream_errors.py tests/test_rag_chain.py tests/test_quyen_api.py` + toàn bộ `pytest` nếu máy chạy được (ghi số pass/fail thật). Thêm test:
   - provider ném lỗi trước token → stream có event `error`, message lưu `answer_status = error`, **không** có bản ghi đệm;
   - LLM chưa cấu hình → câu trích không chứa `#`, không ghi đệm;
   - cookie admin + không phiên SV → `/chat/stream` trả 401, không tạo hội thoại.
2. FE: `npm run typecheck`, `npx vitest run`, `npm run build`, `npm run check:bundle`. Thêm test `useSmoothText` với fake timers + rAF giả:
   - gói 4 ký tự mỗi 100 ms (40 ký tự/s) trong 3 s: sau khởi động, **không có quá 3 khung hình liên tiếp** đứng yên khi backlog > 0; độ trễ hiện so với nhận ≤ 400 ms;
   - gói 60 ký tự mỗi 50 ms: không tụt quá 0.5 s so với dữ liệu nhận;
   - `done` giữa chừng: hiện hết ≤ 280 ms; reduced-motion: hiện theo đoạn.
   - Test `StreamingMarkdown`: con trỏ nằm trong phần tử chữ cuối.
3. Thử tay: `PTIT_AUTO_INGEST=false docker compose up -d`, LLM Ollama `qwen2.5:3b`; hỏi 1 câu mới → chữ chạy đều; giả lập LLM lỗi bằng cách đổi tạm `OPENAI_COMPATIBLE_MODEL` thành tên không tồn tại rồi `up -d backend` → thẻ lỗi M8; trả lại tên đúng, hỏi lại câu đó → LLM trả lời thật (không lấy câu lỗi từ đệm).

## Tiêu chí xong
- Không còn câu "Mô hình ngôn ngữ đang tạm thời gặp sự cố…" ở bất kỳ đường nào; LLM lỗi → thẻ lỗi M8; không bản ghi đệm nào có câu dự phòng.
- `/chat/stream` không trả 500 khi thiếu phiên SV.
- Đo lại bằng Playwright (Claude Code làm khi review, mẫu 50 ms): không có quãng đứng yên ≥ 150 ms khi còn chữ chờ hiện; không lần nào chiều cao khối trả lời giảm trong lúc stream; con trỏ cùng dòng với chữ cuối.
- Toàn bộ test cũ + mới pass; build, `check:bundle` đạt.

## Tiến độ
| Bước | Trạng thái |
|---|---|
| B1 | ✅ xong: bỏ `FALLBACK_UNAVAILABLE` trong [llm.py](file:///C:/Users/Admin/personal/PTIT-Chatbot/backend/app/generation/llm.py); `answer_with_llm` và `stream_answer_deltas_with_llm` (kể cả `emitted == 0`) raise lỗi thay vì trả đoạn trích; [routes.py](file:///C:/Users/Admin/personal/PTIT-Chatbot/backend/app/api/routes.py) xóa `sources` khi stream lỗi trước chữ đầu và không ghi đệm (`evaluate.py`/`evaluate_ragas.py` đã có `try/except`). Test: `pytest` 7 tệp (`test_chat_stream_errors.py`, `test_rag_chain.py`, `test_quyen_api.py`, `test_chat_error_privacy.py`, `test_llm_budget.py`, `test_llm_providers.py`, `test_prompts.py`) -> **112 passed** |
| B2 | ✅ xong: `_clean_extractive_lines` bỏ tiền tố `#`, `>`, `-`/`*`/`+`, `1.` từng dòng trước khi ghép trong [llm.py](file:///C:/Users/Admin/personal/PTIT-Chatbot/backend/app/generation/llm.py); thêm `is_extractive_fallback` chặn `_store_cached_answer` ở [routes.py](file:///C:/Users/Admin/personal/PTIT-Chatbot/backend/app/api/routes.py); bổ sung test [test_prompts.py](file:///C:/Users/Admin/personal/PTIT-Chatbot/backend/tests/test_prompts.py) và [test_chat_error_privacy.py](file:///C:/Users/Admin/personal/PTIT-Chatbot/backend/tests/test_chat_error_privacy.py) -> **114 passed** (7 tệp) |
| B3 | ✅ xong: bỏ ngoại lệ `_is_admin_request` trong `_open_chat_turn` ở [routes.py](file:///C:/Users/Admin/personal/PTIT-Chatbot/backend/app/api/routes.py) (giữ cho rate limit & API đọc); xác nhận `src/admin/**` không gọi `/chat`; [useChat.ts](file:///C:/Users/Admin/personal/PTIT-Chatbot/frontend/src/chat/useChat.ts) xử lý 401 gọi `onUnauthorized()` → màn đăng nhập; thêm test cookie admin không phiên SV bị 401 ở [test_quyen_api.py](file:///C:/Users/Admin/personal/PTIT-Chatbot/backend/tests/test_quyen_api.py) -> **86 passed** (6 tệp) |
| B4 | ✅ xong: viết lại [useSmoothText.ts](file:///C:/Users/Admin/personal/PTIT-Chatbot/frontend/src/chat/useSmoothText.ts) 1 vòng `rAF` đọc qua ref (không phụ thuộc `text`), EMA (α=0.3) trên cửa sổ 1 s, mục tiêu trễ 0.2 s, tốc độ `[20, 1500]` cộng dồn phần lẻ, khởi động 12 ký tự / 150 ms, `<120` ký tự/s từng ký tự giữ dấu `\p{M}`, thêm test fake timer 40 & 1200 ký tự/s trong [StreamingMarkdown.test.tsx](file:///C:/Users/Admin/personal/PTIT-Chatbot/frontend/src/chat/StreamingMarkdown.test.tsx); `typecheck` ✅, `vitest` 63 file / 475 pass, `build` 6.28s, `check:bundle` đạt |
| B5 | ✅ xong: bọc khối bước bằng wrapper zero-padding thu gọn 180 ms tránh tụt 38 px và khóa chiều cao tối đa qua `useLayoutEffect` trên `AnswerCard`/`StreamingMarkdown`; thêm `injectStreamingCursor` đặt `<span class="v2-cursor">` vào cuối phần tử chữ cuối (`p`/`li`/`h1..h6`/`td`/`code`), và chỉ `scrollTo({ behavior: "auto" })` tối đa 1 lần/khung khi vượt mép dưới; thêm test [StreamingMarkdown.test.tsx](file:///C:/Users/Admin/personal/PTIT-Chatbot/frontend/src/chat/StreamingMarkdown.test.tsx); `typecheck` ✅, `vitest` 63 file / 476 pass, `build` 7.23s, `check:bundle` đạt |
| B6 | ✅ xong: giữ nguyên phần chữ đã stream trong [useChat.ts](file:///C:/Users/Admin/personal/PTIT-Chatbot/frontend/src/chat/useChat.ts) khi lỗi giữa stream hoặc tải lại lịch sử `answer_status="error"` (chưa có chữ thì hiện thẻ lỗi M8, xóa `sources`/`related`); [AnswerCard.tsx](file:///C:/Users/Admin/personal/PTIT-Chatbot/frontend/src/chat/AnswerCard.tsx) tách rõ 2 trạng thái (`!hasAnswerText` → thẻ M8, `hasAnswerText` → chữ dở + `"Câu trả lời bị gián đoạn"` + `"Thử lại"`, bỏ skeleton/`"Áp dụng cho"`/👍👎/`"Hỏi tiếp"`); thêm test trong [AnswerCard.test.tsx](file:///C:/Users/Admin/personal/PTIT-Chatbot/frontend/src/chat/AnswerCard.test.tsx) và [useChat.test.tsx](file:///C:/Users/Admin/personal/PTIT-Chatbot/frontend/src/chat/useChat.test.tsx). Kiểm tra cuối: FE `typecheck` ✅, `vitest` **64 tệp / 480 passed**, `build` 8.35s, `check:bundle` đạt (`chat` 248.28 kB / `admin` 274.33 kB gzip); BE `pytest` 12 tệp tập trung **179 passed** (38.31s) |

## Câu hỏi cho Claude Code
(trống)
