# Bản xuất 18 board thiết kế v2 (đã duyệt 2026-12-01)

Xuất từ canvas https://claude.ai/artifact/MmJ8fNG5HmoAm3SMdhiAmX (cần đăng nhập claude.ai) để agent đọc được trong repo.
- `*.html`: mở thẳng bằng trình duyệt, có chuyển động (CSS `../ptit-ui.css`, font Be Vietnam Pro từ Google Fonts).
- `*.png`: ảnh chụp sau khi hết chuyển động (4 s), đúng kích thước board.
- `index.json`: danh sách board, tiêu đề (kèm nguồn quyển), kích thước.

| File | Board | Kích thước |
|---|---|---|
| `Main` | Nền tảng: token, component, thông báo, chuyển động | 1440×2080 |
| `chat__m-login` | M1 Đăng nhập điện thoại | 390×844 |
| `chat__m-home` | M2 Hội thoại mới — bento | 390×844 |
| `chat__m-streaming` | M3 Đang trả lời | 390×844 |
| `chat__m-answer` | M4 Trả lời xong | 390×844 |
| `chat__m-sources` | M5 Nguồn (drawer) | 390×844 |
| `chat__m-original` | M6 Văn bản gốc | 390×844 |
| `chat__m-states` | M7 Từ chối / thiếu căn cứ | 390×844 |
| `chat__m-error` | M8 Lỗi + góp ý | 390×844 |
| `chat__w-login` | W1 Đăng nhập web | 1440×900 |
| `chat__w-home` | W1b Hội thoại mới web — bento | 1440×900 |
| `chat__w-chat` | W2 Chat web + nguồn | 1440×900 |
| `admin__a-login` | A1 Đăng nhập quản trị | 1440×900 |
| `admin__a-docs` | A2 Tài liệu tri thức | 1440×900 |
| `admin__a-upload` | A3 Tải lên + tiến trình | 1440×900 |
| `admin__a-detail` | A5 Chi tiết tài liệu | 1440×900 |
| `admin__a-feedback` | A7 Phản hồi | 1440×900 |
| `admin__a-config` | A8 Cấu hình thực nghiệm | 1440×900 |

## Đọc board cho đúng
- Board là **ảnh minh họa trạng thái**, không phải spec dữ liệu: số liệu/tên văn bản là ví dụ từ `data/test/so-tay-thu-nghiem-v1.docx`.
- Một board có thể ghép nhiều trạng thái để xem cùng lúc: W2 vừa có popover xem nhanh trích dẫn (trạng thái hover) vừa có toast "Cảm ơn bạn đã đánh giá" — trên sản phẩm chúng xuất hiện ở thời điểm khác nhau.
- `admin__a-upload`: form dài hơn 900 px nên PNG cắt mất hàng nút cuối (**Hủy** / **Tải lên**, căn phải, nền `muted`) — xem bản `.html`. Hai dòng "đang nhúng lô 2/3" và "Có thể rời trang…" **không làm** cho tới khi có luồng nạp chạy nền (plan 10, P4).
- `chat__m-original`: banner "đã được thay thế" chỉ hiện khi văn bản bị thay (UC03 4a).
- Thông số chuyển động lấy theo bảng trong `human-workspace/spec/09-thiet-ke-lai-ui.md`, không đo từ keyframes CSS ở đây.
