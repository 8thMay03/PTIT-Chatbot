// Chụp mốc giao diện (plan 15 S0/S8): mọi màn chat (điện thoại + web) và admin, giảm chuyển động để ảnh ổn định.
// node baseline.mjs <thư mục ra>   (env: STUDENT_PASSWORD, ADMIN_PASSWORD)
import { chromium } from "playwright-core";
import fs from "node:fs";
import path from "node:path";

const OUT = path.resolve(process.argv[2]);
fs.mkdirSync(OUT, { recursive: true });
const BASE = "http://localhost:5173";
const Q = "Mất thẻ sinh viên thì làm lại ở đâu, lệ phí bao nhiêu?";
const log = (...a) => console.log(new Date().toISOString().slice(11, 19), ...a);

async function shot(page, name) {
  await page.waitForTimeout(1200);
  await page.screenshot({ path: path.join(OUT, `${name}.png`) });
  log("shot", name);
}
async function step(name, fn) {
  try { await fn(); } catch (e) { log("SKIP", name, String(e.message || e).split("\n")[0]); }
}
async function waitDone(page) {
  await page.getByRole("button", { name: "Hữu ích", exact: true }).last().waitFor({ timeout: 300000 });
}

async function chat(browser, label, viewport) {
  const ctx = await browser.newContext({ viewport, reducedMotion: "reduce", hasTouch: label === "mob", isMobile: label === "mob" });
  const page = await ctx.newPage();
  await step(`${label} login`, async () => {
    await page.goto(`${BASE}/login`, { waitUntil: "networkidle" });
    await shot(page, `${label}-01-login`);
    const inputs = page.locator("form input");
    await inputs.nth(0).fill("B24DCCN001");
    await inputs.nth(1).fill("sai-mat-khau");
    await page.locator("form button[type=submit]").click();
    await shot(page, `${label}-02-login-error`);
    await inputs.nth(1).fill(process.env.STUDENT_PASSWORD);
    await page.locator("form button[type=submit]").click();
    await page.waitForURL(/\/chat/, { timeout: 15000 });
    await shot(page, `${label}-03-home`);
  });
  await step(`${label} answer`, async () => {
    const box = page.locator("textarea").first();
    await box.fill(Q);
    await box.press("Enter");
    await waitDone(page);
    await shot(page, `${label}-04-answer`);
  });
  await step(`${label} sources`, async () => {
    await page.locator("button.citation-chip").first().click();
    await shot(page, `${label}-05-sources`);
    const whole = page.getByRole("button", { name: /Xem cả Điều/ }).first();
    if (await whole.count()) {
      await whole.click();
      await shot(page, `${label}-06-original`);
    }
    const back = page.getByRole("button", { name: "Quay lại câu trả lời" });
    if (await back.count()) await back.first().click();
    await page.waitForTimeout(500);
    await page.keyboard.press("Escape");
    await page.waitForTimeout(500);
    await page.keyboard.press("Escape");
  });
  await step(`${label} feedback`, async () => {
    await page.getByRole("button", { name: "Không hữu ích", exact: true }).last().click();
    await shot(page, `${label}-07-feedback`);
    await page.keyboard.press("Escape");
  });
  await step(`${label} history`, async () => {
    if (label === "mob") {
      await page.getByRole("button", { name: "Lịch sử hội thoại" }).first().click();
      await shot(page, `${label}-08-history`);
      await page.keyboard.press("Escape");
    }
  });
  await ctx.close();
}

async function admin(browser) {
  const ctx = await browser.newContext({ viewport: { width: 1440, height: 900 }, reducedMotion: "reduce" });
  const page = await ctx.newPage();
  await step("admin login", async () => {
    await page.goto(`${BASE}/admin`, { waitUntil: "networkidle" });
    await shot(page, "adm-01-login");
    await page.locator("input[type=email]").fill("admin@gmail.com");
    await page.locator("input[type=password]").fill("sai");
    await page.locator("button[type=submit]").click();
    await shot(page, "adm-02-login-error");
    await page.locator("input[type=password]").fill(process.env.ADMIN_PASSWORD);
    await page.locator("button[type=submit]").click();
    await page.getByRole("navigation", { name: "Điều hướng quản trị" }).waitFor({ timeout: 15000 });
    await shot(page, "adm-03-documents");
  });
  for (const [name, url] of [["adm-04-upload", "/admin/documents/new"], ["adm-06-feedback", "/admin/feedback"], ["adm-07-config", "/admin/config"]]) {
    await step(name, async () => {
      await page.goto(`${BASE}${url}`, { waitUntil: "networkidle" });
      await shot(page, name);
    });
  }
  await step("adm-05-document", async () => {
    const docs = await page.evaluate(async () => (await fetch("/api/documents", { credentials: "include" })).json());
    const list = Array.isArray(docs) ? docs : docs.items ?? docs.documents ?? [];
    const active = list.find((d) => d.status === "active") ?? list[0];
    await page.goto(`${BASE}/admin/documents/${encodeURIComponent(active.id)}`, { waitUntil: "networkidle" });
    await shot(page, "adm-05-document");
    const review = list.find((d) => d.status === "needs_review");
    if (review) {
      await page.goto(`${BASE}/admin/documents/${encodeURIComponent(review.id)}/review`, { waitUntil: "networkidle" });
      await shot(page, "adm-08-review");
    }
  });
  await ctx.close();
}

const browser = await chromium.launch({ channel: "chrome", headless: true });
try {
  const only = process.env.ONLY;
  if (!only || only === "adm") await admin(browser);
  if (!only || only === "web") await chat(browser, "web", { width: 1440, height: 900 });
  if (!only || only === "mob") await chat(browser, "mob", { width: 390, height: 844 });
} finally {
  await browser.close();
}
