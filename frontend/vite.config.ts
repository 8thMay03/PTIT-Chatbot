import path from "node:path";
import { fileURLToPath } from "node:url";
import { defineConfig } from "vitest/config";
import type { Plugin } from "vite";
import react from "@vitejs/plugin-react";
import tailwindcss from "@tailwindcss/vite";

const FRONTEND_ROOT = path.dirname(fileURLToPath(import.meta.url));

function normalizeModuleId(id: string): string {
  const clean = id.replace(/^\0/, "").split("?")[0];
  if (!path.isAbsolute(clean)) return clean.replaceAll("\\", "/");
  return path.relative(FRONTEND_ROOT, clean).replaceAll("\\", "/");
}

/**
 * Ghi `dist/bundle-report.json` (chỉ khi BUNDLE_REPORT=1) để
 * `scripts/check-bundle.mjs` kiểm module nào nằm trong JS tải ban đầu (FE-06).
 */
function bundleReport(): Plugin {
  return {
    name: "ptit-bundle-report",
    apply: "build",
    generateBundle(_options, bundle) {
      if (process.env.BUNDLE_REPORT !== "1") return;
      const chunks = Object.values(bundle)
        .filter((output) => output.type === "chunk")
        .map((chunk) => ({
          fileName: chunk.fileName,
          isEntry: chunk.isEntry,
          isDynamicEntry: chunk.isDynamicEntry,
          imports: chunk.imports,
          dynamicImports: chunk.dynamicImports,
          moduleIds: Object.keys(chunk.modules).map(normalizeModuleId).sort(),
        }));
      this.emitFile({
        type: "asset",
        fileName: "bundle-report.json",
        source: JSON.stringify({ chunks }, null, 2),
      });
    },
  };
}

/** Dev server: /admin/* trả admin.html (app quản trị), còn lại index.html (app sinh viên). */
function adminEntryFallback(): Plugin {
  return {
    name: "ptit-admin-entry",
    configureServer(server) {
      server.middlewares.use((req, _res, next) => {
        const pathname = (req.url ?? "").split("?")[0];
        if (pathname === "/admin" || pathname.startsWith("/admin/")) req.url = "/admin.html";
        next();
      });
    },
  };
}

export default defineConfig({
  plugins: [tailwindcss(), react(), bundleReport(), adminEntryFallback()],
  resolve: {
    alias: {
      "@": path.join(FRONTEND_ROOT, "src"),
    },
  },
  build: {
    rollupOptions: {
      input: {
        chat: path.join(FRONTEND_ROOT, "index.html"),
        admin: path.join(FRONTEND_ROOT, "admin.html"),
      },
    },
  },
  test: {
    environment: "jsdom",
    setupFiles: ["src/test/setup.ts"],
    // Mặc định 5 giây quá chặt: test dựng Radix + framer-motion trong jsdom, chạy song song với
    // 38 tệp test thì một tệp nặng dễ vượt ngưỡng dù logic đúng. 20 giây vẫn bắt được treo thật.
    testTimeout: 20_000,
  },
  server: {
    host: "0.0.0.0",
    port: 5173,
    watch: {
      usePolling: true,
      interval: 300,
    },
    proxy: {
      "/api": {
        target: process.env.VITE_PROXY_TARGET ?? "http://localhost:8000",
        changeOrigin: true,
        // Gửi X-Forwarded-For để backend (TRUSTED_PROXY_IPS) chặn dò theo IP thật.
        xfwd: true,
      },
    },
  },
});
