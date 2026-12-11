import { describe, expect, it } from "vitest";
import { appendStep, turnsFromMessages } from "./chatTurns";

function stepLabels(steps: ReturnType<typeof appendStep>["steps"]): string[] {
  return steps.map((step) => step.label);
}

describe("appendStep — bước phân rã câu hỏi", () => {
  it("hiển thị số ý khi câu được tách", () => {
    const { steps } = appendStep(
      [],
      0,
      {
        step: "query_decomposition",
        status: "done",
        detail: { decomposed: true, sub_queries: ["ý một", "ý hai"], reason: "decomposed" },
        elapsed_ms: 210,
      },
      "câu ghép nhiều ý"
    );

    expect(steps).toHaveLength(1);
    expect(steps[0]).toMatchObject({ step: "query_decomposition", label: "Chia thành 2 ý tìm kiếm", count: 2 });
  });

  it("ẩn bước phân rã khi câu không tách", () => {
    for (const detail of [
      { decomposed: false, sub_queries: [], reason: "single_intent" },
      { decomposed: false, sub_queries: ["câu gốc"], reason: "single_intent" },
      { decomposed: true, sub_queries: ["chỉ một ý"], reason: "decomposed" },
    ]) {
      const { steps } = appendStep([], 0, { step: "query_decomposition", status: "done", detail }, "Học phí?");
      expect(steps).toEqual([]);
    }
  });

  it("bỏ qua sub_queries rỗng hoặc không phải chuỗi", () => {
    const { steps } = appendStep(
      [],
      0,
      {
        step: "query_decomposition",
        status: "done",
        detail: { decomposed: true, sub_queries: ["ý một", "", null, "  ", 42, "ý hai"] },
      },
      "câu ghép"
    );

    expect(steps[0]).toMatchObject({ label: "Chia thành 2 ý tìm kiếm", count: 2 });
  });

  it("tin nhắn trợ lý interrupted phục hồi thành lượt đã dừng, không chữ và không nguồn", () => {
    const turns = turnsFromMessages([
      { id: "u1", role: "user", content: "học phí?" },
      {
        id: "a1",
        role: "assistant",
        content: "",
        interrupted: true,
        answer_status: null,
        sources: [{ citation_id: 1 }],
        related_questions: ["câu liên quan"],
      },
    ] as never);

    expect(turns[0]).toMatchObject({ phase: "stopped", answer: "", sources: [], related: [], error: null });
  });

  it("giữ bước phân rã trong log phát lại từ hội thoại cũ", () => {
    const turns = turnsFromMessages([
      { id: "u1", role: "user", content: "câu ghép nhiều ý" },
      {
        id: "a1",
        role: "assistant",
        content: "câu trả lời",
        steps: [
          {
            step: "query_decomposition",
            status: "done",
            detail: { decomposed: true, sub_queries: ["ý một", "ý hai"], reason: "decomposed" },
          },
          { step: "retrieve", status: "done", detail: { candidate_count: 10, sources: ["a.pdf"] } },
        ],
      },
    ] as never);

    expect(stepLabels(turns[0].steps)).toEqual(["Chia thành 2 ý tìm kiếm", "Tìm thấy 10 đoạn trong 1 văn bản"]);
    expect(turns[0].steps.every((step) => step.status === "done")).toBe(true);
  });
});
