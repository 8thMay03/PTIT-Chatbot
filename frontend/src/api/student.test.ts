import { describe, expect, it } from "vitest";
import { parseNdjson } from "./student";
import type { StreamEvent } from "./types";

function streamOf(chunks: string[]): ReadableStream<Uint8Array> {
  const encoder = new TextEncoder();
  return new ReadableStream({
    start(controller) {
      chunks.forEach((chunk) => controller.enqueue(encoder.encode(chunk)));
      controller.close();
    },
  });
}

async function collect(chunks: string[]): Promise<StreamEvent[]> {
  const events: StreamEvent[] = [];
  for await (const event of parseNdjson(streamOf(chunks))) events.push(event);
  return events;
}

describe("parseNdjson", () => {
  it("đọc đủ các event mới, kể cả dòng bị cắt giữa hai chunk", async () => {
    const events = await collect([
      '{"type":"start","conversation_id":"c1"}\n{"type":"delta","con',
      'tent":"Xin "}\n{"type":"delta","content":"chào"}\n',
      '{"type":"replace","content":"Chưa tìm thấy.","answer_status":"no_context"}\n',
      '{"type":"related","questions":["Hạn nộp?"]}\n',
      '{"type":"done","answer":"x","sources":[],"conversation_id":"c1","answer_status":"answered",' +
        '"related_questions":["Hạn nộp?"],"from_cache":true,"message_id":"m1"}',
    ]);
    expect(events.map((event) => event.type)).toEqual(["start", "delta", "delta", "replace", "related", "done"]);
    const done = events[5];
    expect(done.type === "done" && done.message_id).toBe("m1");
    expect(done.type === "done" && done.from_cache).toBe(true);
  });

  it("bỏ qua dòng hỏng thay vì dừng cả câu trả lời", async () => {
    const events = await collect(['{"type":"delta","content":"a"}\nkhông phải json\n{"type":"error","message":"lỗi"}\n']);
    expect(events.map((event) => event.type)).toEqual(["delta", "error"]);
  });
});
