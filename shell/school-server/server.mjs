// Máy chủ giả lập "app trường" (mục 2.5.6): giữ SHELL_SHARED_SECRET và ký danh tính sinh viên đang
// đăng nhập ứng dụng vỏ. Chữ ký trùng cách tính của backend (app/core/student_identity.py).
import { createHmac, randomUUID } from "node:crypto";
import { readFileSync } from "node:fs";
import { createServer } from "node:http";
import path from "node:path";
import { fileURLToPath } from "node:url";

const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "../..");

function readEnv(file) {
  try {
    return Object.fromEntries(
      readFileSync(file, "utf8")
        .split(/\r?\n/)
        .filter((line) => /^[A-Z_]+=/.test(line))
        .map((line) => [line.slice(0, line.indexOf("=")), line.slice(line.indexOf("=") + 1).replace(/^"|"$/g, "")])
    );
  } catch {
    return {};
  }
}

const env = { ...readEnv(path.join(ROOT, ".env")), ...process.env };
const SECRET = env.SHELL_SHARED_SECRET;
const PORT = Number(env.SCHOOL_SERVER_PORT || 8787);
// Sinh viên đang đăng nhập app trường (mô phỏng): đổi qua biến môi trường khi demo.
const STUDENT = { student_code: env.SHELL_DEMO_STUDENT_CODE || "B24DCCN001", full_name: env.SHELL_DEMO_FULL_NAME || "Nguyễn Văn Thử" };

if (!SECRET) {
  console.error("Thiếu SHELL_SHARED_SECRET trong .env hoặc biến môi trường.");
  process.exit(1);
}

export function normalizeStudentCode(value) {
  return String(value ?? "").replace(/\s+/g, "").toUpperCase();
}

export function signIdentity({ student_code, full_name }, secret = SECRET, timestamp = Math.floor(Date.now() / 1000), nonce = randomUUID()) {
  const code = normalizeStudentCode(student_code);
  const name = String(full_name ?? "").trim();
  const signature = createHmac("sha256", secret).update(`${code}|${name}|${timestamp}|${nonce}`, "utf8").digest("hex");
  return { student_code: code, full_name: name, timestamp, nonce, signature };
}

const server = createServer((req, res) => {
  res.setHeader("Access-Control-Allow-Origin", "*");
  if (req.method === "OPTIONS") {
    res.writeHead(204, { "Access-Control-Allow-Methods": "POST", "Access-Control-Allow-Headers": "Content-Type" });
    res.end();
    return;
  }
  if (req.method === "POST" && req.url === "/identity") {
    res.writeHead(200, { "Content-Type": "application/json; charset=utf-8" });
    res.end(JSON.stringify(signIdentity(STUDENT)));
    return;
  }
  res.writeHead(404, { "Content-Type": "application/json; charset=utf-8" });
  res.end(JSON.stringify({ detail: "Không tìm thấy." }));
});

server.listen(PORT, "0.0.0.0", () => console.log(`School server: http://0.0.0.0:${PORT}/identity (${STUDENT.student_code})`));
