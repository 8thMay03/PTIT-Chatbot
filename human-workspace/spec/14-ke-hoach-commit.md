# Plan 14 — Một commit duy nhất cho nhánh `feat/schema-theo-quyen`

> **Trạng thái: Chờ duyệt** (lập 2026-12-01, Claude Code). User tự chạy lệnh git (quy định chung: agent không commit).
> Commit **sau khi** plan 13 (sửa lỗi review) xong và test đạt. Trước khi commit chạy lại: `cd backend; pytest` · `cd frontend; npm run typecheck; npx vitest run; npm run build; npm run check:bundle`.
> Đã quét bí mật (key Gemini/OpenAI, `SHELL_SHARED_SECRET`, `CONFIG_ENCRYPTION_KEY` thật) trên mọi file dự kiến commit: **không có**. `.env` đã bị `.gitignore` chặn.

## Trước khi commit
1. Chuyển bản nguồn .md của tài liệu thử ra khỏi `data/` (22 test kho tài liệu quét mọi `*.md` trong `data/` và fail vì 2 file này):
   ```bash
   mkdir -p documents/test-data && mv data/test/so-tay-thu-nghiem-v1.md data/test/so-tay-thu-nghiem-v2.md documents/test-data/
   ```
2. Plan 13 đã xong (Claude Code kiểm 2026-12-01: FE typecheck ✅, vitest 64 tệp / 492 pass, build ✅, check:bundle ✅; pytest 1756 pass — 24 fail còn lại đều do môi trường: 22 do 2 file .md ở bước 1, 2 do chạy trong container có `.env` thật, chạy với môi trường sạch thì pass).

## Đưa vào commit
| Nhóm | Đường dẫn |
|---|---|
| Backend | `backend/app/**`, `backend/alembic/versions/0010…0014`, `backend/scripts/{create_student,seed_suggested_questions,cleanup_legacy_users}.py`, `backend/tests/**` |
| Frontend | `frontend/{index.html,admin.html,components.json,tsconfig.json,package.json,package-lock.json,vite.config.js,nginx.conf}`, `frontend/scripts/check-bundle.mjs`, `frontend/src/**` (chat, admin, api, components/ui, components/app, ui, assets, lib, styles…) |
| Ứng dụng vỏ | `shell/app/**`, `shell/school-server/**` (`node_modules/` đã bị `.gitignore` chặn) |
| Cấu hình gốc | `.env.example`, `.gitignore` |
| Tài liệu cho Khánh / agent | `human-workspace/spec/**` (00–14, gồm `12-huong-dan-cho-khanh.md`) |
| Thiết kế | `documents/chuong-2/README.md`, `documents/chuong-2/ui/**` (board v2 — nguồn thiết kế của code), `documents/chuong-2/VP_imgs/**`, `documents/chuong-2/import/Sequence Diagram3.jpg`, `documents/Mục lục báo cáo nhóm 5.docx.md` |
| Quyển (chỉ văn bản) | `documents/quyen/quyet-dinh-viet-quyen.md`, `documents/quyen/ke-hoach-chuong-3.md`, `documents/quyen/review/**`, `documents/quyen/anh-chuong-3/**` |
| Dữ liệu thử | `data/test/*.docx` (sổ tay thử v1/v2 — hướng dẫn Khánh dùng); bản nguồn `.md` chuyển sang `documents/test-data/` (xem mục Trước khi commit) |
| Tài liệu cũ đã sửa 1 dòng | `documents/01-project-overview.md`, `02-prd.md`, `03-srs.md` (dòng đánh dấu "cũ, không dùng") |

## Không đưa vào commit
| Đường dẫn | Lý do |
|---|---|
| `data/datasets/**` (5,1 MB) | Bản sao tệp đã tải lên trên máy Ngọc, gắn với CSDL máy Ngọc; Khánh tự nạp |
| `human-workspace/images/**`, `human-workspace/task/**` | Ảnh chụp / ghi chú riêng của Ngọc trong lúc làm |
| `documents/quyen/*.docx`, `*.pdf`, `documents/chuong-2/van-ban/chuong-2.docx` (~15 MB) | Bản quyển nhị phân, đổi liên tục; gửi thầy qua kênh riêng — **user chốt** nếu muốn lưu trong repo |
| `CLAUDE.md`, `GEMINI.md` | Chỉ dẫn agent trỏ tới `agent-workspace/` (đã bị `.gitignore`) — Khánh không dùng; **user chốt** nếu muốn commit |

## Lệnh (user chạy, Git Bash tại gốc repo)
```bash
git add backend frontend shell .env.example .gitignore human-workspace/spec data/test/*.docx documents/test-data \
  documents/01-project-overview.md documents/02-prd.md documents/03-srs.md \
  documents/chuong-2/README.md documents/chuong-2/ui documents/chuong-2/VP_imgs \
  "documents/chuong-2/import/Sequence Diagram3.jpg" "documents/Mục lục báo cáo nhóm 5.docx.md" \
  documents/quyen/quyet-dinh-viet-quyen.md documents/quyen/ke-hoach-chuong-3.md \
  documents/quyen/review documents/quyen/anh-chuong-3
git status --short | grep -v '^??'      # soát lại: không có .env, data/datasets, human-workspace/images
git commit -F commit-msg.txt             # nội dung ở mục dưới, lưu tạm ra file rồi xóa sau
```
- Cảnh báo `LF will be replaced by CRLF` khi add là bình thường, không ảnh hưởng.
- `git add backend` chỉ lấy file không bị `.gitignore` (bỏ qua `backend/storage/`, `__pycache__`).

## Nội dung commit
```
feat: dua code ve dung thiet ke Chuong 2 va lam lai giao dien chat + quan tri

- CSDL theo muc 2.6: migration 0010-0014 (doi ten theo quyen, 5 bang moi, CHECK/NOT NULL,
  status tai lieu, FK conversations.user_id)
- CN01 dang nhap ma SV + ung dung vo (HMAC); chat bat buoc dang nhap
- API moi: nguon trich dan, cau hoi pho bien, danh gia, phan hoi, metadata/xoa mem/thay phien ban,
  phong ban nhom tri thuc, bo nho dem (CN13, huy dem QT6)
- Pipeline: tach prepare_query/iter_answer_context, QT1/QT2 answer_control, QT3 loc hieu luc,
  6 co thuc nghiem Bang 2.25; LLM loi tra answer_status=error, khong tra doan thay the
- Nap tai lieu: nhung theo lo, timeout cau hinh duoc
- Frontend TypeScript tach 2 app (chat, admin): Tailwind v4 + shadcn/ui + Sonner + Vaul + Motion,
  bento cau hoi pho bien, hien chu theo toc do den, the loi/thu lai
- Ung dung vo shell/app + may chu gia lap shell/school-server
- Huong dan cho Khanh: human-workspace/spec/12-huong-dan-cho-khanh.md
```
(Có thể viết tiếng Việt có dấu nếu terminal của user dùng UTF-8.)

## Sau commit
- `git push -u origin feat/schema-theo-quyen`, tạo PR vào `dev`, gửi Khánh link + `12-huong-dan-cho-khanh.md`.
