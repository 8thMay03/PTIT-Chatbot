# 09 — Rà soát BA/UX và thiết kế lại UI (chat + admin)

> Lập 2026-12-01 (Claude Code, vai BA + designer). **Trạng thái: THIẾT KẾ ĐÃ DUYỆT** (user, 2026-12-01). Plan code: `10-ke-hoach-ui-shadcn.md`.
> Canvas: https://claude.ai/artifact/MmJ8fNG5HmoAm3SMdhiAmX (18 board: nền tảng, 8 màn điện thoại, 3 màn web chat, 6 màn admin).
> **Agent đọc bản xuất trong repo:** `documents/chuong-2/ui/v2/boards/` (`.html` + `.png`, xem `README.md`) — link canvas cần đăng nhập claude.ai, agent không mở được.
> Ảnh hiện trạng: chụp tự động bằng Playwright (390 px + 1440 px), chat theo tài khoản `B24DCCN001`, admin theo `admin@gmail.com`.

## Quyết định đã chốt (user, 2026-12-01)
1. Giữ màu Calm + đỏ PTIT, làm lại hình khối (kích thước, bo góc, chữ, mật độ).
2. Thư viện: **shadcn/ui (Tailwind) + Sonner (toast) + Vaul (drawer điện thoại) + Motion**.
3. Chỉ làm UI — **không sửa prompt LLM**.
4. Không thêm chức năng ngoài quyển; chỉ đổi cách trình bày và phản hồi UX (toast, trạng thái tải/lỗi/rỗng).

## Rà soát hiện trạng (vấn đề chính)
| Màn | Vấn đề | Mức |
|---|---|---|
| Đăng nhập chat (S1d) | Chỉ 3 khối màu + form; không nói trợ lý làm gì, phạm vi, nguồn dữ liệu; 1440 px trống 70% | Cao |
| Trang chủ chat (S2, W1) | Thẻ câu hỏi to, pastel nền lớn, chữ lệch dòng (thẻ "Đời sống" lệch hẳn); khối đen nặng | Trung bình |
| Câu trả lời (S4) | Cả danh sách **in đậm**; chữ to, dòng dài, Khoản dính một khối; chip trích dẫn hồng khó nhận ra là bấm được; không hiện "áp dụng cho" (QT4), khuyến cáo đối chiếu (QT5) yếu | Cao |
| Panel nguồn (S5, W2) | Tên văn bản = tên tệp, lặp 4 lần; trích đoạn lộ `#####`; cả đoạn tô vàng; "Khoản 1, 2, 3" vô nghĩa với SV; điện thoại: thẻ nguồn chiếm cả màn | Cao |
| Đang tải (S3a) | Chỉ một dòng "Đang tìm trong văn bản…" + skeleton; không thấy tiến trình | Trung bình |
| Lịch sử (S10) | Các câu trùng nhau không phân biệt; nút "+ Mới" đỏ tròn lệch hệ | Thấp |
| Đăng nhập admin (A1) | Nửa trái đen + khối màu trang trí, không thông tin | Trung bình |
| Danh sách tài liệu (A2) | Tên văn bản = tên tệp; nhóm "Mặc định", "FAQ" lẫn với nhóm nghiệp vụ dạng pill to; không nổi bật tài liệu chờ kiểm tra | Trung bình |
| Tải lên (A3) | Form một cột dài, nhãn "Đối tượng áp dụng: khóa" lặp; tiến trình chỉ hiện sau khi bấm, nằm dưới dropzone | Trung bình |
| Chi tiết (A5) | Đoạn hiển thị Markdown thô (`#####`, `*…*`); mỗi đoạn một thẻ to | Trung bình |
| Phản hồi (A7) | Câu trả lời dump nguyên văn, lộ `**`, chữ đậm cả khối; nguồn dạng pill dài | Cao |
| Cấu hình (A8) | Thẻ toggle to, tên biến env nổi hơn mô tả; không báo thay đổi chưa lưu | Thấp |
| Toàn hệ thống | **Không có toast**; bo góc 6 mức khác nhau (10–28px, nút tròn hẳn); nút cao 44–50px cả trên web; chữ đậm tùy ý | Cao |

## Hệ thiết kế v2 (board "Nền tảng")
- Token theo tên biến shadcn (`--background`, `--primary`, `--muted-foreground`, `--radius`…) → map vào tầng semantic của `frontend/src/styles/tokens.css` (không tạo hệ song song).
- Font **Be Vietnam Pro** 400/500/600 (user chốt 2026-12-01; gần cảm giác Google Sans của Gemini — Google Sans là font độc quyền, không dùng được). Gói `@fontsource/be-vietnam-pro`, thay Plus Jakarta Sans.
- Bo góc 4 mức: 6 (nút nhỏ, ô nhỏ) · 8 (nút, ô nhập) · 12 (thẻ) · 16 (drawer, sheet). Nút cao 32/36 web, 44 điện thoại.
- Chữ đậm: chỉ tiêu đề (600) và số liệu then chốt trong câu trả lời. Danh sách, trích đoạn, nhãn: 400–500.
- Pastel Calm chỉ còn ở nhãn nhóm tri thức (badge 22px).
- Toast (Sonner) cho mọi thao tác ghi; lỗi giữ tới khi đóng, thành công tự tắt 4s; có "Hoàn tác" khi xóa hội thoại.
- Chuyển động: stream đệm theo cụm từ 30–40ms + fade 120ms + con trỏ; tin nhắn mới trượt 8px/180ms; drawer Vaul snap 50%/92%; skeleton hiện sau 150ms; tôn trọng `prefers-reduced-motion`.

## Chuyển động cho mọi màn (bắt buộc — user yêu cầu 2026-12-01, làm bằng Motion)
Canvas mô phỏng bằng CSS keyframes (lớp `a-rise`, `a-sheet`… trong `ptit-ui.css`); code thật dùng `motion/react`.
| Màn | Chuyển động |
|---|---|
| Hội thoại mới (M2, W1b) — **bento** | Mỗi ô vào lần lượt (`staggerChildren: 0.09`): `y 16→0`, `scale .96→1`, `opacity 0→1`, spring `{stiffness: 180, damping: 22}` (≈ 0,75s). `whileHover {y: -3}` + bóng; `whileTap {scale: .98}`. Bấm ô → ô co lại thành bong bóng câu hỏi bằng `layoutId` chung với tin nhắn của SV. Lời chào và ô nhập vào trước ô bento. |
| Đăng nhập (M1, W1, A1) | Logo pop; form rise; các mục giới thiệu / ảnh lần lượt; thông báo lỗi rise 6px + rung nhẹ ô sai (`x: [0,-4,4,0]`). |
| Đang trả lời (M3) | Dòng bước mới rise 6px; spinner quay; khi có chữ đầu tiên khung bước thu gọn (`AnimatePresence` + `layout`). Chữ: xem mục dưới. |
| Trả lời xong (M4, W2) | Các phần phụ vào lần lượt 40ms (nhanh như chữ trả lời); chip trích dẫn pop khi xuất hiện; popover xem nhanh fade + scale .96→1. |
| Nguồn (M5, W2) | Điện thoại: Vaul drawer kéo từ đáy, nền mờ fade; web: panel trượt phải 320ms; thẻ nguồn bên trong rise lần lượt. |
| Văn bản gốc (M6) | Chuyển màn trượt ngang (push); banner "đã thay thế" rise sau 120ms. |
| Từ chối / lỗi (M7, M8) | Thẻ thông báo rise; toast trượt từ trên (điện thoại) / dưới phải (web); sheet góp ý kéo từ đáy. |
| Lịch sử | Drawer trái (điện thoại); mục mới chèn có `layout`; xóa → mục co lại + toast "Hoàn tác". |
| Admin | Hàng bảng vào lần lượt 70ms; đổi tab trạng thái → danh sách cross-fade; panel chi tiết trượt phải; thanh tiến trình nạp chạy mượt theo `%`; bước xong → dấu ✓ pop; thanh "chưa lưu" trượt lên từ đáy. |
| Chung (user 2026-12-01: "chậm hơn một chút" → mọi thời lượng ≈ ×1,4) | Nút `whileTap scale .98`; mọi chuyển màn ≤ 420ms; `useReducedMotion()` → chỉ fade 80ms. |

## Hiển thị câu trả lời mượt (bắt buộc — user yêu cầu 2026-12-01)
Mục tiêu: chữ chảy đều như ChatGPT/Claude, không giật theo từng gói mạng, không nhảy bố cục.
1. **Tách nhận và hiển thị**: event `delta` chỉ đẩy chữ vào bộ đệm; một vòng `requestAnimationFrame` nhả chữ ra màn hình với tốc độ thích ứng — đệm càng dài nhả càng nhanh (≈ 2–4 ký tự/khung lúc bình thường, tăng dần khi đệm > 200 ký tự), để không bao giờ tụt quá xa so với dữ liệu thật. Khi `done` tới thì nhả nốt phần còn lại trong ≤ 300ms.
2. **Nhả theo ranh giới từ**: không cắt giữa từ tiếng Việt (tránh hiện "họ" rồi mới "c phí").
3. **Markdown ổn định**: parse lại cả đoạn mỗi khung nhưng chỉ khi đã có ranh giới khối (xuống dòng, kết thúc mục danh sách); phần chưa đóng (`**`, `[1` dở dang) hiển thị như chữ thường rồi mới thành định dạng — không để lộ `**` rồi biến mất. Chip trích dẫn `[n]` chỉ hiện khi đã đủ `]`.
4. **Hiệu ứng** (tốc độ như Claude/Gemini — **không** áp hệ số chậm ×1,4, user 2026-12-01): cụm chữ mới fade-in 100ms (opacity, không trượt); con trỏ ▍ màu primary ở cuối, biến mất khi `done`.
5. **Không nhảy bố cục**: khối câu trả lời giữ chiều cao tối thiểu từ lúc skeleton; nguồn, "Áp dụng cho", "Hỏi tiếp", đánh giá chỉ hiện **sau** `done`, xuất hiện bằng fade + trượt 4px, lần lượt cách nhau 40ms.
6. **Tự cuộn**: cuộn theo chữ khi người dùng đang ở cuối; người dùng cuộn lên thì dừng và hiện nút "Xuống cuối".
7. **Bước xử lý** (M3): mỗi event `step` thành một dòng có dấu ✓; dòng đang chạy có spinner; khi chữ đầu tiên tới thì khung bước thu gọn thành "Đã tìm N đoạn" (bấm để mở lại).
8. **Câu trả lời lấy từ đệm**: vẫn chạy cùng hiệu ứng nhả chữ (nhanh hơn, ~600ms cho cả câu) để trải nghiệm đồng nhất.
9. `prefers-reduced-motion`: hiện chữ theo đoạn, không fade.

## Thiết kế theo màn (nguồn trong quyển)
| Board | Nguồn | Điểm chính |
|---|---|---|
| M1 Đăng nhập điện thoại | CN01 | Giới thiệu trợ lý, 2 giá trị (nguồn chính thức, đúng khóa/ngành), ghi rõ ngoài phạm vi |
| M2 Hội thoại mới | CN04 | Câu hỏi phổ biến dạng **bento** (user yêu cầu 2026-12-01): ô lớn/nhỏ, màu nhạt theo nhóm, bo 16 |
| W1b Hội thoại mới (web) | CN04 | Lời chào + ô hỏi lớn ở giữa + bento 4 cột |
| M3 Đang trả lời | UC02 b2–8 | Các bước thật từ event `step` (hiểu câu hỏi → tìm N đoạn → đang viết); chữ hiện dần có con trỏ |
| M4 Trả lời xong | UC02 b9, QT4, QT5, CN04, CN06 | Câu trả lời có cấu trúc, chip trích dẫn xám; "Áp dụng cho"; danh sách nguồn gọn; khuyến cáo đối chiếu; 👍/👎; "Hỏi tiếp" |
| M5 Nguồn (drawer) | UC03 b1–2 | Tên văn bản chính thức, Điều; badge chính thức/ban hành/nguồn; trích đoạn theo Khoản; nút "Xem cả Điều", "Tệp gốc" |
| M6 Văn bản gốc | UC03 b3–4, 4a | Cả Điều có ngữ cảnh Chương; banner "đã được thay thế" khi 4a |
| M7 Từ chối / thiếu căn cứ | QT7, QT2 | Ba kiểu thông báo trung tính; QT2 hiện phòng ban + liên hệ từ nhóm tri thức |
| M8 Lỗi + góp ý | UC02 8a, UC06 | Lỗi LLM chỉ báo lỗi + Thử lại (không trả đoạn văn); toast mất mạng; sheet góp ý |
| W1, W2 Web | CN01, UC02, UC03, CN05 | Đăng nhập chia đôi có ví dụ câu trả lời; chat 3 cột: lịch sử · hội thoại · nguồn; hover trích dẫn xem nhanh |
| A1–A8 Admin | CN01, UC07, UC08, CN07–CN09, 2.7.1 | Sidebar gọn; bảng có tên văn bản + tên tệp phụ; tab trạng thái có số đếm; form tải lên chia 3 nhóm + cột tiến trình; đoạn hiển thị đã render; phản hồi có góp ý nổi bật + hành động bổ sung tài liệu; cấu hình dạng danh sách cài đặt + thanh "chưa lưu" |

## Phụ thuộc ngoài UI (cần BE/RAG — không tự làm trong plan UI)
1. **Tên văn bản chính thức**: hiện SV thấy tên tệp vì admin để mặc định tên tệp → UI A3 bắt buộc nhập tên + gợi ý; dữ liệu cũ cần admin sửa tay.
2. **Trích đoạn sạch**: `excerpt` còn `#####`, `*` → FE bỏ ký hiệu Markdown khi hiển thị trích đoạn, tách Khoản theo `1.` `2.`.
3. **Đánh dấu đúng câu được dùng** (mark vàng trong M5/M6): chỉ làm được nếu `locator`/`clauses` chỉ ra Khoản cụ thể; nếu không có thì **không tô** (không đoán).
4. **"Áp dụng cho"** (QT4): cần `audiences` của tài liệu nguồn trong `sources[]` hoặc `done` — kiểm hợp đồng API trước khi code.
5. **Tiến trình nạp theo lô, "có thể rời trang"** (A3): cần luồng nạp chạy nền (`processing → active`) — mục C checklist 07; trước khi có thì A3 giữ tiến trình đồng bộ như plan 08.
6. **Lỗi LLM không trả đoạn văn thay thế** (M8): hiện backend vẫn trả FALLBACK (mục B, Khánh) và còn ghi đệm câu dự phòng (lỗi BE — plan riêng).
7. **Phòng ban + liên hệ** (M7): lấy `knowledge_groups.department/contact`; cần dữ liệu thật (mục A checklist 07).

## Còn chờ user
- Duyệt canvas (từng màn, có thể comment thẳng trên canvas).
- **Ảnh trang đăng nhập web** (W1): đã vẽ minh họa SVG (điện thoại có câu trả lời + thẻ văn bản gốc + khuôn viên), user đồng ý dùng ảnh mockup 2026-12-01. Ảnh nằm trên canvas (board W1); plan 10 sẽ đưa file SVG vào `frontend/src/assets/`.
- Sau khi duyệt: Claude Code viết `10-ke-hoach-ui-shadcn.md` (chia đợt: nền tảng + toast → chat → admin), Antigravity code.
