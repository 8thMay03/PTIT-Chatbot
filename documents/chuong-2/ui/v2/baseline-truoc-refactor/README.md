# Mốc giao diện trước refactor FE (plan 15, bước S0)

Chụp 2026-12-01 trên commit `ac5d4f5` (nhánh `feat/refactor-code`), Chrome headless, `reducedMotion: reduce`.
- `adm-*.png` (1440×900): đăng nhập, lỗi đăng nhập, tài liệu, tải lên, chi tiết tài liệu, phản hồi, cấu hình, kiểm tra.
- `web-*.png` (1440×900), `mob-*.png` (390×844): đăng nhập, lỗi đăng nhập, hội thoại mới, câu trả lời, nguồn, văn bản gốc, góp ý, lịch sử (điện thoại).
- `bundle.txt`: `npm run check:bundle` (gzip JS tải ban đầu: chat 248,46 kB, admin 275,02 kB).
- `baseline.mjs`: script chụp (playwright-core + Chrome). Chụp lại để so (S8):
  `STUDENT_PASSWORD=… ADMIN_PASSWORD=… node baseline.mjs <thư mục ra>` (cần `npm i playwright-core` ở thư mục chạy).

Phần thay đổi theo dữ liệu (danh sách lịch sử, nội dung câu trả lời LLM) không tính là lệch khi so.
