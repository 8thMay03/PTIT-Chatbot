// Kiểm FE4: chữ ký thật được /api/auth/shell nhận, chữ ký giả, sửa họ tên, quá hạn hoặc gửi lại danh tính đã dùng đều bị từ chối.
const SCHOOL = process.env.SCHOOL_URL ?? "http://localhost:8787";
const API = process.env.API_URL ?? "http://localhost:8000/api";

async function shell(identity) {
  const response = await fetch(`${API}/auth/shell`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(identity),
  });
  return response.status;
}

const identity = await (await fetch(`${SCHOOL}/identity`, { method: "POST" })).json();
const results = {
  real: await shell(identity),
  forgedSignature: await shell({ ...identity, signature: "0".repeat(64) }),
  changedName: await shell({ ...identity, full_name: `${identity.full_name} X` }),
  expired: await shell({ ...identity, timestamp: identity.timestamp - 3600 }),
  replay: await shell(identity),
};
console.log(JSON.stringify(results));
const ok = results.real === 200 && results.forgedSignature === 401 && results.changedName === 401 && results.expired === 401 && results.replay === 401;
process.exitCode = ok ? 0 : 1;
