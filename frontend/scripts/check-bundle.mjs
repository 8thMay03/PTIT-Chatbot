#!/usr/bin/env node
/**
 * Kiểm JS tải ban đầu của 2 entry mới (chat `index.html` và admin `admin.html`).
 *
 * Mặc định build lại vào `dist/` với BUNDLE_REPORT=1 rồi đọc
 * `dist/bundle-report.json` (plugin trong vite.config.js). Truyền `--no-build`
 * để dùng bản build sẵn có, `--out-dir <dir>` để đổi thư mục.
 *
 * Fail khi:
 *   - thiếu chunk entry của `src/chat/main.tsx` hoặc `src/admin/main.tsx`;
 *   - JS tải ban đầu của chat chứa module `src/admin/**`, `docx-preview` hoặc chunk admin;
 *   - JS tải ban đầu của admin chứa module `src/chat/**` hoặc chunk chat;
 *   - tổng gzip JS ban đầu của chat vượt ngưỡng cho phép.
 */
import { existsSync, readFileSync } from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { gzipSync } from "node:zlib";

const FRONTEND_ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..");
// Đo thực tế sau F1–F8: 248.455 B (248.46 kB) gzip; ngưỡng đặt +10%.
const CHAT_MAX_GZIP_BYTES = 273_301;

const ADMIN_FORBIDDEN_IN_CHAT = [
  /^src\/admin\//,
  /(^|\/)node_modules\/docx-preview\//,
];

const CHAT_FORBIDDEN_IN_ADMIN = [
  /^src\/chat\//,
];

const ENTRIES = [
  {
    name: "chat (index.html)",
    module: "src/chat/main.tsx",
    forbidden: ADMIN_FORBIDDEN_IN_CHAT,
    maxGzipBytes: CHAT_MAX_GZIP_BYTES,
  },
  {
    name: "admin (admin.html)",
    module: "src/admin/main.tsx",
    forbidden: CHAT_FORBIDDEN_IN_ADMIN,
  },
];

function parseArgs(argv) {
  const options = { build: true, outDir: path.join(FRONTEND_ROOT, "dist") };
  for (let index = 0; index < argv.length; index += 1) {
    const arg = argv[index];
    if (arg === "--no-build") options.build = false;
    else if (arg === "--out-dir") options.outDir = path.resolve(argv[++index]);
    else throw new Error(`Tham số không hỗ trợ: ${arg}`);
  }
  return options;
}

async function runBuild(outDir) {
  process.env.BUNDLE_REPORT = "1";
  const { build } = await import("vite");
  await build({ root: FRONTEND_ROOT, logLevel: "warn", build: { outDir, emptyOutDir: true } });
}

/** Các chunk tải cùng lúc khi mở `roots`: chính chúng + import tĩnh, đệ quy. */
function staticClosure(byFile, roots) {
  const seen = new Set();
  const queue = [...roots];
  while (queue.length > 0) {
    const fileName = queue.shift();
    if (seen.has(fileName)) continue;
    seen.add(fileName);
    for (const imported of byFile.get(fileName)?.imports ?? []) queue.push(imported);
  }
  return [...seen].map((fileName) => byFile.get(fileName)).filter(Boolean);
}

function formatKb(bytes) {
  return `${(bytes / 1000).toFixed(2)} kB`;
}

async function main() {
  const options = parseArgs(process.argv.slice(2));
  if (options.build) await runBuild(options.outDir);

  const reportPath = path.join(options.outDir, "bundle-report.json");
  if (!existsSync(reportPath)) {
    throw new Error(
      `Không thấy ${reportPath}. Chạy lại không có --no-build, hoặc build với BUNDLE_REPORT=1.`
    );
  }
  const { chunks } = JSON.parse(readFileSync(reportPath, "utf8"));
  const byFile = new Map(chunks.map((chunk) => [chunk.fileName, chunk]));
  const entries = chunks.filter((chunk) => chunk.isEntry).map((chunk) => chunk.fileName);
  const failures = [];
  const gzipCache = new Map();

  function gzipSize(chunk) {
    if (!gzipCache.has(chunk.fileName)) {
      const code = readFileSync(path.join(options.outDir, chunk.fileName));
      gzipCache.set(chunk.fileName, { raw: code.length, gzip: gzipSync(code).length });
    }
    return gzipCache.get(chunk.fileName);
  }

  if (entries.length === 0) failures.push("Không tìm thấy chunk entry nào trong báo cáo.");

  const chunkOf = (moduleId) => chunks.find((chunk) => chunk.moduleIds.includes(moduleId));
  const resolvedEntries = ENTRIES.map((entry) => ({
    ...entry,
    chunk: chunkOf(entry.module),
  }));

  for (const entry of resolvedEntries) {
    if (!entry.chunk) {
      failures.push(`Không tìm thấy ${entry.module} trong chunk nào — kiểm tra đường dẫn entry.`);
    } else if (!entry.chunk.isEntry) {
      failures.push(`${entry.module} không còn là entry độc lập (${entry.chunk.fileName}).`);
    }
  }

  for (const entry of resolvedEntries) {
    if (!entry.chunk) continue;
    const otherEntries = resolvedEntries
      .filter((other) => other !== entry && other.chunk)
      .map((other) => other.chunk.fileName);

    const initial = staticClosure(byFile, [entry.chunk.fileName]);
    for (const chunk of initial) {
      if (otherEntries.includes(chunk.fileName)) {
        failures.push(`${entry.name}: tải nhầm entry khác (${chunk.fileName}).`);
      }
    }

    let totalGzip = 0;
    console.log(`JS tải ban đầu — ${entry.name}:`);
    for (const chunk of initial) {
      const size = gzipSize(chunk);
      totalGzip += size.gzip;
      console.log(`  ${chunk.fileName}  ${formatKb(size.raw)} │ gzip ${formatKb(size.gzip)}`);
      for (const moduleId of chunk.moduleIds) {
        if (entry.forbidden.some((pattern) => pattern.test(moduleId))) {
          failures.push(`${entry.name}: ${chunk.fileName} chứa module không được phép ${moduleId}`);
        }
      }
    }
    console.log(
      `  Tổng gzip: ${formatKb(totalGzip)}${entry.maxGzipBytes ? ` / ngưỡng ${formatKb(entry.maxGzipBytes)}` : ""}\n`
    );
    if (entry.maxGzipBytes && totalGzip > entry.maxGzipBytes) {
      failures.push(
        `${entry.name}: tổng gzip ${formatKb(totalGzip)} (${totalGzip} B) vượt ngưỡng ${formatKb(entry.maxGzipBytes)} (${entry.maxGzipBytes} B).`
      );
    }
  }

  if (failures.length > 0) {
    console.error("check:bundle THẤT BẠI:");
    failures.forEach((failure) => console.error(`  - ${failure}`));
    process.exitCode = 1;
    return;
  }
  console.log("check:bundle đạt.");
}

main().catch((error) => {
  console.error(error);
  process.exitCode = 1;
});
