# Plan 15 — Refactor toàn bộ frontend về chuẩn Vite + React + TypeScript

> **Trạng thái: Đã duyệt** (user, 2026-12-01: "ok t push rồi bây giờ sẽ tiếp tục refactor" — sau commit `ac5d4f5`). Lập 2026-12-01 (Claude Code). Antigravity code. **User cho phép agent xóa file trong phạm vi plan này** (2026-12-01: "cho phép agent xóa luôn") — chỉ xóa file trong `frontend/` có tên trong `DANH-SACH-XOA.md`; mọi thứ đã nằm trong commit `ac5d4f5` nên khôi phục được.
> **Làm sau** plan 13 (sửa lỗi review) và commit theo plan 14 — để commit đó không lẫn việc dọn dẹp và có điểm quay lại.
> **Yêu cầu user:** bỏ toàn bộ `.js`/`.jsx` trong mã nguồn FE; **giao diện, hành vi, URL, bundle đầu ra giữ nguyên**; mã nguồn theo đúng chuẩn Vite React TS, không lẫn lộn.

## Hiện trạng (investigate 2026-12-01)
- 2 entry: `index.html` → `src/chat/main.tsx` (app sinh viên), `admin.html` → `src/admin/main.tsx` (app quản trị).
- Dò import từ 2 entry: chỉ **3 file JS** còn dùng — `api/client.js`, `api/errors.js`, `lib/markdown.js`. **94 file `.js/.jsx` khác + 47 file test** là giao diện cũ, không entry nào import (view gốc `App.jsx`, `ChatView.jsx`, `DatasetView.jsx`…; thư mục `landing/`, `auth/`, `datasets/`, `models/`, `settings/`, `student-settings/`, `lib/motion/`; `admin/AdminApp.jsx|AdminLogin.jsx|AdminShell.jsx`; đa số `components/*.jsx`, `api/*.js`, `lib/*.js`). `vitest` vẫn chạy test của chúng.
- CSS: chỉ `styles/tokens.css`, `ui/theme.css`, `chat/chat.css`, `admin/admin-app.css` được import; 20 file `styles/*.css` còn lại + `ui/calm.css` không dùng. `tokens.css` còn token của giao diện cũ (`--lp-*` landing…).
- Lớp API lẫn 3 kiểu: `client.js` + `errors.js` (cũ), `http.ts`, `student.ts`, `adminApi.ts`.
- `tsconfig.json` một file, `allowJs: true`, `include` liệt kê tay; `vite.config.js` là JS; chưa có ESLint (`07-checklist-chung.md` mục C).
- File quá dài, gộp nhiều component: `Sources.tsx` 632 dòng, `AnswerCard.tsx` 596, `ChatApp.tsx` 585, `DocumentPage.tsx` 551, `useSmoothText.ts` 510, `ingest.tsx` 510, `UploadPage.tsx` 509; `Panels.tsx` chứa nhiều component; `admin/shared.tsx` gom đủ thứ.
- Phụ thuộc không còn dùng sau khi dọn: `@tanstack/react-query`, `docx-preview`, `@fontsource/playfair-display`, `@fontsource/plus-jakarta-sans`, `@fontsource/readex-pro` (kiểm lại bằng `knip` ở bước S2). `next-themes` chỉ do `components/ui/sonner.tsx` dùng trong khi app chỉ có giao diện sáng. `src/lib/utils.ts` (clsx + tailwind-merge) không ai import vì code dùng gói `cn`.

## Quyết định đã chốt (chờ user duyệt cùng plan)
1. **Phạm vi "không còn JS":** toàn bộ `frontend/src/**` và cấu hình Vite chỉ còn `.ts/.tsx` (+ `.css`, `.svg`). Script công cụ chạy bằng Node trong `frontend/scripts/*.mjs` (`check-bundle`, `nginx-csp.test`, `nginx-smoke`) **giữ `.mjs`** — không thuộc mã nguồn app, Node 20 trong Docker không chạy `.ts` trực tiếp. `eslint.config.js` giữ `.js` theo đúng mẫu Vite.
2. **Cấu trúc thư mục đích** (theo mẫu `npm create vite@latest -- --template react-ts`, chia theo app/tính năng):
```
frontend/
  index.html  admin.html  vite.config.ts  eslint.config.js  components.json
  tsconfig.json  tsconfig.app.json  tsconfig.node.json
  src/
    apps/
      chat/                  # app sinh viên
        main.tsx  ChatRoot.tsx
        pages/               # LoginPage, ChatPage (từ ChatApp)
        components/          # AnswerCard/…, Sources/…, SuggestedBento, Composer, HistoryPanel, …
        hooks/               # useChat, useSmoothText
        lib/                 # format, smoothText (hàm thuần tách từ useSmoothText)
      admin/                 # app quản trị
        main.tsx  AdminRoot.tsx
        layout/              # AdminLayout, sidebar (tách từ shared.tsx)
        pages/               # Documents, Upload, Review, Document, Feedback, Config
        components/          # thành phần riêng của admin
        lib/                 # ingest, majors, nav
    components/
      ui/                    # shadcn (giữ nguyên, do CLI sinh)
      common/                # đổi tên từ components/app (CiteChip, EmptyState, ErrorAlert, StatusBadge, …)
    api/                     # http.ts (gộp client.js + errors.js + http.ts), student.ts, admin.ts, types.ts
    lib/                     # markdown.ts, notify.ts, utils.ts (cn)
    styles/                  # tokens.css (chỉ token đang dùng), theme.css
    test/setup.ts            # cấu hình chung cho vitest
    vite-env.d.ts
```
3. **Quy ước code** (ghi vào đầu plan, ESLint kiểm được thì bật luật):
   - Một component xuất ra / một file, tên file `PascalCase.tsx`; hook `useXxx.ts`; hàm thuần `camelCase.ts`. Mỗi file ≤ ~250 dòng; quá thì tách component con hoặc hàm thuần.
   - Named export, không default export (trừ nơi thư viện bắt buộc). Import bằng alias `@/…`, **không** dùng `../../`.
   - Không `any`, hạn chế `as` (chỉ ở ranh giới DOM/API, kèm comment lý do). Kiểu dữ liệu API ở `api/types.ts`.
   - Test đặt cạnh file (`X.test.tsx`), dùng `src/test/setup.ts`.
   - Class Tailwind dùng `cn` từ `@/lib/utils` (một nguồn duy nhất — chọn giữ gói `cn` hay clsx + tailwind-merge ở bước S2, bỏ cái còn lại).
4. **Không đổi hành vi:** không đổi chữ hiển thị, class, cấu trúc DOM mà test/CSS dựa vào, URL, API gọi, thứ tự event. Chỉ di chuyển, tách, đổi kiểu, gộp trùng lặp.
5. **TypeScript:** `tsconfig.app.json` theo mẫu Vite (`strict`, `noUnusedLocals`, `noUnusedParameters`, `noFallthroughCasesInSwitch`, `noUncheckedSideEffectImports`, `isolatedModules`, `moduleDetection: force`, `jsx: react-jsx`, bỏ `allowJs`), `include: ["src"]`; `tsconfig.node.json` cho `vite.config.ts`; `tsconfig.json` chỉ `references`. `typecheck` = `tsc -b`.
6. **ESLint:** flat config mẫu Vite: `@eslint/js`, `typescript-eslint` (recommended), `eslint-plugin-react-hooks`, `eslint-plugin-react-refresh`; thêm `@typescript-eslint/no-explicit-any: error`, `no-restricted-imports` cấm `../*` lên quá 1 cấp. Script `npm run lint`.

## Các bước
### S0. Chụp mốc trước khi refactor (Claude Code làm, trước khi Antigravity bắt đầu)
- Playwright chụp mọi màn của 18 board ở trạng thái hiện tại (điện thoại 390×844 + web 1440×900, admin 1440×900) + ghi `dist/bundle-report.json` và kích thước gzip từng entry. Lưu vào `documents/chuong-2/ui/v2/baseline-truoc-refactor/` để so ở bước cuối.

### S1. Công cụ (Antigravity)
- `npm install -D eslint @eslint/js typescript-eslint eslint-plugin-react-hooks eslint-plugin-react-refresh globals knip`.
- `vite.config.js` → `vite.config.ts` (thêm kiểu cho plugin `bundleReport`, `adminEntryFallback`; giữ nguyên `rollupOptions.input`, proxy, `test`). Thêm `test.setupFiles: ["src/test/setup.ts"]`.
- Tách tsconfig như quyết định 5; `package.json` scripts: `typecheck: tsc -b`, `lint: eslint .`, `knip: knip`.
- `knip.json`: entry = `index.html`, `admin.html`, `vite.config.ts`, `scripts/*.mjs`.

### S2. Lập danh sách và xóa file thừa (Antigravity)
- Chạy `npx knip` → ghi kết quả vào `frontend/DANH-SACH-XOA.md` (sửa được, xóa sau): (a) file không entry nào dùng (dự kiến 94 + 47 test), (b) CSS không import (dự kiến 20 file `styles/*.css` trừ `tokens.css`, + `ui/calm.css`), (c) phụ thuộc không dùng. Đối chiếu với danh sách ở mục Hiện trạng; lệch thì ghi lý do.
- Xóa theo danh sách (Git Bash, gốc `frontend/`): `xargs -d '\n' rm -- < unused-files.txt` (`unused-files.txt` sinh từ knip). Trước khi xóa kiểm mỗi dòng nằm trong `frontend/src/`; không xóa gì ngoài `frontend/`. Xóa xong chạy ngay `typecheck`, `vitest`, `build`.
- Không dừng chờ user, làm tiếp S3. Phụ thuộc thừa: Antigravity sửa `package.json` tay rồi `npm install` (không dùng `npm uninstall`).

### S3. Lớp API và thư viện dùng chung
- Gộp `api/client.js` + `api/errors.js` + `api/http.ts` → `api/http.ts` một lớp duy nhất (fetch, lỗi có `status`, `errorMessage`, `errorStatus`, `isNetworkError`, stream NDJSON). `adminApi.ts` → `api/admin.ts`. `lib/markdown.js` → `lib/markdown.ts` (kiểu cho token markdown-it, giữ nguyên allowlist DOMPurify và class `doc-*`). Test JS tương ứng → `.test.ts`, giữ nguyên các ca.
- `components/app` → `components/common`; `lib/utils.ts` là nguồn duy nhất của `cn`.
- `components/ui/sonner.tsx`: bỏ `next-themes` (cố định `theme="light"`), bỏ gói khỏi `package.json`.

### S4. App sinh viên → `src/apps/chat/`
- Di chuyển bằng `mv` theo cây ở quyết định 2; sửa import sang `@/…`.
- Tách: `ChatApp.tsx` → `pages/ChatPage.tsx` + hook quản lý lịch sử (`hooks/useHistory.ts`) + component con; `AnswerCard.tsx` → thư mục `components/AnswerCard/` (khung bước, trạng thái từ chối/thiếu căn cứ/lỗi, phần sau `done`, phản hồi); `Sources.tsx` → `components/Sources/` (drawer điện thoại, panel web, thẻ nguồn, `SourceView`); `Panels.tsx` → `Composer.tsx`, `HistoryPanel.tsx`, …; `useSmoothText.ts` → hook mỏng + `lib/smoothText.ts` (hàm thuần `snapToWordBoundary`, `stabilizeMarkdown`, `splitMarkdownBlocks`, bộ ước lượng tốc độ).
- `chat/chat.css` (chỉ `.app-loading`) gộp vào `styles/theme.css`.

### S5. App quản trị → `src/apps/admin/`
- Như S4: `shared.tsx` tách thành `layout/AdminLayout.tsx`, `layout/Sidebar.tsx` và các component trong `components/`; `ingest.tsx` → `lib/ingest.ts` (luồng gọi API thuần) + `hooks/useIngest.ts` (trạng thái bước) nếu đang lẫn; `UploadPage`, `DocumentPage` tách form, hộp thoại, danh sách đoạn thành component con.
- `admin/admin-app.css` gộp vào `styles/theme.css`.

### S6. Token và CSS
- `styles/tokens.css`: chỉ giữ token được `theme.css`, component hoặc class Tailwind tham chiếu (grep `var(--…)` trong `src/`); bỏ token giao diện cũ. Giữ hệ 2 tầng primitive → semantic (learn.md 26/11). Sửa bằng Edit, không ghi đè cả file.

### S7. Kiểm tra cuối
- `npm run typecheck`, `npm run lint` (0 lỗi, 0 cảnh báo), `npx vitest run`, `npm run build`, `npm run check:bundle`, `npx knip` (không còn file/phụ thuộc thừa).
- `find src -name "*.js" -o -name "*.jsx"` → rỗng. `grep -rn "\.\./\.\./" src` → rỗng.
- Kích thước gzip JS ban đầu mỗi entry: chênh ≤ 5% so với mốc S0 (giảm thì tốt).
- Ghi số liệu thật vào Tiến độ.

### S8. Đối chiếu giao diện (Claude Code, khi review)
- Chụp lại đúng các màn ở S0, so từng cặp ảnh; lệch điểm ảnh ngoài vùng chữ động (thời gian, nội dung LLM) là lỗi phải sửa. Đo lại độ mượt chữ bằng phép đo plan 11.

## File sẽ sửa / tạo
- Tạo: `vite.config.ts`, `tsconfig.app.json`, `tsconfig.node.json`, `eslint.config.js`, `knip.json`, `src/test/setup.ts`, `src/apps/**`, `src/components/common/**`, `src/api/http.ts` (gộp), `src/lib/markdown.ts`, `DANH-SACH-XOA.md`, `unused-files.txt`.
- Sửa: `package.json`, `package-lock.json`, `tsconfig.json`, `index.html`, `admin.html` (đường dẫn entry mới), `scripts/check-bundle.mjs` (đường dẫn entry), `src/styles/tokens.css`, `src/styles/theme.css`, `src/components/ui/sonner.tsx`.
- Di chuyển (`mv`): toàn bộ `src/chat/**`, `src/admin/**` (phần TS), `src/components/app/**`, `src/ui/theme.css`.
- Xóa (Antigravity, S2 và S7): theo `unused-files.txt`, và các file cũ còn sót sau khi di chuyển/gộp (ghi thêm vào cuối `DANH-SACH-XOA.md` rồi xóa ở S7). Xong plan thì xóa luôn `DANH-SACH-XOA.md` và `unused-files.txt`.

## Rủi ro
- **Di chuyển hàng loạt làm hỏng import / test:** chạy `typecheck` + `vitest` sau từng thư mục, không dồn cuối.
- **Tách component đổi DOM → lệch giao diện:** giữ nguyên thẻ và class; S8 so ảnh trước/sau.
- **Dockerfile / nginx:** không đổi (build vẫn ra `dist/index.html` + `dist/admin.html`); kiểm `docker compose up -d --build frontend` chạy được.
- **Khánh đang dùng FE cũ:** không ảnh hưởng — Khánh chỉ làm backend RAG.
- **Xóa nhầm file đang dùng:** chỉ xóa theo knip đã đối chiếu với mục Hiện trạng; typecheck/vitest/build ngay sau mỗi lần xóa; sai thì lấy lại bằng `git show ac5d4f5:frontend/<đường dẫn>`.

## Tiêu chí xong
- Không còn `.js/.jsx` trong `frontend/src`; cấu trúc đúng quyết định 2; `knip` sạch; `lint` 0 lỗi.
- Typecheck, vitest, build, check:bundle đạt; gzip mỗi entry chênh ≤ 5%.
- Ảnh chụp các màn trước/sau trùng khớp (S8); độ mượt chữ đạt tiêu chí plan 11.

## Tiến độ
| Bước | Trạng thái |
|---|---|
| S0 (Claude Code) | ✅ 2026-12-01: 23 ảnh + `bundle.txt` (gzip ban đầu chat 248,46 kB, admin 275,02 kB) + `baseline.mjs` trong `documents/chuong-2/ui/v2/baseline-truoc-refactor/`. Ghi chú: chunk dùng chung `textarea-*.js` 215 kB gzip được cả 2 entry tải — tách chunk để app chat nhẹ hơn là **được khuyến khích** (giảm kích thước không tính là đổi đầu ra) |
| S1 | ✅ 2026-12-01: cài eslint/typescript-eslint/react-hooks/react-refresh/globals/knip/@types/node; tách `tsconfig.json` (`tsconfig.app.json` tạm giữ `allowJs: true` tới S3) + `tsconfig.node.json`; `vite.config.ts` + `src/test/setup.ts`; `eslint.config.js`, `knip.json`. `typecheck` đạt, `vitest` 64/64 (492 test), `build` + `check:bundle` đạt (chat 248,46 kB, admin 275,02 kB gzip); `lint` còn 46 lỗi/1 cảnh báo thuộc các file sẽ tách/xóa ở S2–S5 |
| S2 | ✅ 2026-12-01: lập `DANH-SACH-XOA.md` + `unused-files.txt`, xóa 159 file thừa (94 JS/JSX cũ + 44 test cũ + 21 CSS; giữ 3 test `client`/`errors`/`markdown` chuyển ở S3) và 6 gói thừa (`@fontsource/playfair-display`, `@fontsource/plus-jakarta-sans`, `@fontsource/readex-pro`, `@tanstack/react-query`, `docx-preview`, `date-fns`). `typecheck` đạt, `vitest` 20/20 (130 test), `build` + `check:bundle` đạt (chat 248,46 kB, admin 275,02 kB gzip), `lint` 46 lỗi / 0 cảnh báo |
| S3 | ✅ 2026-12-01: gộp `client.js` + `errors.js` + `http.ts` → `api/http.ts` (`http.test.ts`), `adminApi.ts` → `api/admin.ts`, `markdown.js` → `lib/markdown.ts` (`markdown.test.ts`), `components/app` → `components/common` (tách `groupTone.ts`), `lib/utils.ts` là nguồn duy nhất của `cn`, `sonner.tsx` bỏ `next-themes`, gỡ `cn` và `next-themes` khỏi `package.json`, bỏ `allowJs` khỏi `tsconfig.app.json`. `typecheck` đạt, `vitest` 20/20 (141 test), `build` + `check:bundle` đạt (chat 245,69 kB, admin 272,55 kB gzip) |
| S4 | ✅ 2026-12-01: chuyển `ui/theme.css` → `styles/theme.css` (gộp `.app-loading` từ `chat.css`), tách app sinh viên → `src/apps/chat/` (`lib/{format,smoothText,chatTurns,sources,answerHelpers}.ts`, `hooks/{useSmoothText,useChat,useHistory,useDesktop,useSourceDetail}.ts`, `components/{AnswerCard/*,Sources/*,ShellLoading,SuggestedBento,StreamingMarkdown,Composer,ConversationRow,HistoryPanel,HistoryButton,FeedbackSheet,LoginDesktopAside,ChatEmptyState}.tsx`, `pages/{LoginPage,ChatPage}.tsx`, `ChatRoot.tsx`, `main.tsx`), trỏ `index.html` + `check-bundle.mjs` sang `src/apps/chat/main.tsx`, ghi 21 file `src/chat/*` cũ vào `DANH-SACH-XOA.md`. `typecheck` đạt, `vitest` 27/27 (172 test), `lint` 0 lỗi trong `src/apps/chat/**` (còn 21 lỗi ở `src/chat/` cũ và `src/admin/`), `build` + `check:bundle` đạt (chat 246,55 kB, admin 272,56 kB gzip) |
| S5 | ✅ 2026-12-01 (Claude Code làm tiếp sau khi Antigravity hết lượt): chuyển `ConfigPage`, `FeedbackPage`, `ReviewPage` (+ test) vào `src/apps/admin/pages/`; tạo `apps/admin/{AdminRoot,main}.tsx` (dùng `LoginPage` đã tách); `admin.html` + `check-bundle.mjs` trỏ entry mới; xóa `src/chat/`, `src/admin/` cũ, `api/{client,errors}.js`, `errors.test.js` (đã đối chiếu: chat 31/31, admin 28/28 ca test, `http.test.ts` = 7 + 11 ca của 2 file cũ). Tách thêm: `api/http.ts` 533 dòng → `api/{errors,http,ndjson}.ts` và bỏ 4 hàm chỉ test dùng (`describeError`, `fieldErrors`, `isUnauthorized`, `isTimeoutError`, −11 ca test); `ChatPage` 355 → 286 (`ChatThread`, `MobileChatHeader`, `HistoryDrawer`, `useOnlineStatus`); `UploadPage` 340 → 298 (`DocumentInfoSection`); `ConfigPage` 322 → 128 (`lib/configRows`, `ExperimentFlagsCard`, `ModelsCard`, `UnsavedChangesBar`) |
| S6 | ✅ `styles/tokens.css` 645 → 118 dòng: bỏ bảng tối (2 app đặt cứng `data-theme="light"`) + `data-font-scale`, bỏ 236 biến không ai tham chiếu (giữ hệ 2 tầng primitive → semantic); mọi `var(--…)` trong `src/` đều có khai báo (trừ `--radix-*`, `--gap` do thư viện đặt lúc chạy) |
| S7 | ✅ `typecheck` 0 lỗi · `lint` 0 lỗi/0 cảnh báo · `vitest` 19 tệp / 119 test · `build` ✅ · `check:bundle` ✅ (gzip JS ban đầu: chat 246,83 kB so với mốc 248,46; admin 273,29 so với 275,02) · `knip` sạch (xóa thêm `components/ui/{scroll-area,sonner,tooltip}.tsx`, `knip.json` bỏ qua export sẵn có của shadcn) · 0 file `.js/.jsx` trong `src/`, 0 import `../`, 0 `any`, 0 default export; đã xóa `DANH-SACH-XOA.md`, `unused-files.txt` |
| S8 (Claude Code) | ✅ Chụp lại 23 màn (`documents/chuong-2/ui/v2/sau-refactor/`). Lệch 0,3–7,4 % điểm ảnh ở vùng chữ, **do một nguyên nhân**: S3 thay gói `cn` bằng `@/lib/utils` (clsx + tailwind-merge chuẩn shadcn) — gói `cn` cũ gộp sai, làm rơi class ghi đè (vd. `text-[15px]` bị `text-sm` mặc định đè). Đối chiếu 3 màn (M1, M8 góp ý, A7) với board thiết kế: **bản sau khớp board**, bản trước lệch → chấp nhận, coi là sửa lỗi. Độ mượt chữ: câu 246 ký tự — 0 lần đứng yên khi còn chữ chờ, 0 lần tụt chiều cao |

## Bổ sung theo yêu cầu user trong lúc refactor (2026-12-01, Claude Code làm)
| Yêu cầu | Đã làm |
|---|---|
| Thanh cuộn sidebar thô, phải nổi đè lên thay vì chiếm cột riêng | `HistoryPanel` dùng `components/ui/scroll-area.tsx` (Radix, lấy lại từ `ac5d4f5`): thanh 8px nổi ở mép phải, chỉ hiện khi rê chuột/cuộn; viewport ép `block` để tiêu đề dài vẫn có "…" |
| Sidebar phải thu gọn được | Nút "Thu gọn thanh bên" ở đầu sidebar web; khi thu gọn còn `SidebarRail` (Mở thanh bên + Hội thoại mới) góc trên trái; co giãn 280ms (`DesktopSidebar`), nhớ trạng thái qua `localStorage` (`useSidebarOpen`); test trong `ChatPage.test.tsx` |
| Không render dấu gạch ngang dài, câu chữ tự nhiên | Bỏ "—" khỏi mọi chuỗi hiển thị FE (lời giới thiệu, chân trang đăng nhập, "Chọn đơn vị ban hành", ghi chú cờ, ô trống → "Chưa có" / "Không thời hạn" / "(Không có câu hỏi)"); backend `citations._build_locator`: "Điều 2. Thẻ sinh viên — Khoản 1, 2" → "Điều 2. Thẻ sinh viên (Khoản 1, 2)" (sửa test `test_citations`, `test_legal_metadata`). Câu do LLM sinh không sửa (không sửa prompt) |
| Ô bento "Học phí mỗi tín chỉ…" bị cắt chữ | Hàng lưới `auto-rows-[minmax(104px,auto)]` / `lg:…116px` thay chiều cao cố định → ô cao theo nội dung |
| (thêm) "D24 · CN" giống máy | `cohortLine` hiện tên ngành ("D24 · Công nghệ thông tin") như board M2; `majors.ts` chuyển sang `src/lib/` dùng chung |

Kiểm tra cuối: typecheck 0 · lint 0 · vitest 19 tệp / 121 test · build ✅ · check:bundle ✅ (chat 251,71 kB, +1,3 % so với mốc do thêm ScrollArea; admin 273,41 kB) · knip sạch · pytest 1757 pass, 1 fail chỉ khi chạy với `.env` thật (`test_safe_embedding_startup`, pass ở môi trường sạch).

## Câu hỏi cho Claude Code
(trống)
