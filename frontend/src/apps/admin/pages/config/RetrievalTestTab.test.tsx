import { act } from "react";
import { createRoot, type Root } from "react-dom/client";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { ApiError } from "@/api/errors";
import type { RetrievalTestResult, RetrievalTraceEvent } from "@/api/types";

const mockRetrieval = { testStream: vi.fn() };
const mockGroups = { list: vi.fn() };

vi.mock("@/api/admin", () => ({ retrieval: mockRetrieval, groups: mockGroups }));

const { RetrievalTestTab } = await import("./RetrievalTestTab");

(globalThis as typeof globalThis & { IS_REACT_ACT_ENVIRONMENT?: boolean }).IS_REACT_ACT_ENVIRONMENT = true;

const THRESHOLDS = {
  min_bm25_norm_score: 0.25,
  min_bm25_folded_norm_score: null,
  min_vector_score: 0.37,
  min_rerank_score: null,
};

function result(overrides: Partial<RetrievalTestResult> = {}): RetrievalTestResult {
  return {
    query: "học phí",
    strong_context: true,
    retrieval_debug: {
      rewritten_query: "học phí một tín chỉ",
      retrieval_queries: ["học phí một tín chỉ"],
      selected_chunks: [
        {
          rank: 1,
          document_id: "d1",
          source_name: "Quy định học phí",
          section_path: "Điều 3",
          evidence_text: "Học phí một tín chỉ là 650.000 đồng.",
          vector_score: 0.61,
          bm25_norm_score: 0.8,
        },
      ],
      confidence: {
        reason: "passed",
        signals: { bm25_norm: 0.8, bm25_folded_norm: null, vector: 0.61, rerank: null },
        thresholds: THRESHOLDS,
      },
      guardrail: { allowed: true },
    },
    ...overrides,
  };
}

async function* streamOf(...events: RetrievalTraceEvent[]): AsyncGenerator<RetrievalTraceEvent> {
  for (const event of events) yield event;
}

/** Stream chỉ có event kết quả cuối, như backend chạy xong ngay. */
function respondWith(value: RetrievalTestResult) {
  mockRetrieval.testStream.mockImplementation(() => streamOf({ type: "result", ...value }));
}

/** Stream do test đẩy từng event để kiểm tra giao diện hiện dần. */
function controlledStream() {
  const queue: RetrievalTraceEvent[] = [];
  let wake: (() => void) | null = null;
  let closed = false;
  async function* events(): AsyncGenerator<RetrievalTraceEvent> {
    while (true) {
      if (queue.length) {
        yield queue.shift()!;
        continue;
      }
      if (closed) return;
      await new Promise<void>((resolve) => (wake = resolve));
    }
  }
  const push = async (...items: RetrievalTraceEvent[]) => {
    await act(async () => {
      queue.push(...items);
      wake?.();
      await new Promise((resolve) => setTimeout(resolve, 0));
    });
  };
  const close = async () => {
    await act(async () => {
      closed = true;
      wake?.();
      await new Promise((resolve) => setTimeout(resolve, 0));
    });
  };
  return { events, push, close };
}

function setValue(el: HTMLTextAreaElement, value: string) {
  act(() => {
    Object.getOwnPropertyDescriptor(HTMLTextAreaElement.prototype, "value")!.set!.call(el, value);
    el.dispatchEvent(new Event("input", { bubbles: true }));
  });
}

describe("RetrievalTestTab", () => {
  let container: HTMLDivElement;
  let root: Root;

  const run = async () => {
    const button = [...container.querySelectorAll("button")].find((b) => b.textContent?.includes("Chạy thử"))!;
    await act(async () => {
      button.click();
    });
  };

  beforeEach(async () => {
    vi.clearAllMocks();
    window.history.replaceState(null, "", "/admin/config/test");
    mockGroups.list.mockResolvedValue([
      { id: "g1", name: "Học phí", department: "Phòng Tài chính", contact: null, is_default: true, is_enabled: true },
    ]);
    container = document.createElement("div");
    document.body.appendChild(container);
    root = createRoot(container);
    await act(async () => {
      root.render(<RetrievalTestTab />);
    });
    await vi.waitFor(() => expect(mockGroups.list).toHaveBeenCalled());
    setValue(container.querySelector("textarea")!, "học phí");
  });

  afterEach(() => {
    act(() => root.unmount());
    container.remove();
    window.history.replaceState(null, "", "/");
  });

  it("chạy thành công hiện Sẽ trả lời, bảng tín hiệu có ngưỡng, câu viết lại và đoạn được chọn", async () => {
    respondWith(result());

    await run();

    await vi.waitFor(() => expect(container.querySelector('[data-verdict="answer"]')?.textContent).toBe("Sẽ trả lời"));
    expect(mockRetrieval.testStream).toHaveBeenCalledWith(
      "học phí",
      { datasetIds: undefined, pipeline: "improved", generateAnswer: false },
      expect.any(AbortSignal)
    );
    expect(container.textContent).toContain("Mọi tín hiệu đang dùng đều đạt ngưỡng");
    const bm25Row = container.querySelector('[data-signal="bm25_norm"]')!;
    expect(bm25Row.textContent).toContain("0.80");
    expect(bm25Row.textContent).toContain("0.25");
    expect(bm25Row.textContent).toContain("đạt");
    expect(container.querySelector('[data-signal="rerank"]')!.textContent).toContain("không áp dụng");
    expect(container.textContent).toContain("học phí một tín chỉ");
    expect(container.textContent).toContain("Quy định học phí");
    expect(container.textContent).toContain("Học phí một tín chỉ là 650.000 đồng.");

  });

  it("bấm thẻ đoạn mở khung chi tiết có toàn văn, điểm số, vị trí và nút mở tài liệu", async () => {
    const base = result();
    respondWith(
      result({
        retrieval_debug: {
          ...base.retrieval_debug,
          retrieved_chunks: [
            { rank: 1, chunk_id: "c9", source_name: "Sổ tay" },
            { rank: 2, chunk_id: "c1", parent_id: "p1", source_name: "Quy định học phí" },
          ],
          selected_chunks: [
            {
              rank: 1,
              chunk_id: "c1",
              parent_id: "p1",
              document_id: "d1",
              source_name: "Quy định học phí",
              section_path: "Chương II > Điều 3",
              chunk_index: 12,
              evidence_text: "Học phí một tín chỉ là 650.000 đồng.",
              text: "Điều 3. Mức học phí\n1. Học phí một tín chỉ là 650.000 đồng.\n2. Học phí học lại tính như học lần đầu.",
              score: 0.97,
              rrf_score: 0.016,
              vector_score: 0.61,
              bm25_score: 12.5,
              bm25_norm_score: 0.8,
              bm25_index: "folded",
              rerank_score: 0.97,
              is_official: true,
            },
          ],
        },
      })
    );

    await run();

    const card = await vi.waitFor(() => {
      const el = container.querySelector<HTMLButtonElement>('[data-list="after"] [data-chunk="p1"] button');
      expect(el).not.toBeNull();
      return el!;
    });
    await act(async () => {
      card.click();
    });

    const sheet = await vi.waitFor(() => {
      const el = document.body.querySelector('[data-chunk-detail="p1"]');
      expect(el).not.toBeNull();
      return el!;
    });
    expect(sheet.textContent).toContain("RAG cải tiến · bước 6, sau xếp hạng lại");
    expect(sheet.querySelector("[data-move='up']")!.textContent).toContain("từ #2");
    expect(sheet.textContent).toContain("Văn bản chính thức");
    expect(sheet.querySelector("[data-chunk-evidence]")!.textContent).toBe("Học phí một tín chỉ là 650.000 đồng.");
    expect(sheet.querySelector("[data-chunk-text]")!.textContent).toContain("2. Học phí học lại tính như học lần đầu.");
    expect(sheet.textContent).toContain("Chương II > Điều 3");
    expect(sheet.textContent).toContain("12.500");
    expect(sheet.textContent).toContain("bỏ dấu");

    const open = [...sheet.querySelectorAll("button")].find((b) => b.textContent === "Mở tài liệu")!;
    await act(async () => {
      open.click();
    });
    expect(window.location.pathname).toBe("/admin/documents/d1");
  });

  it("strong_context=false kèm below_vector hiện Sẽ từ chối và câu lý do", async () => {
    respondWith(
      result({
        strong_context: false,
        retrieval_debug: {
          ...result().retrieval_debug,
          confidence: {
            reason: "below_vector",
            signals: { bm25_norm: 0.9, bm25_folded_norm: null, vector: 0.2, rerank: null },
            thresholds: THRESHOLDS,
          },
        },
      })
    );

    await run();

    await vi.waitFor(() => expect(container.querySelector('[data-verdict="refuse"]')?.textContent).toBe("Sẽ từ chối"));
    expect(container.textContent).toContain("Độ tương đồng ngữ nghĩa của đoạn tốt nhất thấp hơn ngưỡng");
    expect(container.querySelector('[data-signal="vector"]')!.textContent).toContain("không đạt");
  });

  it("guardrail chặn hiện bước bị chặn và lý do, không có bảng tín hiệu", async () => {
    respondWith({
      query: "thời tiết hôm nay",
      strong_context: false,
      retrieval_debug: { guardrail: { allowed: false, reason: "out_of_scope" }, selected_chunks: [] },
    });

    await run();

    await vi.waitFor(() => expect(container.textContent).toContain("Bị chặn ở bước kiểm tra phạm vi/chèn lệnh: out_of_scope"));
    expect(container.querySelector("[data-signal]")).toBeNull();
  });

  it("lỗi 503 hiện nguyên văn thông điệp của backend", async () => {
    mockRetrieval.testStream.mockImplementation(async function* () {
      yield* [];
      throw new ApiError({ status: 503, detail: "Mô hình nhúng chưa sẵn sàng: thiếu khóa API." });
    });

    await run();

    const alert = await vi.waitFor(() => {
      const el = container.querySelector('[role="alert"]');
      expect(el).not.toBeNull();
      return el!;
    });
    expect(alert.textContent).toContain("Mô hình nhúng chưa sẵn sàng: thiếu khóa API.");
    expect(alert.textContent).not.toContain("quá tải");
  });

  const choose = async (label: string, optionText: string) => {
    const trigger = container.querySelector<HTMLButtonElement>(`button[aria-label="${label}"]`)!;
    await act(async () => {
      trigger.focus();
      trigger.dispatchEvent(new KeyboardEvent("keydown", { key: "ArrowDown", bubbles: true }));
    });
    const option = await vi.waitFor(() => {
      const found = [...document.body.querySelectorAll<HTMLElement>('[role="option"]')].find(
        (el) => el.textContent?.trim() === optionText
      );
      expect(found).toBeTruthy();
      return found!;
    });
    await act(async () => {
      option.click();
    });
  };

  it("hiện danh sách trước/sau xếp hạng lại kèm hạng cũ và bảng thời gian từng bước", async () => {
    const base = result();
    respondWith(
      result({
        pipeline: "improved",
        retrieval_debug: {
          ...base.retrieval_debug,
          retrieved_chunks: [
            { rank: 1, chunk_id: "x", source_name: "Sổ tay BHYT", evidence_text: "Bảo hiểm y tế" },
            { rank: 2, chunk_id: "y", source_name: "Lịch học", evidence_text: "Thời khóa biểu" },
            { rank: 3, chunk_id: "a", source_name: "Quy chế", evidence_text: "Điều 36" },
          ],
          selected_chunks: [
            { rank: 1, chunk_id: "a", source_name: "Quy chế", evidence_text: "Điều 36", rerank_score: 0.97 },
            { rank: 2, chunk_id: "x", source_name: "Sổ tay BHYT", evidence_text: "Bảo hiểm y tế", rerank_score: 0.1 },
          ],
        },
        timings: [
          { step: "query_rewrite", elapsed_ms: 4400 },
          { step: "retrieve", elapsed_ms: 320 },
          { step: "rerank", elapsed_ms: 900 },
        ],
        retrieval_ms: 5620,
        total_ms: 5620,
      })
    );

    await run();

    const after = await vi.waitFor(() => {
      const el = container.querySelector('[data-list="after"]');
      expect(el).not.toBeNull();
      return el!;
    });
    expect(after.textContent).toContain("giữ 2 đoạn đưa cho LLM");
    expect(after.querySelector('[data-chunk="a"] [data-move="up"]')!.textContent).toContain("từ #3");
    expect(after.querySelector('[data-chunk="x"] [data-move="down"]')!.textContent).toContain("từ #1");
    expect(container.querySelector('[data-step="retrieve"]')!.textContent).toContain("3 ứng viên");
    expect(container.querySelector('[data-step="retrieve"] [data-list="before"]')!.querySelectorAll("[data-chunk]")).toHaveLength(3);
    // Thẻ kết quả đi đúng thứ tự pipeline, mỗi bước mang thời gian của chính nó.
    const steps = [...container.querySelectorAll('[data-pipeline="improved"] [data-step]')].map((el) => el.getAttribute("data-step"));
    expect(steps).toEqual(["guardrail", "query_rewrite", "graph_curriculum", "multi_query", "retrieve", "rerank", "graph_regulation", "gate", "generate", "total"]);
    expect(container.querySelector('[data-step="query_rewrite"]')!.textContent).toMatch(/4[.,]400 ms/);
    expect(container.querySelector('[data-step="rerank"] [data-list="after"]')).not.toBeNull();
    expect(container.querySelector('[data-step="gate"] [data-signal="rerank"]')).not.toBeNull();
    expect(container.querySelector('[data-step="generate"]')!.textContent).toContain("Chưa bật Sinh câu trả lời.");
    expect(container.querySelector('[data-step="query_rewrite"]')!.textContent).toContain("Sửa và viết lại câu");
    expect(container.querySelector('[data-step="retrieve"]')!.textContent).toContain("Truy xuất (BM25 + vector)");
    expect(container.querySelector('[data-step="total"]')!.textContent).toMatch(/5[.,]620 ms/);
  });

  it("so sánh chạy RAG cơ bản rồi RAG cải tiến, có câu trả lời và nguồn trích dẫn", async () => {
    mockRetrieval.testStream.mockImplementation((_query: string, options: { pipeline: string }) =>
      streamOf({
        type: "result",
        ...(options.pipeline === "basic"
        ? result({
            pipeline: "basic",
            retrieval_debug: { selected_chunks: [{ rank: 1, chunk_id: "x", source_name: "Sổ tay BHYT" }] },
            timings: [{ step: "retrieve", elapsed_ms: 300 }],
            retrieval_ms: 300,
            generate_ms: 1000,
            total_ms: 1300,
            llm_called: true,
            answer: "Chưa tìm thấy thông tin.",
            answer_status: "unchecked",
            sources: [{ citation_id: 1, source_name: "Sổ tay BHYT" }],
          })
        : result({
            pipeline: "improved",
            answer: "Học phí là 650.000 đồng [1].",
            answer_status: "answered",
            llm_called: true,
            sources: [{ citation_id: 1, document_id: "d1", source_name: "Quy định học phí", locator: "Điều 3" }],
          })),
      })
    );
    await choose("Cách chạy", "So sánh cơ bản và cải tiến");
    act(() => {
      container.querySelector<HTMLButtonElement>('button[role="switch"]')!.click();
    });

    await run();

    await vi.waitFor(() => expect(container.querySelector('[data-pipeline="improved"] [data-answer]')).not.toBeNull());
    expect(mockRetrieval.testStream.mock.calls.map((call) => call[1])).toEqual([
      { datasetIds: undefined, pipeline: "basic", generateAnswer: true },
      { datasetIds: undefined, pipeline: "improved", generateAnswer: true },
    ]);
    const basic = container.querySelector('[data-pipeline="basic"]')!;
    expect(basic.querySelector('[data-verdict="always"]')).not.toBeNull();
    expect(basic.querySelector('[data-step="retrieve"]')!.textContent).toContain("lấy 1 đoạn gần nhất theo cosine");
    expect([...basic.querySelectorAll("[data-step]")].map((el) => el.getAttribute("data-step"))).toEqual([
      "guardrail",
      "query_rewrite",
      "graph_curriculum",
      "multi_query",
      "retrieve",
      "rerank",
      "graph_regulation",
      "gate",
      "generate",
      "total",
    ]);
    expect(basic.querySelector('[data-step="rerank"]')!.textContent).toContain("Không có ở RAG cơ bản.");
    expect(basic.querySelector('[data-answer-status="unchecked"]')!.textContent).toBe("Trả lời, không kiểm trích dẫn");
    expect(basic.querySelector('[data-step="retrieve"]')!.textContent).toContain("Truy xuất (vector)");
    expect(basic.querySelector('[data-step="generate"]')!.textContent).toContain("Sinh câu trả lời (LLM)");
    const improved = container.querySelector('[data-pipeline="improved"]')!;
    expect(improved.querySelector("[data-answer]")!.textContent).toContain("Học phí là 650.000 đồng [1].");
    expect(improved.querySelector("[data-answer]")!.textContent).toContain("Điều 3");
  });

  it("bước truy xuất hiện 5 ứng viên đầu, bấm mới hiện đủ", async () => {
    const base = result();
    const retrieved = Array.from({ length: 7 }, (_, index) => ({ rank: index + 1, chunk_id: `c${index}`, source_name: `Văn bản ${index}` }));
    respondWith(result({ retrieval_debug: { ...base.retrieval_debug, retrieved_chunks: retrieved } }));

    await run();

    const before = await vi.waitFor(() => {
      const el = container.querySelector('[data-list="before"]');
      expect(el).not.toBeNull();
      return el!;
    });
    expect(before.querySelectorAll("[data-chunk]")).toHaveLength(5);
    const more = [...before.querySelectorAll("button")].find((b) => b.textContent === "Hiện đủ 7 ứng viên")!;
    act(() => more.click());
    expect(before.querySelectorAll("[data-chunk]")).toHaveLength(7);
  });

  it("hiện dần từng bước theo event của stream, bước kế tiếp đang chạy, bước sau đang chờ", async () => {
    const stream = controlledStream();
    mockRetrieval.testStream.mockImplementation(() => stream.events());
    const phase = (step: string) => container.querySelector(`[data-pipeline="improved"] [data-step="${step}"]`)!.getAttribute("data-phase");

    await run();
    await vi.waitFor(() => expect(phase("guardrail")).toBe("running"));
    expect(phase("retrieve")).toBe("waiting");
    expect(container.querySelector('[data-verdict="running"]')).not.toBeNull();

    await stream.push(
      { type: "step", step: "guardrail", elapsed_ms: 0, detail: { allowed: true, reason: "passed" } },
      { type: "step", step: "query_rewrite", elapsed_ms: 4400, detail: { rewritten_query: "học phí một tín chỉ" } }
    );
    expect(phase("guardrail")).toBe("done");
    expect(phase("query_rewrite")).toBe("done");
    expect(container.querySelector('[data-step="query_rewrite"]')!.textContent).toContain("học phí một tín chỉ");
    expect(container.querySelector('[data-step="query_rewrite"]')!.textContent).toMatch(/4[.,]400 ms/);
    expect(phase("graph_curriculum")).toBe("running");
    expect(phase("rerank")).toBe("waiting");

    await stream.push({ type: "step", step: "graph_curriculum", elapsed_ms: 0, detail: { matched: false, reason: "disabled" } });
    expect(phase("multi_query")).toBe("running");

    await stream.push(
      { type: "step", step: "multi_query", elapsed_ms: 0, detail: { queries: ["học phí một tín chỉ"] } },
      {
        type: "step",
        step: "retrieve",
        elapsed_ms: 320,
        detail: { retrieved_chunks: [{ rank: 1, chunk_id: "x", source_name: "Sổ tay" }, { rank: 2, chunk_id: "a", source_name: "Quy chế" }] },
      }
    );
    expect(container.querySelector('[data-step="retrieve"] [data-list="before"]')!.querySelectorAll("[data-chunk]")).toHaveLength(2);
    expect(phase("rerank")).toBe("running");

    await stream.push({
      type: "step",
      step: "rerank",
      elapsed_ms: 900,
      detail: { selected_chunks: [{ rank: 1, chunk_id: "a", source_name: "Quy chế", rerank_score: 0.97 }] },
    });
    expect(container.querySelector('[data-step="rerank"] [data-chunk="a"] [data-move="up"]')!.textContent).toContain("từ #2");
    expect(phase("graph_regulation")).toBe("running");
    await stream.push({ type: "step", step: "graph_regulation", elapsed_ms: 0, detail: { added: 0, reason: "disabled" } });
    expect(phase("gate")).toBe("running");
    expect(container.querySelector('[data-verdict="running"]')).not.toBeNull();

    await stream.push({ type: "step", step: "gate", detail: { strong_context: true, confidence: result().retrieval_debug.confidence } });
    expect(container.querySelector('[data-verdict="answer"]')).not.toBeNull();
    expect(container.querySelector('[data-step="gate"] [data-signal="bm25_norm"]')).not.toBeNull();

    await stream.push({ type: "result", ...result({ total_ms: 1500, retrieval_ms: 1500 }) });
    await stream.close();
    expect(container.querySelector('[data-step="total"]')).not.toBeNull();
    expect(container.querySelector('[data-phase="running"], [data-phase="waiting"]')).toBeNull();
  });

  describe("bước đồ thị chương trình đào tạo", () => {
    const step = () => container.querySelector('[data-pipeline="improved"] [data-step="graph_curriculum"]')!;
    const relations = Array.from({ length: 12 }, (_, i) => ({
      source: `Chương trình ${i + 1}`,
      relation: "học kỳ 4, 3 tín chỉ, bắt buộc",
      target: "Toán rời rạc 2",
      chunk_id: `c${i + 1}`,
    }));
    const matched = {
      matched: true,
      reason: "matched",
      route: { template: "chuong_trinh_co_hoc_phan", programmes: [], courses: ["TRR 2"], semesters: [] },
      programmes: [],
      courses: ["toán rời rạc 2"],
      rows: 13,
      dropped_rows: 1,
      graph_ms: 12,
      relations,
    };

    it("khớp: hiện mẫu, tham số, quan hệ thu gọn, đoạn gốc bấm được và các bước sau không chạy", async () => {
      const stream = controlledStream();
      mockRetrieval.testStream.mockImplementation(() => stream.events());
      await run();
      await stream.push(
        { type: "step", step: "guardrail", elapsed_ms: 0, detail: { allowed: true } },
        { type: "step", step: "query_rewrite", elapsed_ms: 10, detail: { rewritten_query: "học phí" } },
        { type: "step", step: "graph_curriculum", elapsed_ms: 900, detail: matched }
      );
      for (const skipped of ["multi_query", "retrieve", "rerank", "graph_regulation"]) {
        const el = container.querySelector(`[data-pipeline="improved"] [data-step="${skipped}"]`)!;
        expect(el.getAttribute("data-phase")).toBe("done");
        expect(el.textContent).toContain("Không chạy vì đồ thị đã trả lời ở bước 3.");
      }
      await stream.push({
        type: "result",
        ...result({
          strong_context: true,
          retrieval_debug: {
            guardrail: { allowed: true },
            graph: { curriculum: matched },
            confidence: { reason: "graph_match", signals: {}, thresholds: {} as never },
            selected_chunks: [{ rank: 1, chunk_id: "c1", source_name: "Ngành CNTT", text: "Toán rời rạc 2 (3 tín chỉ)" }],
          },
        }),
      });
      await stream.close();

      expect(step().querySelector('[data-graph="matched"]')).not.toBeNull();
      expect(step().textContent).toContain("Chương trình nào có học phần");
      expect(step().textContent).toContain("toán rời rạc 2");
      expect(step().textContent).toContain("Số kết quả12");
      expect(step().textContent).toContain("12 ms");
      expect(step().querySelectorAll("[data-relation]")).toHaveLength(8);
      const more = [...step().querySelectorAll("button")].find((b) => b.textContent === "Hiện 12 quan hệ")!;
      act(() => more.click());
      expect(step().querySelectorAll("[data-relation]")).toHaveLength(12);
      expect(container.querySelector('[data-step="gate"]')!.textContent).toContain("Khớp đồ thị chương trình đào tạo");
      expect(container.querySelector('[data-step="gate"] table')).toBeNull();

      act(() => step().querySelector<HTMLButtonElement>('[data-chunk="c1"] button')!.click());
      await vi.waitFor(() => expect(document.querySelector("[data-chunk-detail]")).not.toBeNull());
      expect(document.querySelector("[data-chunk-text]")!.textContent).toContain("Toán rời rạc 2 (3 tín chỉ)");
    });

    it.each([
      ["disabled", "skipped", "Đồ thị chương trình đào tạo đang tắt."],
      ["no_template", "skipped", "không khớp mẫu câu nào"],
      ["unknown_course", "skipped", "Không nhận ra tên học phần"],
      ["no_rows", "skipped", "không có kết quả"],
      ["timeout", "error", "quá thời gian"],
      ["graph_error", "error", "Neo4j không chạy hoặc trả lỗi."],
    ])("lý do %s hiện ở trạng thái %s", async (reason, state, text) => {
      const base = result();
      mockRetrieval.testStream.mockImplementation(async function* () {
        yield {
          type: "result",
          ...base,
          retrieval_debug: { ...base.retrieval_debug, graph: { curriculum: { matched: false, reason } } },
        } as RetrievalTraceEvent;
      });
      await run();
      await vi.waitFor(() => expect(step().querySelector(`[data-graph="${state}"]`)).not.toBeNull());
      expect(step().textContent).toContain(text);
      expect(container.querySelector('[data-step="retrieve"]')!.textContent).not.toContain("đồ thị đã trả lời");
    });
  });

  describe("bước đồ thị quy chế", () => {
    const step = () => container.querySelector('[data-pipeline="improved"] [data-step="graph_regulation"]')!;
    const old = { rank: 1, chunk_id: "c1", source_name: "Sổ tay", text: "Thi hộ bị đình chỉ học tập." };
    const added = { rank: 2, chunk_id: "c9", source_name: "Sổ tay", text: "Đình chỉ thì không đi thực tập.", from_graph: true };
    const trace = {
      added: 1,
      reason: "matched",
      mode: "extend",
      paths: [
        {
          chunk_id: "c9",
          entity: "đình chỉ học tập",
          from: { source: "thi hộ", relation: "bị xử lý bằng", target: "đình chỉ học tập", quote: "Thi hộ bị đình chỉ" },
          to: { source: "đình chỉ học tập", relation: "loại trừ", target: "đi thực tập", quote: "không đi thực tập" },
        },
      ],
    };

    it("hiện đường đi, đoạn thêm ngay khi bước xong và tách khỏi danh sách xếp hạng lại", async () => {
      const stream = controlledStream();
      mockRetrieval.testStream.mockImplementation(() => stream.events());
      await run();
      await stream.push(
        { type: "step", step: "guardrail", elapsed_ms: 0, detail: { allowed: true } },
        { type: "step", step: "rerank", elapsed_ms: 5, detail: { selected_chunks: [old] } },
        { type: "step", step: "graph_regulation", elapsed_ms: 30, detail: { ...trace, added_chunks: [added] } }
      );
      const check = () => {
        expect(step().querySelector('[data-path="c9"]')!.textContent).toContain("Thực thể chung: đình chỉ học tập");
        expect(step().textContent).toContain("đình chỉ học tập loại trừ đi thực tập");
        expect(step().querySelector('[data-chunk="c9"]')).not.toBeNull();
        const rerank = container.querySelector('[data-pipeline="improved"] [data-step="rerank"]')!;
        expect(rerank.querySelector('[data-chunk="c9"]')).toBeNull();
        expect(rerank.querySelector('[data-chunk="c1"]')).not.toBeNull();
      };
      check();
      await stream.push({
        type: "result",
        ...result({
          strong_context: true,
          retrieval_debug: { guardrail: { allowed: true }, graph: { regulation: trace as never }, selected_chunks: [old, added] },
        }),
      });
      await stream.close();
      check();
    });

    it.each([
      [undefined, "skipped", "Đồ thị quy chế đang tắt."],
      ["weak_context", "skipped", "không cứu câu thiếu căn cứ"],
      ["timeout", "error", "quá thời gian"],
    ])("không thêm đoạn vì %s", async (reason, state, text) => {
      const base = result();
      const graph = reason ? { regulation: { added: 0, reason } } : undefined;
      mockRetrieval.testStream.mockImplementation(async function* () {
        yield { type: "result", ...base, retrieval_debug: { ...base.retrieval_debug, graph } } as RetrievalTraceEvent;
      });
      await run();
      await vi.waitFor(() => expect(step().querySelector(`[data-graph="${state}"]`)).not.toBeNull());
      expect(step().textContent).toContain(text);
    });
  });

  it("event error dừng lượt, hiện lỗi và đánh dấu các bước chưa chạy", async () => {
    mockRetrieval.testStream.mockImplementation(() =>
      streamOf(
        { type: "step", step: "guardrail", elapsed_ms: 0, detail: { allowed: true } },
        { type: "error", detail: "Chạy thử bị lỗi (RuntimeError). Xem log máy chủ để biết chi tiết." }
      )
    );

    await run();

    await vi.waitFor(() => expect(container.querySelector('[role="alert"]')?.textContent).toContain("Chạy thử bị lỗi (RuntimeError)"));
    expect(container.querySelector('[data-step="guardrail"]')!.getAttribute("data-phase")).toBe("done");
    expect(container.querySelector('[data-step="query_rewrite"]')!.getAttribute("data-phase")).toBe("failed");
    expect(container.querySelector('[data-step="query_rewrite"]')!.textContent).toContain("Không chạy do lỗi.");
    expect(container.querySelector('[data-verdict="running"]')).toBeNull();
  });

  it("stream đứt trước event result thì báo kết nối bị ngắt", async () => {
    mockRetrieval.testStream.mockImplementation(() =>
      streamOf({ type: "step", step: "guardrail", elapsed_ms: 0, detail: { allowed: true } })
    );

    await run();

    await vi.waitFor(() => expect(container.querySelector('[role="alert"]')?.textContent).toContain("Kết nối bị ngắt trước khi chạy xong."));
  });

  it("LLM lỗi vẫn giữ vết truy xuất và hiện thông điệp lỗi", async () => {
    respondWith(result({ answer: null, answer_error: "RuntimeError: upstream down" }));

    await run();

    await vi.waitFor(() => expect(container.textContent).toContain("Mô hình ngôn ngữ lỗi khi sinh câu trả lời"));
    expect(container.textContent).toContain("Quy định học phí");
  });

  it("chọn một nhóm thì gửi dataset_ids của nhóm đó", async () => {
    respondWith(result());
    const trigger = container.querySelector<HTMLButtonElement>('button[aria-label="Nhóm tri thức"]')!;
    await act(async () => {
      trigger.focus();
      trigger.dispatchEvent(new KeyboardEvent("keydown", { key: "ArrowDown", bubbles: true }));
    });
    const option = await vi.waitFor(() => {
      const found = [...document.body.querySelectorAll<HTMLElement>('[role="option"]')].find(
        (el) => el.textContent?.trim() === "Học phí"
      );
      expect(found).toBeTruthy();
      return found!;
    });
    await act(async () => {
      option.click();
    });

    await run();

    await vi.waitFor(() => expect(mockRetrieval.testStream).toHaveBeenCalled());
    expect(mockRetrieval.testStream).toHaveBeenCalledWith(
      "học phí",
      expect.objectContaining({ datasetIds: ["g1"] }),
      expect.any(AbortSignal)
    );
  });
});
