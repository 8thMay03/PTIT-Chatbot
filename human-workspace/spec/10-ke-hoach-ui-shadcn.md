# Plan 10 — Làm lại UI chat + admin bằng shadcn/ui, Sonner, Vaul, Motion

> **Trạng thái: Đã duyệt** (user, 2026-12-01: "duyệt thiết kế, viết plan 10 đi" — thiết kế đã duyệt, plan chạy theo thiết kế đó).
> Lập 2026-12-01 (Claude Code). Nhánh `feat/schema-theo-quyen`, chưa commit. Antigravity code.
> **Nguồn thiết kế (bắt buộc mở trước mỗi màn):** bản xuất 18 board trong repo `documents/chuong-2/ui/v2/boards/` (`.html` chạy được + `.png`, đọc `README.md` ở đó trước) + `human-workspace/spec/09-thiet-ke-lai-ui.md` (rà soát, token, bảng chuyển động, yêu cầu hiển thị mượt, 7 phụ thuộc). Canvas gốc https://claude.ai/artifact/MmJ8fNG5HmoAm3SMdhiAmX chỉ dành cho người (cần đăng nhập) — agent dùng bản xuất.
> **Cách chạy (user, 2026-12-01):** làm **liền một lượt** cả 3 đợt theo thứ tự N1 → N4 → C0 → C9 → A1 → A9, không dừng chờ duyệt giữa các đợt; vẫn điền Tiến độ (kèm kết quả test thật) sau từng bước. Chỉ dừng khi gặp việc ngoài plan (ghi "Câu hỏi cho Claude Code"). Xong hết → báo user để Claude Code review một lần.
> Không thêm chức năng ngoài quyển. Không sửa prompt LLM. Không xóa file (quy định) — file cũ không dùng nữa thì ghi vào mục "Câu hỏi cho Claude Code".

## Mục tiêu
App sinh viên (`src/chat/`) và app quản trị (`src/admin/`) trông và chạy như sản phẩm thật: component gọn, một hệ bo góc, chữ đậm có quy tắc, có toast cho mọi thao tác, chuyển động ở mọi màn (đặc biệt bento), câu trả lời hiện mượt như ChatGPT/Claude — đúng 18 board trên canvas.

## Quyết định đã chốt
1. Giữ màu Calm + đỏ PTIT; token đặt theo tên biến shadcn (`--background`, `--foreground`, `--primary`, `--muted`, `--muted-foreground`, `--border`, `--input`, `--ring`, `--destructive`, `--radius`…), giá trị lấy đúng bảng màu trên board "Nền tảng".
2. Thư viện: **Tailwind CSS v4** (`@tailwindcss/vite`) + **shadcn/ui** (component chép vào `src/components/ui/`) + **sonner** + **vaul** + **motion** (`motion/react`).
3. Font **Be Vietnam Pro** 400/500/600 (`@fontsource/be-vietnam-pro`); bỏ Plus Jakarta Sans khỏi 2 app mới.
4. Bo góc 4 mức: 6 / 8 / 12 / 16 px. Nút cao 32/36 (web), 44 (điện thoại). Icon: `lucide-react` (đã có).
5. Câu hỏi phổ biến dạng **bento** (điện thoại 2 cột, web 4 cột) có chuyển động vào lần lượt.
6. Ảnh trang đăng nhập web: minh họa SVG `documents/chuong-2/ui/v2/login-illustration.svg` → chép thành `src/assets/login-illustration.svg`. CSS mô phỏng của canvas (token, keyframes tham khảo): `documents/chuong-2/ui/v2/ptit-ui.css`.
7. Chỉ làm 2 app mới (`src/chat/`, `src/admin/`). Không sửa các view JS cũ ở gốc `src/` (ChatView, DatasetView, …).

## Đợt 1 — Nền tảng (làm trước, các đợt sau dựa vào)
### N1. Cài đặt
- `npm install tailwindcss @tailwindcss/vite sonner vaul motion @fontsource/be-vietnam-pro class-variance-authority clsx tailwind-merge` (+ các gói Radix mà shadcn CLI tự thêm).
- `vite.config.js`: thêm plugin `tailwindcss()` và alias `@` → `src`. `tsconfig.json`: `"baseUrl": "."`, `"paths": {"@/*": ["src/*"]}`; thêm `src/components`, `src/lib/utils.ts`, `src/assets` vào `include`.
- `npx shadcn@latest init` (style new-york, base color neutral, CSS variables). Sau đó `npx shadcn@latest add button input label textarea select badge card tabs table switch toggle-group dialog sheet popover tooltip dropdown-menu skeleton separator command scroll-area calendar sonner`.
### N2. Token + font
- Tạo `src/ui/theme.css` (import Tailwind, `@theme inline` map biến shadcn). Giá trị màu, bo góc, bóng **nhập vào hệ token 2 tầng sẵn có** `src/styles/tokens.css` (primitive → semantic): thêm primitive còn thiếu, trỏ biến shadcn vào semantic. Không tạo hệ song song, sửa bằng Edit (learn.md 26/11).
- `chat/main.tsx`, `admin/main.tsx`: import `@fontsource/be-vietnam-pro/{400,500,600}.css` + `../ui/theme.css`; bỏ `../ui/calm.css` ở màn nào đã chuyển xong (giữ tới khi hết màn dùng nó).
- Quy tắc chữ đậm: chỉ `h1–h3` và `<strong>` trong câu trả lời ở 600; danh sách, trích đoạn, nhãn 400–500.
### N3. Component dùng chung (`src/components/app/`)
- `Toaster` (sonner): web góc dưới phải, điện thoại trên cùng; lỗi không tự tắt, thành công 4s. Hàm `notify.success/error/loading/promise` trong `src/lib/notify.ts`.
- `StatusBadge` (đang hiệu lực / chờ kiểm tra / đang xử lý / đã bị thay thế / lỗi / hết hạn), `GroupBadge` (5 nhóm + FAQ, màu theo board Nền tảng).
- `CiteChip` (số trích dẫn 18px; `on`; popover xem nhanh trên web), `EmptyState`, `ErrorAlert` (hiện thông điệp BE nguyên văn + hướng dẫn chung — learn.md 01/12).
- `motion.ts`: preset `rise` (0,75s), `riseSm` (0,45s), `fade` (0,42s), `stagger(0.09)`, spring `{stiffness: 180, damping: 22}` — user muốn chậm hơn bản đầu ≈ ×1,4, lấy đúng số trong bảng spec 09; mọi preset tôn trọng `useReducedMotion()` (chỉ fade 80ms).
### N4. Hiển thị câu trả lời mượt — `src/chat/StreamingMarkdown.tsx` + `src/chat/useSmoothText.ts`
Theo đúng mục "Hiển thị câu trả lời mượt" trong spec 09:
- `delta` chỉ đẩy vào bộ đệm; vòng `requestAnimationFrame` nhả chữ theo ranh giới từ, tốc độ thích ứng (2–4 ký tự/khung, tăng khi đệm > 200), `done` → nhả hết ≤ 300ms. Câu từ đệm (`from_cache`) cũng nhả ~600ms.
- Markdown parse theo khối đã đóng; phần chưa đóng (`**`, `[1`) hiện chữ thường; chip `[n]` chỉ khi đủ `]`. Giữ `renderMarkdownHtml` + DOMPurify hiện có (`src/lib/markdown`).
- Cụm mới fade 100ms; **chữ trả lời và các phần sau `done` giữ tốc độ nhanh như Claude/Gemini — không áp hệ số chậm ×1,4** (user 2026-12-01); con trỏ ▍ primary, mất khi `done`; giữ chiều cao tối thiểu từ lúc skeleton (không nhảy bố cục).
- Tự cuộn khi đang ở cuối; người dùng cuộn lên → dừng + nút "Xuống cuối".
- Test đơn vị: tách từ không cắt giữa từ có dấu; không bao giờ lộ `**`; `done` xả hết bộ đệm; reduced-motion hiện theo đoạn.

### N5. Sửa `check:bundle` cho 2 entry (thêm 2026-12-01, trả lời câu hỏi 2)
- `frontend/scripts/check-bundle.mjs`: kiểm JS tải ban đầu của chat không chứa `src/admin/**` và ngược lại; bỏ kiểm 5 module của entry cũ `src/main.jsx`.

## Đợt 2 — App sinh viên (`src/chat/`)
Mỗi màn: mở đúng board, liệt kê phần tử + nguồn quyển (cột "Nguồn" bảng spec 09), làm đúng chuyển động trong bảng "Chuyển động cho mọi màn".
| Bước | Board | File chính | Ghi chú |
|---|---|---|---|
| C0 | — | `src/assets/login-illustration.svg` | Chép từ `documents/chuong-2/ui/v2/login-illustration.svg` (bản gốc ảnh trên board W1) |
| C1 | M1, W1 | `LoginPage.tsx` | Web chia đôi (ảnh + giới thiệu + 3 giá trị / form 360px); điện thoại 1 cột; lỗi đăng nhập rung ô sai |
| C2 | M2, W1b | `ChatApp.tsx`, `Panels.tsx` (+ `SuggestedBento.tsx` mới) | Bento: điện thoại 2 cột (ô 1 rộng 2, ô 2 cao 2…), web 4 cột; stagger; hover/tap; bấm ô → `layoutId` thành tin nhắn SV. Ô lấy từ `GET /suggested-questions` (nhóm → màu + icon) |
| C3 | M3 | `AnswerCard.tsx`, `useChat.ts` | Khung bước từ event `step` (✓ / spinner), thu gọn "Đã tìm N đoạn" khi có chữ đầu; dùng `StreamingMarkdown` |
| C4 | M4, W2 | `AnswerCard.tsx` | Sau `done`: "Áp dụng cho" (xem P2), danh sách nguồn gọn, khuyến cáo đối chiếu, 👍/👎 (toast), "Hỏi tiếp" — vào lần lượt 40ms |
| C5 | M5, W2 | `Sources.tsx` | Điện thoại: `vaul` Drawer snap 50%/92%; web: panel phải 380px trượt vào. Thẻ nguồn: tên văn bản (không phải tên tệp — P1), Điều, badge chính thức/ban hành/nguồn, trích đoạn **bỏ ký hiệu Markdown** và tách Khoản; tô vàng chỉ khi biết Khoản (P3) |
| C6 | M6 | `Sources.tsx` (`SourceView`) | Cả Điều + Chương; banner "đã được thay thế" (UC03 4a); nút "Mở tệp gốc" |
| C7 | M7, M8 | `AnswerCard.tsx` | 3 kiểu thông báo theo `answer_status` (out_of_scope, injection, no_context + phòng ban/liên hệ, error + Thử lại); toast mất mạng; sheet góp ý (`vaul`) |
| C8 | W2 | `ChatApp.tsx` | Sidebar lịch sử 260px (nhóm Hôm nay / 7 ngày trước); xóa hội thoại → toast "Hoàn tác"; điện thoại: lịch sử là drawer trái |
| C9 | — | `chat.css` | Gỡ CSS không còn dùng sau khi C1–C8 xong (sửa file, không xóa file) |

## Đợt 3 — App quản trị (`src/admin/`)
| Bước | Board | File chính | Ghi chú |
|---|---|---|---|
| A1 | A1 | `AdminRoot.tsx` (`AdminLogin`) | Thẻ giữa nền chấm; lỗi rõ ràng |
| A2 | — | `AdminRoot.tsx` | Sidebar 232px: nav có số đếm, badge phản hồi, user + đăng xuất |
| A3 | A2 | `DocumentsPage.tsx` | `Table` shadcn; tên văn bản + tên tệp phụ; Tabs trạng thái có số đếm; Select nhóm; hàng vào lần lượt; banner "N tài liệu chờ kiểm tra" |
| A4 | A3 | `UploadPage.tsx`, `ingest.tsx` | Form 3 nhóm (Tệp / Thông tin / Đối tượng); Calendar cho ngày; ToggleGroup khóa; Command multi-select ngành (giữ `majors.ts`, `SourceField`); cột Tiến trình bên phải với bước ✓ pop, spinner, thanh %; giữ toàn bộ hành vi plan 08 (thử lại lập chỉ mục, xóa) |
| A5 | — | `ReviewPage.tsx` | Cùng hệ component; giữ hành vi B6/B7 plan 08 |
| A6 | A5 | `DocumentPage.tsx` | Thẻ thông tin 6 cột; Tabs "Theo Điều, Khoản" / "Chia cố định"; đoạn **render Markdown** (không hiện `#####`); sửa thông tin trong `Sheet`; xóa trong `Dialog` xác nhận + toast |
| A7 | A7 | `FeedbackPage.tsx` | Danh sách trái + chi tiết phải trượt vào; góp ý nổi bật; câu trả lời render Markdown, thu gọn "Xem đầy đủ"; nút "Tải lên tài liệu bổ sung" → `paths.upload` |
| A8 | A8 | `ConfigPage.tsx` | Danh sách cài đặt (Switch / ToggleGroup) + thẻ Mô hình; thanh "N thay đổi chưa lưu" trượt lên; lưu → toast |
| A9 | — | `admin-app.css` | Gỡ CSS không còn dùng |

## Phụ thuộc ngoài UI (từ spec 09)
- **P1 Tên văn bản:** UI A4 nhắc "dùng tên chính thức"; không sửa dữ liệu cũ.
- **P2 "Áp dụng cho" + "Văn bản chính thức" trong nguồn:** hiện `sources[]` chưa có `is_official`, `audiences`. Bước **C4a (BE, nhỏ)**: thêm `is_official` và `audiences` cấp tài liệu vào từng phần tử `sources[]` của `done` và của `GET /conversations/{id}` + test; nếu chỗ tạo `sources[]` nằm trong lõi RAG (`generation/citations.py`) → **dừng, ghi Câu hỏi** (vùng của Khánh). FE hiển thị có điều kiện (không có trường thì ẩn).
- **P3 Tô vàng đúng Khoản:** chỉ khi `clauses`/`locator` chỉ ra Khoản; không thì không tô.
- **P4 Tiến trình theo lô, "có thể rời trang":** chưa có luồng nạp nền → A4 hiển thị tiến trình đồng bộ như plan 08, **không** hiện dòng "có thể rời trang" và "lô 2/3".
- **P5 LLM lỗi trả đoạn văn thay thế:** việc của Khánh (mục B checklist 07); C7 chỉ lo hiển thị `answer_status = error`.
- **P6 Phòng ban + liên hệ (QT2):** lấy từ dữ liệu sẵn có trong response; thiếu thì chỉ hiện tên phòng.

## Cách test
1. Mỗi bước: `npm run typecheck`, `npx vitest run` (mốc trước plan: ghi số thật ở dòng N1 Tiến độ), `npm run build`, `npm run check:bundle` (admin vẫn tách chunk).
2. Test hành vi cũ phải qua: các `*.test.tsx` trong `src/admin/` và chat — sửa selector theo markup mới, **không** bỏ kiểm tra hành vi.
3. Test mới: `useSmoothText` (N4), `SuggestedBento` (render đủ ô, bấm gửi đúng câu), toast khi lỗi lưu (A8), Drawer nguồn mở/đóng (C5).
4. Thủ công trên trình duyệt 390 px và 1440 px với dữ liệu thật (`data/test/so-tay-thu-nghiem-v1.docx`, tài khoản `B24DCCN001`): đối chiếu từng board, xem đủ chuyển động trong bảng spec 09, bật "Reduce motion" của hệ điều hành kiểm `useReducedMotion`.
5. Chụp lại toàn bộ màn bằng script Playwright của Claude Code (Claude Code chạy, user cung cấp mật khẩu admin) để review.

## Tiêu chí xong
- 18 board đều có màn tương ứng khớp bố cục, màu, chữ, bo góc; không còn tên tệp làm tên nguồn nếu admin đã nhập tên; không lộ ký hiệu Markdown ở nguồn và admin.
- Mọi thao tác ghi có toast; mọi màn có chuyển động theo bảng spec 09; bento vào lần lượt + `layoutId`.
- Câu trả lời chạy mượt theo N4 (không giật, không lộ `**`, không nhảy bố cục).
- typecheck, vitest, build, check:bundle sạch; không có chức năng ngoài quyển.

## Tiến độ
| Bước | Trạng thái |
|---|---|
| N1 | ✅ Cài npm (`tailwindcss`, `@tailwindcss/vite`, `sonner`, `vaul`, `motion`, `@fontsource/be-vietnam-pro`, `cva`, `clsx`, `tailwind-merge`), sửa `vite.config.js` + `tsconfig.json`, tạo `components.json` + `src/lib/utils.ts` + 23 file `src/components/ui/`. Mốc trước plan: `vitest --maxWorkers=2` 54 files / 440 passed; sau N1: `vitest --maxWorkers=2` 54 files / 440 passed, `typecheck` & `build` sạch (`check:bundle` fail sẵn do `scripts/check-bundle.mjs` kiểm entry cũ `src/main.jsx`) |
| N2 | ✅ Hợp nhất token v2 vào hệ 2 tầng [tokens.css](file:///C:/Users/Admin/personal/PTIT-Chatbot/frontend/src/styles/tokens.css), tạo [theme.css](file:///C:/Users/Admin/personal/PTIT-Chatbot/frontend/src/ui/theme.css), nạp font `Be Vietnam Pro` + `theme.css` trong [chat/main.tsx](file:///C:/Users/Admin/personal/PTIT-Chatbot/frontend/src/chat/main.tsx) và [admin/main.tsx](file:///C:/Users/Admin/personal/PTIT-Chatbot/frontend/src/admin/main.tsx). Kết quả kiểm tra: `typecheck` đạt, `vitest --maxWorkers=2` 54 files / 440 passed, `build` đạt (3.97s, tách font Be Vietnam Pro) |
| N3 | ✅ Tạo [notify.ts](file:///C:/Users/Admin/personal/PTIT-Chatbot/frontend/src/lib/notify.ts) và 8 file trong `src/components/app/` (`motion.ts`, `Toaster.tsx`, `StatusBadge.tsx`, `GroupBadge.tsx`, `CiteChip.tsx`, `EmptyState.tsx`, `ErrorAlert.tsx`, `index.ts`) kèm [app-components.test.tsx](file:///C:/Users/Admin/personal/PTIT-Chatbot/frontend/src/components/app/app-components.test.tsx). Kết quả kiểm tra: `typecheck` đạt, `vitest --maxWorkers=2` 55 files / 447 passed, `build` đạt (6.76s) |
| N4 | ✅ Tạo [useSmoothText.ts](file:///C:/Users/Admin/personal/PTIT-Chatbot/frontend/src/chat/useSmoothText.ts), [StreamingMarkdown.tsx](file:///C:/Users/Admin/personal/PTIT-Chatbot/frontend/src/chat/StreamingMarkdown.tsx) và [StreamingMarkdown.test.tsx](file:///C:/Users/Admin/personal/PTIT-Chatbot/frontend/src/chat/StreamingMarkdown.test.tsx) (cắt ranh giới từ Unicode tiếng Việt, `stabilizeMarkdown` ẩn `**`/`[1` dở, xả khi `done` <= 280ms, cache ~560ms, `reducedMotion` theo đoạn, nút "Xuống cuối"). Kiểm tra: `typecheck` đạt, `vitest --maxWorkers=2` 56 files / 454 passed, `build` đạt (4.77s) |
| N5 | ✅ Cập nhật [check-bundle.mjs](file:///C:/Users/Admin/personal/PTIT-Chatbot/frontend/scripts/check-bundle.mjs) kiểm 2 entry [chat/main.tsx](file:///C:/Users/Admin/personal/PTIT-Chatbot/frontend/src/chat/main.tsx) và [admin/main.tsx](file:///C:/Users/Admin/personal/PTIT-Chatbot/frontend/src/admin/main.tsx) (cấm chéo `src/admin/**` và `src/chat/**`, bỏ kiểm 5 module cũ). Kết quả kiểm tra: `typecheck` đạt, `vitest --maxWorkers=2` 56 files / 454 passed, `build` đạt (4.11s), `check:bundle đạt` (chat 114.39 kB gzip, admin 116.72 kB gzip) |
| C0 | ✅ Sao chép ảnh minh họa từ [login-illustration.svg](file:///C:/Users/Admin/personal/PTIT-Chatbot/documents/chuong-2/ui/v2/login-illustration.svg) sang [login-illustration.svg](file:///C:/Users/Admin/personal/PTIT-Chatbot/frontend/src/assets/login-illustration.svg). Kiểm tra: `typecheck`, `vitest --maxWorkers=2` (56 files / 454 passed), `build` đạt |
| C1 | ✅ Thiết kế lại [LoginPage.tsx](file:///C:/Users/Admin/personal/PTIT-Chatbot/frontend/src/chat/LoginPage.tsx) theo board M1 (điện thoại) và W1 (web chia đôi + minh họa SVG + 3 giá trị), tích hợp `shadcn/ui`, `motion/react` (logo pop, form rise, rung ô sai khi lỗi) và gắn `<Toaster />` trong [ChatRoot.tsx](file:///C:/Users/Admin/personal/PTIT-Chatbot/frontend/src/chat/ChatRoot.tsx), kèm [LoginPage.test.tsx](file:///C:/Users/Admin/personal/PTIT-Chatbot/frontend/src/chat/LoginPage.test.tsx). Kiểm tra: `typecheck` đạt, `vitest --maxWorkers=2` 57 files / 457 passed, `build` đạt (6.68s), `check:bundle đạt` (chat 214.20 kB gzip, admin 116.98 kB gzip) |
| C2 | ✅ Tạo [SuggestedBento.tsx](file:///C:/Users/Admin/personal/PTIT-Chatbot/frontend/src/chat/SuggestedBento.tsx) (bento 2 cột M2 / 4 cột W1b, ánh xạ màu/icon theo nhóm tri thức, stagger + spring + hover/tap + `layoutId` nối sang bong bóng tin nhắn), cập nhật [Panels.tsx](file:///C:/Users/Admin/personal/PTIT-Chatbot/frontend/src/chat/Panels.tsx), [useChat.ts](file:///C:/Users/Admin/personal/PTIT-Chatbot/frontend/src/chat/useChat.ts), [ChatApp.tsx](file:///C:/Users/Admin/personal/PTIT-Chatbot/frontend/src/chat/ChatApp.tsx) với `<LayoutGroup>`, kèm [SuggestedBento.test.tsx](file:///C:/Users/Admin/personal/PTIT-Chatbot/frontend/src/chat/SuggestedBento.test.tsx). Kiểm tra: `typecheck` đạt, `vitest --maxWorkers=2` 58 files / 459 passed, `build` đạt (6.60s), `check:bundle đạt` (chat 216.54 kB gzip, admin 116.98 kB gzip) |
| C3 | ✅ Cập nhật [useChat.ts](file:///C:/Users/Admin/personal/PTIT-Chatbot/frontend/src/chat/useChat.ts) nhận event `step` và `from_cache`, cập nhật [AnswerCard.tsx](file:///C:/Users/Admin/personal/PTIT-Chatbot/frontend/src/chat/AnswerCard.tsx) với khung bước xử lý (`✓` / spinner, tự thu gọn `"Đã tìm N đoạn"` khi có chữ đầu) + `<StreamingMarkdown />`, nối `scrollContainerRef` trong [ChatApp.tsx](file:///C:/Users/Admin/personal/PTIT-Chatbot/frontend/src/chat/ChatApp.tsx), kèm [AnswerCard.test.tsx](file:///C:/Users/Admin/personal/PTIT-Chatbot/frontend/src/chat/AnswerCard.test.tsx). Kiểm tra: `typecheck` đạt, `vitest --maxWorkers=2` 59 files / 460 passed, `build` đạt (7.32s), `check:bundle đạt` (chat 222.26 kB gzip, admin 116.98 kB gzip) |
| C4 (+C4a) | ✅ Hoàn thành cả C4a (BE + kiểu TS) và C4 (UI): `AnswerCard` hiện `"Áp dụng cho"` có điều kiện (P2), danh sách nguồn gọn trên điện thoại, khuyến cáo + 👍/👎 kèm toast Sonner, gợi ý `"Hỏi tiếp"` vào lần lượt 40ms, popover xem nhanh khi hover chip `[n]` trên web W2, kèm [AnswerCard.test.tsx](file:///C:/Users/Admin/personal/PTIT-Chatbot/frontend/src/chat/AnswerCard.test.tsx). Kiểm tra: `typecheck` đạt, `vitest --maxWorkers=2` 59 files / 461 passed, `build` đạt (8.11s), `check:bundle đạt` (chat 223.98 kB gzip, admin 116.98 kB gzip), BE 21 passed (`test_quyen_api.py`) / 116 passed (11 tệp API/chat/nguồn) |
| C5 | ✅ Thiết kế lại [Sources.tsx](file:///C:/Users/Admin/personal/PTIT-Chatbot/frontend/src/chat/Sources.tsx) với Vaul `Drawer` snap 50%/92% trên điện thoại (M5) và panel phải 380px trượt 320ms trên web (W2); bỏ Markdown ở trích đoạn (P2), tách Khoản và chỉ tô vàng Khoản được chỉ ra (P3), đồng bộ chọn trích dẫn ở [ChatApp.tsx](file:///C:/Users/Admin/personal/PTIT-Chatbot/frontend/src/chat/ChatApp.tsx). Kiểm tra cùng C6 bên dưới |
| C6 | ✅ Hoàn thiện `SourceView` trong [Sources.tsx](file:///C:/Users/Admin/personal/PTIT-Chatbot/frontend/src/chat/Sources.tsx) theo M6: ngữ cảnh Chương + Điều, tách Khoản sạch, banner `"Văn bản này đã được thay thế"` (UC03 4a) hiện trễ 120ms, nút `"Mở tệp gốc"` + `"Quay lại câu trả lời"`, kèm [Sources.test.tsx](file:///C:/Users/Admin/personal/PTIT-Chatbot/frontend/src/chat/Sources.test.tsx). Kiểm tra C5+C6: `typecheck` đạt, `vitest --maxWorkers=2` 60 files / 464 passed, `build` đạt (5.96s), `check:bundle đạt` (chat 235.58 kB gzip, admin 116.98 kB gzip) |
| C7 | ✅ Hoàn thiện 3 trạng thái `out_of_scope` / `injection` (dữ liệu cá nhân vs ngoài phạm vi), `no_context` (tách phòng ban + liên hệ QT2), thẻ lỗi đỏ + `"Thử lại"` và toast mất mạng Sonner trong [AnswerCard.tsx](file:///C:/Users/Admin/personal/PTIT-Chatbot/frontend/src/chat/AnswerCard.tsx) + [ChatApp.tsx](file:///C:/Users/Admin/personal/PTIT-Chatbot/frontend/src/chat/ChatApp.tsx); chuyển `FeedbackSheet` sang Vaul `Drawer` (điện thoại M8) / `Dialog` (web) với bộ đếm `0/1000`. Kiểm tra cùng C8 bên dưới |
| C8 | ✅ Cập nhật `HistoryPanel` trong [Panels.tsx](file:///C:/Users/Admin/personal/PTIT-Chatbot/frontend/src/chat/Panels.tsx) với sidebar 260px (nhóm `"Hôm nay"` / `"7 ngày trước"` / `"Trước đó"` + `DropdownMenu` đổi tên/xóa + co hàng), ngăn kéo `Sheet` trái trên điện thoại và toast `"Hoàn tác"` khi xóa trong [ChatApp.tsx](file:///C:/Users/Admin/personal/PTIT-Chatbot/frontend/src/chat/ChatApp.tsx), kèm [ChatStatesHistory.test.tsx](file:///C:/Users/Admin/personal/PTIT-Chatbot/frontend/src/chat/ChatStatesHistory.test.tsx). Kiểm tra C7+C8: `typecheck` đạt, `vitest --maxWorkers=2` 61 files / 467 passed, `build` đạt (6.54s), `check:bundle đạt` (chat 245.35 kB gzip, admin 116.98 kB gzip) |
| C9 | ✅ Chuyển [ShellLoading.tsx](file:///C:/Users/Admin/personal/PTIT-Chatbot/frontend/src/chat/ShellLoading.tsx) sang Tailwind + `Skeleton`, gom CSS `.prose` và `.citation-chip` vào [theme.css](file:///C:/Users/Admin/personal/PTIT-Chatbot/frontend/src/ui/theme.css), bỏ `calm.css` khỏi [chat/main.tsx](file:///C:/Users/Admin/personal/PTIT-Chatbot/frontend/src/chat/main.tsx) và thu gọn [chat.css](file:///C:/Users/Admin/personal/PTIT-Chatbot/frontend/src/chat/chat.css) về `.app-loading`. Kiểm tra: `typecheck` đạt, `vitest --maxWorkers=2` 61 files / 467 passed, `build` đạt (7.86s, `chat.css` còn 0.06 kB), `check:bundle đạt` (chat 245.36 kB gzip, admin 116.98 kB gzip) |
| A1 | ✅ xong: `AdminLogin` khớp board A1 (nền chấm `#f4f3f0`, badge `Quản trị`, `Card` 400px, rung lỗi inline + `<Toaster />`); `typecheck` ✅, `vitest` 62 file / 470 pass, `build` 6.04s, `check:bundle` đạt |
| A2 | ✅ xong: `AdminLayout` sidebar 232px khớp board A2 (đếm tài liệu + badge pill Phản hồi + footer user/đăng xuất); test PASS |
| A3 | ✅ xong: `DocumentsPage` bảng shadcn `Table`, bộ lọc `Select` nhóm, tab phân đoạn kèm số lượng + cross-fade + stagger 70ms, nhãn `bản scan`/`N đoạn`, `Kiểm tra`/`DropdownMenu`; test PASS |
| A4 | ✅ xong: `UploadPage` + `ingest.tsx` dropzone, `DatePickerField` (`Calendar` popover), `Switch`, `ToggleGroup` khóa, `Command` multi-select ngành (`majors.ts`), `SourceField`, Progress card + timer + bar mượt, toast + thử lại lập chỉ mục/xóa plan 08, không có text lô/rời trang (P4); `typecheck` ✅, `vitest` 62 file / 470 pass, `build` 7.29s, `check:bundle` đạt |
| A5 | ✅ xong: `ReviewPage` layout split 2 `Card`, nút shadcn + spinner + banner chờ hổ phách + giữ nguyên hành vi kiểm tra/sửa markdown/503/Thử lại plan 08 + toast; `typecheck` ✅, `vitest` 62 file / 470 pass, `build` 8.32s, `check:bundle` đạt |
| A6 | ✅ xong: `DocumentPage` nút `Sửa thông tin` mở `Sheet` gọi `updateMetadata` + toast, `Dialog` xóa mềm / cập nhật phiên bản + toast, lưới metadata 6 cột, tab chiến lược + danh sách đoạn stagger 70ms và render Markdown `.prose`; `typecheck` ✅, `vitest` 62 file / 471 pass, `build` 7.07s, `check:bundle` đạt |
| A7 | ✅ xong: `FeedbackPage` tab phân đoạn kèm số lượng, danh sách `.fb-row`, chi tiết `panelIn`, box góp ý của sinh viên, Markdown `.prose` + `Xem đầy đủ`, `Mở tài liệu nguồn` + `Tải lên tài liệu bổ sung`; `typecheck` ✅, `vitest` 62 file / 471 pass, `build` 7.56s, `check:bundle` đạt |
| A8 | ✅ xong: `ConfigPage` `Switch` cờ + `ToggleGroup` truy xuất (`Vector`/`BM25`/`Lai`) & chia đoạn (`Cố định`/`Theo Điều, Khoản`), `Select` mô hình + sentinel `__default__`, thanh đáy nổi `"N thay đổi chưa lưu"` + `Hoàn tác` + toast khi lưu/lỗi lưu (`ConfigPage.test.tsx`); `typecheck` ✅, `vitest` 63 file / 473 pass, `build` 8.07s, `check:bundle` đạt |
| A9 | ✅ xong: gỡ `import "../ui/calm.css"` khỏi [admin/main.tsx](file:///C:/Users/Admin/personal/PTIT-Chatbot/frontend/src/admin/main.tsx), thu gọn [admin-app.css](file:///C:/Users/Admin/personal/PTIT-Chatbot/frontend/src/admin/admin-app.css) về `.app-loading` (0.06 kB CSS); `typecheck` ✅, `vitest` 63 file / 473 pass, `build` 6.89s, `check:bundle` đạt (chat 247.02 kB gzip, admin 274.33 kB gzip) |

## Câu hỏi cho Claude Code

1. **Không truy cập được 18 board thiết kế v2:**
   - **Vấn đề:** Link canvas `https://claude.ai/artifact/MmJ8fNG5HmoAm3SMdhiAmX` không mở được từ môi trường dòng lệnh (sandbox không mạng/không trình duyệt và quy định cấm `curl`/`wget`). Trong [documents/chuong-2/ui/v2/](file:///C:/Users/Admin/personal/PTIT-Chatbot/documents/chuong-2/ui/v2/) hiện chỉ có `ptit-ui.css` và `login-illustration.svg`; các tệp `.dc.html` trong [documents/chuong-2/ui/](file:///C:/Users/Admin/personal/PTIT-Chatbot/documents/chuong-2/ui/) thuộc bản v1 cũ. Vì quy tắc không tự đoán bố cục màn hình khi thiếu board nên các bước UI `C1–C3`, `C4 (UI)`, `C5–C9` và `A1–A9` đang tạm dừng ở `⬜`.
   - **Đề xuất:** Xuất 18 board v2 thành tệp `.html` hoặc `.png` vào `documents/chuong-2/ui/v2/` (tương tự thư mục v1) để agent đọc đối chiếu trực tiếp trước khi triển khai các màn còn lại.
   - **Trả lời (Claude Code, 2026-12-01):** Đã xuất đủ 18 board vào `documents/chuong-2/ui/v2/boards/` (`.html` + `.png` + `index.json` + `README.md`; đã xem lại toàn bộ ảnh). Tên file = đường dẫn board, ví dụ M2 → `chat__m-home.png`, A3 → `admin__a-upload.html`. Làm tiếp C1–C9, A1–A9.
2. **`npm run check:bundle` lỗi sẵn với cấu trúc 2 entry hiện tại:**
   - **Vấn đề & chỗ trong code:** [check-bundle.mjs](file:///C:/Users/Admin/personal/PTIT-Chatbot/frontend/scripts/check-bundle.mjs) (cùng test liên quan nếu có) hiện tìm 5 module thuộc entry đơn cũ `src/main.jsx` (`src/admin/AdminApp.jsx`, `src/landing/LandingPage.jsx`, `src/auth/LoginPage.jsx`, `src/auth/RegisterPage.jsx`, `src/App.jsx`), trong khi [vite.config.js](file:///C:/Users/Admin/personal/PTIT-Chatbot/frontend/vite.config.js) build 2 entry mới là `/src/chat/main.tsx` và `/src/admin/main.tsx`. Tệp `check-bundle.mjs` chưa nằm trong phạm vi file được phép sửa của plan 10 nên lệnh `npm run check:bundle` vẫn trả exit code 1.
   - **Đề xuất:** Cập nhật `frontend/scripts/check-bundle.mjs` (hoặc bổ sung bước cập nhật vào plan 10) để kiểm tra đúng 2 entry `/src/chat/main.tsx` và `/src/admin/main.tsx`.
   - **Trả lời (Claude Code, 2026-12-01):** Đồng ý, thêm vào plan thành bước **N5**: sửa `frontend/scripts/check-bundle.mjs` (và test của nó nếu có) để kiểm 2 entry mới — JS tải ban đầu của `index.html` (chat) **không** chứa module `src/admin/**`, của `admin.html` không chứa `src/chat/**`; bỏ kiểm 5 module entry cũ. Sau N5, `npm run check:bundle` phải sạch.
3. **Tệp CSS cũ `frontend/src/ui/calm.css` và cảnh báo `forwardRef` khi kiểm tra thủ công:**
   - **Vấn đề & chỗ trong code:** Sau bước C9 và A9, [calm.css](file:///C:/Users/Admin/personal/PTIT-Chatbot/frontend/src/ui/calm.css) không còn được import ở bất kỳ tệp nào trong `frontend/src/`. Theo quy định "Không xóa file" của plan 10, tệp vẫn được giữ nguyên để Claude Code/user quyết định xóa sau review.
   - **Ghi chú thêm cho review trình duyệt:** Một số test `vitest` dùng React 18 hiện cảnh báo `Function components cannot be given refs` ở `CalendarDayButton` / `Sheet` do mã `src/components/ui/*` sinh theo mẫu shadcn mới (giữ nguyên `"Không chạm ui/*"` của plan); chức năng hoạt động bình thường, cần kiểm tra trực quan 390 px / 1440 px và bật `prefers-reduced-motion` ở bước nghiệm thu trình duyệt (Mục "Cách test" bước 4–5).
