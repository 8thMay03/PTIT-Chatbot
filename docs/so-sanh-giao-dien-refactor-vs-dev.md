# So sánh giao diện: `feat/refactor-code` và `dev`

- **Ngày so sánh:** 2026-12-01; **cập nhật quyết định:** 2026-12-11 (nhánh `dev` @ `791ba48`)
- **Nhánh hiện tại:** `origin/feat/refactor-code` (commit `9c0c79b`)
- **Nhánh so sánh:** `dev` (commit `9a1f20c`)
- **Phạm vi:** `frontend/src`, so bằng cách đọc mã nguồn (chưa chạy giao diện để xem trực tiếp).
- **Cột "Quyết định"** ghi việc đã chốt cho từng mục: bỏ theo quyển, đã làm (trong quyển hoặc ngoài quyển), hoặc đã có sẵn.

## Khác biệt về cấu trúc

| | `dev` | `feat/refactor-code` |
|---|---|---|
| Công nghệ | React + JSX, React Query | React + TypeScript, shadcn/ui, Tailwind |
| Cách tổ chức | Một app chung, phân trang theo đường dẫn: `/`, `/chat`, `/login`, `/register`, `/admin` | Hai app tách riêng: `index.html` (chat: `/chat`, `/login`) và `admin.html` (quản trị) |
| Điều hướng admin | Hash (`#documents`, `#settings/<mục>`) | History API (`/admin`, `/admin/documents/...`, `/admin/feedback`, `/admin/config`) |

Backend vẫn còn đủ các endpoint mà những màn từng bị bỏ dùng (`/datasets`, `/parse-jobs`, `/retrieval/test`, `/health`, `/documents/move`, `/embeddings/*`, `/model-profiles/test-*`, `/model-profiles/list-models`…). Riêng `/auth/register` và `/auth/login` đã gỡ (CN01).

## 1. Màn bị thiếu hẳn

| Màn ở `dev` | Mô tả | File ở `dev` | Quyết định |
|---|---|---|---|
| Landing `/` | Hero có ô nhập câu hỏi chuyển sang `/chat?q=`, các khối giới thiệu tính năng, các bước dùng, FAQ, hiệu ứng chuyển trang. Bản hiện tại đổi mọi đường dẫn khác về `/chat`. | `landing/*` | Bỏ theo quyển (không có trong quyển) |
| Đăng ký `/register` | Đăng ký bằng họ tên, email, mật khẩu, rồi chuyển hội thoại ẩn danh sang tài khoản mới. | `auth/RegisterPage.jsx` | Bỏ theo quyển (CN01); backend đã gỡ `/auth/register` |
| Đăng nhập chung `/login` | Dùng email cho cả sinh viên lẫn admin, có `?next=`. Bản hiện tại thay bằng đăng nhập theo mã sinh viên và một trang đăng nhập admin riêng. | `auth/LoginPage.jsx` | Bỏ theo quyển (CN01); backend đã gỡ `/auth/login` |
| Hộp thoại Cài đặt sinh viên | Mục Chung: giao diện Sáng/Tối/Theo hệ thống, cỡ chữ, gửi bằng Enter, giữ mở phần suy luận. Mục Tài khoản. Mục Dữ liệu & lịch sử: tải lịch sử về máy (.md), xoá toàn bộ hội thoại. Kèm menu tài khoản ở chân thanh bên. | `student-settings/StudentSettingsDialog.jsx`, `components/UserMenu.jsx`, `lib/exportConversations.js` | Bỏ theo quyển (không có trong quyển) |
| Admin – Danh sách Dataset | Dạng thẻ; tạo, sửa, xoá dataset; chuyển tài liệu giữa các dataset. | `datasets/*` | Đã có |
| Admin – Cài đặt "Hệ thống trả lời" | Form 4 bước: Truy xuất → Xếp hạng lại → Ngưỡng tin cậy → Sinh câu trả lời. Có tham số chi tiết (top-k, tỷ trọng, ngưỡng hiệu chỉnh hoặc ghi đè), thanh lưu, khôi phục mặc định, thử LLM. | `SettingsView.jsx`, `ConfigView.jsx`, `settings/*` | Đã có (tab Tham số) |
| Admin – "Thử với câu hỏi" | Ngăn kéo chạy `/retrieval/test` rồi so điểm với ngưỡng đang nháp. | `settings/RetrievalTestPanel.jsx` | Đã làm (B2): tab "Thử câu hỏi" của màn Cấu hình, chạy với cấu hình đã lưu, không có ngưỡng nháp |
| Admin – Quản lý mô hình | Thêm, sửa, xoá hồ sơ LLM, embedding và reranker; lấy danh sách model từ nhà cung cấp; kiểm tra kết nối; cảnh báo số chiều; nhắc nhúng lại. | `ModelsView.jsx`, `models/*` | Đã có (tab Mô hình) |
| Admin – Chat trong trang quản trị | Admin chat ngay trong trang quản trị, có cả lịch sử hội thoại. | `admin/AdminShell.jsx` | Bỏ theo quyển (admin không có phiên sinh viên, chat trả 401) |

## 2. Tính năng thiếu trong các màn vẫn còn

### Chat sinh viên

| Tính năng | Quyết định |
|---|---|
| Chat ẩn danh (bản hiện tại bắt buộc đăng nhập) | Bỏ theo quyển (CN01); backend đã gỡ phiên `ptit_sid` |
| Panel suy luận hiển thị chuỗi thinking do model stream | Bỏ theo quyển; backend vẫn giữ event `reasoning` (mặc định tắt) |
| Nút chọn mức suy luận (`ReasoningEffortPicker`) | Bỏ theo quyển |
| Nút **Dừng** khi đang stream | Đã làm (B2): phần dở không được lưu, lượt hiện thẻ "Đã dừng" |
| Nút **Sao chép** câu trả lời | Đã làm (B3, ngoài quyển) |
| Chấm trạng thái máy chủ qua `/health` | Đã làm (B3, ngoài quyển) |
| Chế độ tối | Bỏ theo quyển |
| Điền sẵn câu hỏi từ `?q=` | Đã làm (B3, ngoài quyển): chỉ điền, không tự gửi |
| Phím tắt Ctrl+B thu gọn thanh bên, link "Tới nội dung chính" | Đã làm (B3, ngoài quyển) |

### Admin – Tài liệu (so với `DatasetView.jsx`, `DocumentView.jsx`)

| Tính năng | Quyết định |
|---|---|
| Chọn nhiều trong bảng tài liệu | Đã có |
| Tìm kiếm, phân trang bảng tài liệu | Đã làm (B3, ngoài quyển): tìm không dấu, 20 dòng mỗi trang |
| Tải lên nhiều tệp một lần | Đã làm (B3, ngoài quyển); tải xong tự trích xuất |
| Job nền chạy parse, chia đoạn, nhúng kèm thanh tiến trình | Đã có |
| Nhúng hoặc nhúng lại tài liệu, dataset | Đã có |
| Bảo trì toàn kho: chia lại đoạn, nhúng lại | Đã làm (B3, ngoài quyển): menu "Bảo trì kho"; không có mục nạp lại toàn kho từ đĩa |
| Parse lại với parser khác | Đã có |
| Màn chi tiết: xem tệp gốc, Markdown tô vị trí đoạn, tải Markdown | Đã có |
| Sửa Markdown sau khi đã nạp | Đã làm (B3, ngoài quyển): nút "Sửa nội dung" ở tab Markdown, lưu rồi chia đoạn lại |

### Admin – Cấu hình

| Tính năng | Quyết định |
|---|---|
| Tham số chi tiết, quản lý hồ sơ mô hình | Đã có (tab Tham số, tab Mô hình) |
| Thử câu hỏi | Đã làm (B2) |

## 3. Nhánh hiện tại có mà `dev` không có

- Đánh giá câu trả lời Hữu ích / Không hữu ích kèm góp ý (`FeedbackSheet`), và trang **Phản hồi** cho admin (`FeedbackPage`).
- Panel chi tiết nguồn: trích đoạn điều khoản, banner báo văn bản đã được thay thế (`Sources/*`).
- Câu hỏi gợi ý lấy từ API (`suggested-questions`).
- Đăng nhập qua ứng dụng vỏ khi nhúng bằng WebView (`?embed=1`, `auth/shell`): danh tính ký kèm nonce dùng một lần, hạn 60 giây.
- Quản lý tài liệu theo metadata: nhóm tri thức, đối tượng áp dụng, ngày ban hành và hết hạn, văn bản chính thức, phiên bản.
- Xóa tài liệu hiện là xóa hẳn (xóa mềm đang chờ Đợt 2). Cập nhật phiên bản: bản mới được lưu trỏ bản cũ, bản cũ chỉ chuyển "đã bị thay thế" khi bản mới chia đoạn xong, trong cùng một giao dịch (không còn endpoint `supersede`).
- Bước kiểm tra, sửa nội dung trích xuất trước khi chia đoạn (`ReviewPage`).

## Ghi chú

Commit `ac5d4f5` ghi là "đưa code về đúng thiết kế Chương 2", nên nhiều màn bị bỏ là có chủ ý; cột "Quyết định" ghi lại kết luận từng mục.
