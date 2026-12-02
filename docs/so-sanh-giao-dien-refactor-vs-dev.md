# So sánh giao diện: `feat/refactor-code` và `dev`

- **Ngày:** 2026-12-01
- **Nhánh hiện tại:** `origin/feat/refactor-code` (commit `9c0c79b`)
- **Nhánh so sánh:** `dev` (commit `9a1f20c`)
- **Phạm vi:** `frontend/src`, so bằng cách đọc mã nguồn (chưa chạy giao diện để xem trực tiếp).

## Khác biệt về cấu trúc

| | `dev` | `feat/refactor-code` |
|---|---|---|
| Công nghệ | React + JSX, React Query | React + TypeScript, shadcn/ui, Tailwind |
| Cách tổ chức | Một app chung, phân trang theo đường dẫn: `/`, `/chat`, `/login`, `/register`, `/admin` | Hai app tách riêng: `index.html` (chat: `/chat`, `/login`) và `admin.html` (quản trị) |
| Điều hướng admin | Hash (`#documents`, `#settings/<mục>`) | History API (`/admin`, `/admin/documents/...`, `/admin/feedback`, `/admin/config`) |

Backend trên `feat/refactor-code` vẫn còn đủ các endpoint mà những màn bị thiếu dùng (`/datasets`, `/parse-jobs`, `/retrieval/test`, `/auth/register`, `/health`, `/documents/move`, `/embeddings/*`, `/model-profiles/test-*`, `/model-profiles/list-models`…). Tức là chỉ phần giao diện bị bỏ, API vẫn còn.

## 1. Màn bị thiếu hẳn

| Màn ở `dev` | Mô tả | File ở `dev` |
|---|---|---|
| Landing `/` | Hero có ô nhập câu hỏi chuyển sang `/chat?q=`, các khối giới thiệu tính năng, các bước dùng, FAQ, hiệu ứng chuyển trang. Bản hiện tại đổi mọi đường dẫn khác về `/chat`. | `landing/*` |
| Đăng ký `/register` | Đăng ký bằng họ tên, email, mật khẩu, rồi chuyển hội thoại ẩn danh sang tài khoản mới. | `auth/RegisterPage.jsx` |
| Đăng nhập chung `/login` | Dùng email cho cả sinh viên lẫn admin, có `?next=`. Bản hiện tại thay bằng đăng nhập theo mã sinh viên và một trang đăng nhập admin riêng. | `auth/LoginPage.jsx` |
| Hộp thoại Cài đặt sinh viên | Mục Chung: giao diện Sáng/Tối/Theo hệ thống, cỡ chữ, gửi bằng Enter, giữ mở phần suy luận. Mục Tài khoản. Mục Dữ liệu & lịch sử: tải lịch sử về máy (.md), xoá toàn bộ hội thoại. Kèm menu tài khoản ở chân thanh bên. | `student-settings/StudentSettingsDialog.jsx`, `components/UserMenu.jsx`, `lib/exportConversations.js` |
| Admin – Danh sách Dataset | Dạng thẻ; tạo, sửa, xoá dataset; chuyển tài liệu giữa các dataset. | `datasets/*` |
| Admin – Cài đặt "Hệ thống trả lời" | Form 4 bước: Truy xuất → Xếp hạng lại → Ngưỡng tin cậy → Sinh câu trả lời. Có tham số chi tiết (top-k, tỷ trọng, ngưỡng hiệu chỉnh hoặc ghi đè), thanh lưu, khôi phục mặc định, thử LLM. | `SettingsView.jsx`, `ConfigView.jsx`, `settings/*` |
| Admin – "Thử với câu hỏi" | Ngăn kéo chạy `/retrieval/test` rồi so điểm với ngưỡng đang nháp. | `settings/RetrievalTestPanel.jsx` |
| Admin – Quản lý mô hình | Thêm, sửa, xoá hồ sơ LLM, embedding và reranker; lấy danh sách model từ nhà cung cấp; kiểm tra kết nối; cảnh báo số chiều; nhắc nhúng lại. | `ModelsView.jsx`, `models/*` |
| Admin – Chat trong trang quản trị | Admin chat ngay trong trang quản trị, có cả lịch sử hội thoại. | `admin/AdminShell.jsx` |

## 2. Tính năng thiếu trong các màn vẫn còn

### Chat sinh viên

- [ ] Chat ẩn danh: bản hiện tại bắt buộc đăng nhập (`ChatRoot.tsx`).
- [ ] Panel suy luận hiển thị chuỗi thinking do model stream. Chỉ còn danh sách các bước (`StepsPanel`).
- [ ] Nút chọn mức suy luận (`ReasoningEffortPicker`).
- [ ] Nút **Dừng** khi đang stream.
- [ ] Nút **Sao chép** câu trả lời.
- [ ] Chấm trạng thái máy chủ qua `/health` (sẵn sàng / suy giảm / mất kết nối). Chỉ còn kiểm tra trình duyệt có online hay không (`useOnlineStatus`).
- [ ] Chế độ tối: `apps/chat/main.tsx` ép `data-theme="light"`.
- [ ] Điền sẵn câu hỏi từ `?q=`.
- [ ] Phím tắt Ctrl+B để thu gọn thanh bên, link "Tới nội dung chính".

### Admin – Tài liệu (so với `DatasetView.jsx`, `DocumentView.jsx`)

- [ ] Tìm kiếm, phân trang, chọn nhiều trong bảng tài liệu.
- [ ] Tải lên nhiều tệp một lần (hiện chỉ một tệp mỗi lần).
- [ ] Job nền chạy parse, chia đoạn, nhúng kèm thanh tiến trình (`ParseProgress`, `useParseJobs`).
- [ ] Nhúng hoặc nhúng lại tài liệu, dataset.
- [ ] Bảo trì toàn kho: chia lại đoạn, lập lại chỉ mục.
- [ ] Parse lại với parser khác (`ParserSelectionModal`).
- [ ] Màn chi tiết:
  - [ ] xem tệp gốc PDF, DOCX, MD (`OriginalDocumentViewer`);
  - [ ] bản Markdown render có tô vị trí đoạn khi rê chuột;
  - [ ] phân trang và tìm kiếm đoạn;
  - [ ] tải Markdown về;
  - [ ] sửa Markdown sau khi đã nạp (`MarkdownEditorView`). Hiện chỉ sửa được ở bước kiểm tra lúc tải lên (`ReviewPage`).

### Admin – Cấu hình

- [ ] `ConfigPage` chỉ còn 6 cờ thực nghiệm và ô chọn hồ sơ mô hình đang dùng; thiếu toàn bộ tham số chi tiết, thử câu hỏi, quản lý hồ sơ mô hình nêu ở mục 1.

## 3. Nhánh hiện tại có mà `dev` không có

- Đánh giá câu trả lời Hữu ích / Không hữu ích kèm góp ý (`FeedbackSheet`), và trang **Phản hồi** cho admin (`FeedbackPage`).
- Panel chi tiết nguồn: trích đoạn điều khoản, banner báo văn bản đã được thay thế (`Sources/*`).
- Câu hỏi gợi ý lấy từ API (`suggested-questions`).
- Đăng nhập qua ứng dụng vỏ khi nhúng bằng WebView (`?embed=1`, `auth/shell`).
- Quản lý tài liệu theo metadata: nhóm tri thức, đối tượng áp dụng, ngày ban hành và hết hạn, văn bản chính thức, phiên bản.
- Xoá mềm tài liệu, cập nhật phiên bản (supersede).
- Bước kiểm tra, sửa nội dung trích xuất trước khi chia đoạn (`ReviewPage`).

## Ghi chú

Commit `ac5d4f5` ghi là "đưa code về đúng thiết kế Chương 2", nên có thể nhiều màn bị bỏ có chủ ý. Cần xác nhận màn nào nằm ngoài phạm vi trước khi khôi phục.
