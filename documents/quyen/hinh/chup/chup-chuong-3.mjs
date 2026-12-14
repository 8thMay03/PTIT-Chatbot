// Chụp ảnh Chương 3 (quyet-dinh-viet-quyen.md mục 4c). Không ghi dữ liệu: form tải lên và hộp thoại phiên bản chỉ điền rồi hủy.
// node chup-chuong-3.mjs <thư mục ra> [mob|adm|khanh|ngoc]
//   khanh: ảnh phụ thuộc kho Sổ tay D26 (3.1b, 3.2a-d, 3.3b); ngoc: ảnh không phụ thuộc kho (3.3a, 3.4a, 3.4b, 3.5)
// env: STUDENT_ID, STUDENT_PASSWORD, ADMIN_EMAIL, ADMIN_PASSWORD, UPLOAD_FILE (tệp chọn sẵn trong form, không tải lên), BASE_URL (mặc định http://localhost:5173)
import { chromium } from "playwright-core";
import fs from "node:fs";
import path from "node:path";

const OUT = path.resolve(process.argv[2] ?? "anh");
const ONLY = process.argv[3];
fs.mkdirSync(OUT, { recursive: true });
const BASE = process.env.BASE_URL ?? "http://localhost:5173";
const Q_OK = process.env.Q_OK ?? "Mất thẻ sinh viên thì làm lại ở đâu, lệ phí bao nhiêu?";
const Q_NO = process.env.Q_NO ?? "Phí gửi xe máy theo tháng ở cơ sở Hà Đông là bao nhiêu?";
const log = (...a) => console.log(new Date().toISOString().slice(11, 19), ...a);
const missing = [];

async function shot(page, name, target) {
  await page.waitForTimeout(1200);
  const file = path.join(OUT, `${name}.png`);
  if (target) await target.screenshot({ path: file });
  else await page.screenshot({ path: file });
  log("shot", name);
}
const KHANH_ADMIN = ["3.3b các đoạn đã chia"];
async function step(name, fn) {
  if (ONLY === "khanh" && name.startsWith("3.") && !name.startsWith("3.1") && !name.startsWith("3.2") && !KHANH_ADMIN.includes(name)) return;
  if (ONLY === "ngoc" && KHANH_ADMIN.includes(name)) return;
  try {
    await fn();
  } catch (e) {
    missing.push(name);
    log("SKIP", name, String(e.message || e).split("\n")[0]);
  }
}
const visible = (locator) => locator.filter({ visible: true }).first();

async function ask(page, q) {
  const box = visible(page.locator("textarea"));
  await box.fill(q);
  await box.press("Enter");
  await page.waitForTimeout(3000);
  await page.waitForFunction(() => !document.querySelector('[aria-label="Dừng"], [aria-label="Dừng trả lời"]'), null, { timeout: 300000 });
  await page.waitForTimeout(2500);
}

async function mobile(browser) {
  const ctx = await browser.newContext({ viewport: { width: 390, height: 844 }, deviceScaleFactor: 3, isMobile: true, hasTouch: true, reducedMotion: "reduce" });
  const page = await ctx.newPage();
  await page.goto(`${BASE}/login`, { waitUntil: "networkidle" });
  const inputs = page.locator("form input");
  await inputs.nth(0).fill(process.env.STUDENT_ID);
  await inputs.nth(1).fill(process.env.STUDENT_PASSWORD);
  await page.locator("form button[type=submit]").click();
  await page.waitForURL(/\/chat/, { timeout: 15000 });
  const newChat = () => visible(page.getByRole("button", { name: "Hội thoại mới" })).click();

  await step("3.1b hội thoại mới", async () => {
    await newChat();
    await shot(page, "3-1b-hoi-thoai-moi");
  });
  await step("3.2a câu trả lời", async () => {
    await ask(page, Q_OK);
    await shot(page, "3-2a-cau-tra-loi");
    await visible(page.locator("button.citation-chip")).scrollIntoViewIfNeeded();
    await shot(page, "3-2a-cau-tra-loi-co-trich-dan");
  });
  await step("3.2b danh sách nguồn", async () => {
    await visible(page.locator("button.citation-chip")).click();
    await shot(page, "3-2b-danh-sach-nguon");
  });
  await step("3.2c đoạn gốc", async () => {
    const whole = page.getByRole("button", { name: /Xem cả Điều/ });
    if (await whole.count()) await visible(whole).click();
    await shot(page, "3-2c-doan-goc");
    await page.keyboard.press("Escape");
    await page.waitForTimeout(500);
    await page.keyboard.press("Escape");
    await page.waitForTimeout(500);
  });
  await step("3.2d không đủ căn cứ", async () => {
    await page.goto(`${BASE}/chat`, { waitUntil: "networkidle" });
    await newChat();
    await page.waitForTimeout(1000);
    await ask(page, Q_NO);
    await shot(page, "3-2d-khong-du-can-cu");
  });
  await ctx.close();
}

async function documentsList(page) {
  const docs = await page.evaluate(async () => (await fetch("/api/documents", { credentials: "include" })).json());
  return Array.isArray(docs) ? docs : docs.items ?? docs.documents ?? [];
}
async function pickDay(page, scope, label, day) {
  await scope.getByRole("button", { name: label, exact: true }).first().click();
  await page.locator("[data-radix-popper-content-wrapper] button").filter({ hasText: new RegExp(`^${day}$`) }).first().click();
}

async function admin(browser) {
  // Khung 1024 px giữ form/hộp thoại ≈ 770 px CSS để chữ ≈ 8 pt khi in 16 cm; bảng chụp ở 1280 px, in trang ngang.
  const NARROW = { width: 1024, height: 1500 };
  const WIDE = { width: 1280, height: 1000 };
  const ctx = await browser.newContext({ viewport: NARROW, deviceScaleFactor: 2, reducedMotion: "reduce" });
  const page = await ctx.newPage();
  await page.goto(`${BASE}/admin`, { waitUntil: "networkidle" });
  await page.locator("input[type=email]").fill(process.env.ADMIN_EMAIL);
  await page.locator("input[type=password]").fill(process.env.ADMIN_PASSWORD);
  await page.locator("button[type=submit]").click();
  await page.getByRole("navigation", { name: "Điều hướng quản trị" }).waitFor({ timeout: 15000 });
  const main = page.locator("main").first();
  const docs = await documentsList(page);
  log("tài liệu:", docs.map((d) => `${d.title} [${d.status} v${d.version}]`).join("; "));

  await step("3.3a form tải lên", async () => {
    await page.goto(`${BASE}/admin/documents/new`, { waitUntil: "networkidle" });
    if (process.env.UPLOAD_FILE) await page.locator("input[type=file]").first().setInputFiles(process.env.UPLOAD_FILE);
    await page.getByRole("combobox", { name: "Nhóm tri thức" }).click();
    await page.getByRole("option").first().click();
    await pickDay(page, page, "Ngày ban hành", 1);
    await page.keyboard.press("Escape");
    await shot(page, "3-3a-form-tai-len", main);
  });
  await step("3.3b các đoạn đã chia", async () => {
    const doc =
      docs.find((d) => d.status === "active" && /sổ tay/i.test(`${d.title} ${d.file_name}`) && /d26/i.test(`${d.title} ${d.file_name}`)) ??
      docs.find((d) => d.status === "active" && /d26/i.test(`${d.title} ${d.file_name}`)) ??
      docs.find((d) => d.status === "active");
    await page.goto(`${BASE}/admin/documents/${encodeURIComponent(doc.id)}`, { waitUntil: "networkidle" });
    await page.waitForTimeout(2500);
    const tab = page.getByRole("tab", { name: /Theo Điều, Khoản/ });
    const card = page.locator('[data-slot="card"]').filter({ has: tab }).last();
    await tab.scrollIntoViewIfNeeded();
    await shot(page, "3-3b-cac-doan", (await card.count()) ? card : main);
  });
  const versioned = docs.find((d) => d.status === "superseded") ?? docs.find((d) => d.status === "active");
  const groupPage = `${BASE}/admin/groups/${encodeURIComponent(versioned?.dataset_id ?? "")}`;
  await step("3.4a hộp thoại phiên bản", async () => {
    await page.setViewportSize(WIDE);
    await page.goto(groupPage, { waitUntil: "networkidle" });
    await page.waitForTimeout(1500);
    const active =
      docs.find((d) => d.status === "active" && d.supersedes_id) ??
      docs.find((d) => d.status === "active" && d.dataset_id === versioned.dataset_id);
    const row = visible(page.locator("tr").filter({ hasText: active.file_name }).filter({ has: page.getByRole("button", { name: "Thao tác" }) }));
    await row.getByRole("button", { name: "Thao tác" }).click();
    await page.getByRole("menuitem", { name: /Cập nhật phiên bản/ }).click();
    const dialog = page.getByRole("dialog");
    if (process.env.UPLOAD_FILE) await dialog.locator("input[type=file]").setInputFiles(process.env.UPLOAD_FILE);
    await shot(page, "3-4a-hop-thoai-phien-ban", dialog);
    await dialog.getByRole("button", { name: "Hủy" }).click();
    await page.setViewportSize(NARROW);
  });
  await step("3.4b danh sách có bản đã bị thay thế", async () => {
    const old = docs.find((d) => d.status === "superseded");
    if (!old) throw new Error("kho chưa có tài liệu đã bị thay thế");
    await page.setViewportSize(WIDE);
    await page.goto(groupPage, { waitUntil: "networkidle" });
    await page.getByPlaceholder(/Tìm theo tên văn bản/).fill(old.title);
    await page.waitForTimeout(2000);
    await shot(page, "3-4b-danh-sach-phien-ban", main);
    await page.setViewportSize(NARROW);
  });
  await step("3.5 cấu hình", async () => {
    await page.goto(`${BASE}/admin/config`, { waitUntil: "networkidle" });
    await page.waitForTimeout(2000);
    await shot(page, "3-5-cau-hinh", main);
  });
  await ctx.close();
}

const browser = await chromium.launch({ channel: process.env.CHROME_CHANNEL ?? "chrome", headless: true });
try {
  if (!ONLY || ONLY === "mob" || ONLY === "khanh") await mobile(browser);
  if (!ONLY || ONLY === "adm" || ONLY === "khanh" || ONLY === "ngoc") await admin(browser);
} finally {
  await browser.close();
}
log(missing.length ? `THIẾU: ${missing.join("; ")}` : "Đủ ảnh");
