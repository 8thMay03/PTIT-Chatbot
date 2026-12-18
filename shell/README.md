# Ứng dụng vỏ Mobile (Expo + WebView)

Thư mục `shell/` mô phỏng ứng dụng di động của trường nhúng khung chat PTIT Chatbot trong WebView và truyền danh tính sinh viên đã ký sang backend.

## Tổng quan

Gồm 2 thành phần:

- **`shell/school-server/server.mjs`**: máy chủ giả lập app trường chạy tại `http://0.0.0.0:8787`, đọc `SHELL_SHARED_SECRET` từ file `.env` ở thư mục gốc repo và ký danh tính sinh viên bằng HMAC-SHA256 (`student_code|full_name|timestamp|nonce`) tại `POST /identity`.
- **`shell/app/`**: ứng dụng vỏ mobile (Expo SDK `~58.1.0`, `react-native-webview` `14.0.1`) hiển thị màn Trang chủ và mở khung chat tại `${CHAT_URL}/chat?embed=1`.

**Luồng tự đăng nhập khi mở khung chat:**
1. Khung chat trong WebView tải xong sẽ gửi sự kiện `ptit-chat-ready`.
2. Ứng dụng vỏ gọi `POST ${SCHOOL_URL}/identity` để lấy danh tính đã ký, rồi tiêm sự kiện `ptit-shell-identity` vào WebView.
3. Khung chat gửi payload lên `POST /api/auth/shell` để nhận cookie phiên và vào thẳng màn chat mà không cần nhập mã SV / mật khẩu.

---

## Yêu cầu chuẩn bị

- **Node.js 18+** trên máy tính.
- Hệ thống PTIT Chatbot đang chạy (Docker Compose: Postgres `5433`, Backend `8000`, Frontend Vite `5173`).
- **Điện thoại thật (iPhone hoặc Android)** đã cài **Expo Go** khớp Expo SDK `~58`, kết nối cùng mạng Wi-Fi (hoặc Personal Hotspot) với máy tính; hoặc Android Emulator / iOS Simulator.
- **Tài khoản Expo miễn phí** (có thể đăng nhập bằng GitHub / Google / email). Lưu ý: **Expo Go SDK 58 bắt buộc đăng nhập cùng một tài khoản ở cả Expo CLI trên máy tính và app Expo Go trên điện thoại**.

---

## Bước 1 — Cấu hình `.env` và chạy hệ thống web

Mở file `.env` ở thư mục gốc repo, đảm bảo có các biến sau:

```env
# Khóa HMAC dùng chung giữa backend và school-server (bắt buộc)
# Gợi ý sinh khóa: python -c "import secrets; print(secrets.token_urlsafe(32))"
SHELL_SHARED_SECRET=<chuỗi-bí-mật-ngẫu-nhiên>

# Bắt buộc để false khi chạy HTTP trên mạng LAN (để true sẽ làm WebView iOS không lưu cookie)
COOKIE_SECURE=false

# Tuỳ chọn — đổi sinh viên giả lập (mặc định: B24DCCN001 / Nguyễn Văn Thử)
SHELL_DEMO_STUDENT_CODE=B24DCCN001
SHELL_DEMO_FULL_NAME=Nguyễn Văn Thử

# Tuỳ chọn — đổi cổng school-server (mặc định: 8787)
SCHOOL_SERVER_PORT=8787
```

Khởi động hệ thống web (hoặc tạo lại container backend để nhận biến `.env` mới):

- **Git Bash / macOS / Linux:**
  ```bash
  PTIT_AUTO_INGEST=false docker compose up -d --force-recreate backend
  ```
  *(Nếu cả stack chưa chạy: `PTIT_AUTO_INGEST=false docker compose up -d`.)*

- **PowerShell (Windows):**
  ```powershell
  $env:PTIT_AUTO_INGEST="false"; docker compose up -d --force-recreate backend
  ```
  *(Nếu cả stack chưa chạy: `$env:PTIT_AUTO_INGEST="false"; docker compose up -d`.)*

---

## Bước 2 — Chạy `school-server` và kiểm tra luồng ký

Mở **terminal 1** tại thư mục gốc repo:

```bash
node shell/school-server/server.mjs
```

Khi thấy dòng sau là đã sẵn sàng (giữ nguyên terminal này mở):

```text
School server: http://0.0.0.0:8787/identity (B24DCCN001)
```

Kiểm tra nhanh kết nối giữa `school-server` và backend ở một terminal khác:

```bash
node shell/school-server/check.mjs
```

Kết quả chuẩn (exit code `0`):

```json
{"real":200,"forgedSignature":401,"changedName":401,"expired":401,"replay":401}
```

---

## Bước 3 — Cài đặt và chạy Expo (`shell/app`)

Mở **terminal 2**, cài gói và đăng nhập Expo CLI:

```bash
cd shell/app
npm install
npx expo login
```

Trên điện thoại, mở app **Expo Go** và đăng nhập bằng **cùng tài khoản Expo** vừa dùng ở `npx expo login`.

> Mặc định trong `shell/app/theme.ts`, `CHAT_URL` là `http://localhost:5173` và `SCHOOL_URL` là `http://localhost:8787` (chỉ dùng được trên iOS Simulator). Với điện thoại thật hoặc Android Emulator, cần truyền 2 biến `EXPO_PUBLIC_CHAT_URL` và `EXPO_PUBLIC_SCHOOL_URL`.

### Cách A — Điện thoại thật (iPhone / Android) cùng Wi-Fi hoặc Hotspot

1. Lấy địa chỉ IPv4 mạng LAN của máy tính:
   - Windows: chạy `ipconfig`, xem dòng `IPv4 Address` của card mạng đang kết nối cùng điện thoại (ví dụ `192.168.1.15`).
   - macOS: chạy `ipconfig getifaddr en0`.
2. Chạy Expo (thay `<IP_LAN>` bằng IP vừa lấy):
   - **Git Bash / macOS / Linux:**
     ```bash
     EXPO_PUBLIC_CHAT_URL="http://<IP_LAN>:5173" EXPO_PUBLIC_SCHOOL_URL="http://<IP_LAN>:8787" npx expo start
     ```
   - **PowerShell (Windows):**
     ```powershell
     $env:EXPO_PUBLIC_CHAT_URL="http://<IP_LAN>:5173"; $env:EXPO_PUBLIC_SCHOOL_URL="http://<IP_LAN>:8787"; npx expo start
     ```
3. Quét mã QR hiện trên terminal:
   - **iPhone:** mở ứng dụng **Camera** mặc định quét QR → bấm mở bằng **Expo Go**.
   - **Android:** mở ứng dụng **Expo Go** → chọn **Scan QR code**.

### Cách B — Android Emulator

- **Git Bash / macOS / Linux:**
  ```bash
  EXPO_PUBLIC_CHAT_URL="http://10.0.2.2:5173" EXPO_PUBLIC_SCHOOL_URL="http://10.0.2.2:8787" npx expo start --android
  ```
- **PowerShell (Windows):**
  ```powershell
  $env:EXPO_PUBLIC_CHAT_URL="http://10.0.2.2:5173"; $env:EXPO_PUBLIC_SCHOOL_URL="http://10.0.2.2:8787"; npx expo start --android
  ```

### Cách C — iOS Simulator (macOS)

```bash
npx expo start --ios
```

---

## Bước 4 — Kiểm tra luồng chạy thành công

1. Màn **Trang chủ** ứng dụng vỏ hiển thị dòng *"Xin chào, `<tên SV>`"* (chứng tỏ app đã gọi được `school-server`).
2. Bấm ô **Trợ lý hỏi đáp** → WebView mở `/chat?embed=1`, tự hoàn tất đăng nhập và vào thẳng khung chat kèm danh sách câu hỏi phổ biến.

> **Cách dự phòng (không cần điện thoại):** Nếu chỉ cần kiểm tra nhanh giao diện di động trên máy tính, mở Chrome DevTools ở chế độ thiết bị di động (`390×844`) và truy cập `http://localhost:5173/chat` (đăng nhập bằng mã sinh viên).

---

## Xử lý lỗi hay gặp

| Triệu chứng / Lỗi | Nguyên nhân & Cách xử lý |
|---|---|
| `You're signed in to Expo CLI as ..., but not signed in to Expo Go` hoặc `You need to be signed in to Expo Go and Expo CLI` | Expo Go SDK 58 yêu cầu đăng nhập **cùng 1 tài khoản** ở cả hai bên. Chạy `npx expo login` trên máy tính và đăng nhập đúng tài khoản đó trong app Expo Go trên điện thoại. |
| Trang chủ không hiện tên SV, hoặc mở **Trợ lý hỏi đáp** chờ 10 giây rồi chuyển sang màn đăng nhập | Điện thoại chưa kết nối được tới máy tính:<br>1. Trên iPhone: vào **Cài đặt → Expo Go → Mạng cục bộ (Local Network)** và bật lên.<br>2. Mở Safari/Chrome trên điện thoại thử vào `http://<IP_LAN>:5173/chat` để kiểm tra thông mạng.<br>3. Trên Windows: chuyển Wi-Fi sang chế độ **Private** và mở Windows Firewall cho các cổng `5173`, `8787`, `8081`.<br>4. Nếu Wi-Fi trường/quán chặn giao tiếp nội bộ, bật **Personal Hotspot** trên điện thoại rồi cho máy tính kết nối vào. |
| Tự đăng nhập xong nhưng tải lại trang bị mất phiên trên iOS | Đặt `COOKIE_SECURE=false` trong `.env` rồi recreate backend (`docker compose up -d --force-recreate backend`). |
| `node shell/school-server/check.mjs` báo `real: 503` | Backend chưa nhận `SHELL_SHARED_SECRET`. Kiểm tra `.env` và chạy `docker compose up -d --force-recreate backend` (không dùng `docker compose restart`). |
| `school-server` thoát ngay với thông báo `Thiếu SHELL_SHARED_SECRET` | Chưa khai báo `SHELL_SHARED_SECRET` trong file `.env` ở thư mục gốc repo. |
