import { act } from "react";
import { createRoot, type Root } from "react-dom/client";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { ApiError } from "@/api/errors";
import type { TuningConfig } from "@/api/types";

const mockTuning = { get: vi.fn(), save: vi.fn() };
const mockExperiment = { get: vi.fn(), save: vi.fn() };
const mockModels = { registry: vi.fn() };
const mockNotify = { success: vi.fn(), error: vi.fn(), info: vi.fn(), loading: vi.fn(), dismiss: vi.fn() };

vi.mock("@/api/admin", () => ({ tuning: mockTuning, experiment: mockExperiment, models: mockModels }));
vi.mock("@/lib/notify", () => ({ notify: mockNotify }));

const { TuningTab } = await import("./TuningTab");
const { ConfigPage } = await import("@/apps/admin/pages/ConfigPage");

(globalThis as typeof globalThis & { IS_REACT_ACT_ENVIRONMENT?: boolean }).IS_REACT_ACT_ENVIRONMENT = true;

function makeConfig(overrides: { [K in keyof TuningConfig]?: Partial<TuningConfig[K]> } = {}): TuningConfig {
  const base: TuningConfig = {
    llm: { temperature: 0, timeout: 30, max_retries: 2 },
    retrieval: {
      top_k: 4,
      max_top_k: 10,
      hybrid_vector_weight: 0.5,
      hybrid_folded_vector_weight: 0.3,
      hybrid_candidate_multiplier: 4,
      hybrid_rrf_k: 60,
      multi_query_count: 3,
      query_decomposition_max_queries: 3,
      bm25_segmentation_enabled: true,
      official_priority_enabled: true,
      audience_context_enabled: true,
    },
    reranker: {
      enabled: true,
      provider: "jina",
      model: "jina-reranker-v3",
      candidate_multiplier: 3,
      vector_weight: 0.45,
      bm25_weight: 0.35,
      lexical_weight: 0.2,
    },
    guardrails: {
      scope_enabled: true,
      min_vector_score: 0.37,
      min_group_vector_score: 0.36,
      min_bm25_norm_score: 0.25,
      min_bm25_folded_norm_score: 0.4,
      min_rerank_score: null,
      vector_threshold_source: "calibrated",
      calibrated_min_vector_score: 0.37,
      rerank_threshold_source: "uncalibrated",
      calibrated_min_rerank_score: null,
    },
    conversation: { memory_enabled: true, max_messages: 6, max_chars: 6000 },
    answer: { turn_deadline_seconds: 60, reasoning_stream_enabled: true, related_questions_count: 3, cache_ttl_days: 7, advisory_enabled: true },
    chunking: {
      chunk_size: 2048,
      chunk_overlap: 256,
      parent_child_enabled: true,
      child_chunk_size: 1024,
      child_chunk_overlap: 128,
      min_child_chunk_chars: 120,
      scan_detection_enabled: true,
      applies: "next_chunk",
    },
    tuning_defaults: {
      "retrieval.hybrid_folded_vector_weight": 0.3,
      "guardrails.min_bm25_folded_norm_score": 0.4,
      "guardrails.min_group_vector_score": 0.36,
      "retrieval.hybrid_rrf_k": 60,
    },
  };
  const merged = { ...base } as Record<string, unknown>;
  for (const [key, value] of Object.entries(overrides)) {
    merged[key] = { ...(base[key as keyof TuningConfig] as object), ...(value as object) };
  }
  return merged as unknown as TuningConfig;
}

function inputByLabel(scope: ParentNode, label: string): HTMLInputElement {
  const target = [...scope.querySelectorAll("label")].find((el) => el.textContent?.trim() === label);
  const input = target?.htmlFor ? (scope.querySelector(`[id="${target.htmlFor}"]`) as HTMLInputElement | null) : null;
  if (!input) throw new Error(`Không thấy ô ${label}`);
  return input;
}

function fieldOf(input: HTMLElement): HTMLElement {
  return input.closest(".space-y-1\\.5") as HTMLElement;
}

function buttonByText(scope: ParentNode, text: string): HTMLButtonElement | undefined {
  return [...scope.querySelectorAll("button")].find((btn) => btn.textContent?.trim() === text);
}

async function typeInto(input: HTMLInputElement, value: string) {
  const setter = Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, "value")!.set!;
  await act(async () => {
    setter.call(input, value);
    input.dispatchEvent(new Event("input", { bubbles: true }));
  });
}

describe("TuningTab", () => {
  let container: HTMLDivElement;
  let root: Root;

  beforeEach(() => {
    vi.clearAllMocks();
    mockTuning.get.mockResolvedValue(makeConfig());
    // ConfigPage luôn mount tab Chatbot (ẩn).
    mockExperiment.get.mockReturnValue(new Promise(() => undefined));
    mockModels.registry.mockReturnValue(new Promise(() => undefined));
    container = document.createElement("div");
    document.body.appendChild(container);
    root = createRoot(container);
  });

  afterEach(() => {
    act(() => root.unmount());
    container.remove();
    window.history.replaceState(null, "", "/");
  });

  async function renderTab(active = true) {
    await act(async () => root.render(<TuningTab active={active} />));
    await vi.waitFor(() => expect(container.querySelector("input")).not.toBeNull());
  }

  async function save() {
    const bar = await vi.waitFor(() => container.querySelector('[aria-label="Thay đổi chưa lưu"]')!);
    await act(async () => buttonByText(bar, "Lưu cấu hình")!.click());
  }

  it("mở tab Tham số qua /admin/config/tuning và hiển thị giá trị hiện tại", async () => {
    await act(async () => root.render(<ConfigPage tab="tuning" />));

    await vi.waitFor(() => expect(inputByLabel(container, "Số đoạn đưa vào ngữ cảnh").value).toBe("4"));
    const tabLink = [...container.querySelectorAll("nav a")].find((a) => a.textContent === "Tham số")!;
    expect(tabLink.getAttribute("href")).toBe("/admin/config/tuning");
    expect(tabLink.getAttribute("aria-current")).toBe("page");
    expect(inputByLabel(container, "Thời hạn LLM mỗi lượt chat (giây)").value).toBe("60");
    expect(container.textContent).toContain("Confidence gate & guardrail");
    // Nhóm chia đoạn chỉ đọc, đủ 6 trường.
    expect(container.textContent).toContain("MIN_CHILD_CHUNK_CHARS");
    expect(container.textContent).toContain("2048");
    expect(container.textContent).toContain("Áp dụng ở lần chia đoạn sau");
  });

  it("hiện ba tham số mới của A1: ngưỡng chọn nhóm, ngữ cảnh đối tượng, nhận diện bản scan", async () => {
    await renderTab();

    expect(inputByLabel(container, "Ngưỡng chọn nhóm khi không đủ căn cứ").value).toBe("0.36");
    expect(container.querySelector('[aria-label="Nêu đối tượng áp dụng trong ngữ cảnh"]')).not.toBeNull();
    expect(container.querySelector('[aria-label="Tự nhận diện bản scan"]')).not.toBeNull();
    expect(container.textContent).toContain("RETRIEVAL_MIN_GROUP_VECTOR_SCORE");
    expect(container.textContent).toContain("AUDIENCE_CONTEXT_ENABLED");
    expect(container.textContent).toContain("SCAN_DETECTION_ENABLED");
  });

  it("không tải tab Tham số khi chỉ mở tab Chatbot", async () => {
    await act(async () => root.render(<ConfigPage tab="experiment" />));

    expect(mockTuning.get).not.toHaveBeenCalled();
  });

  it("lưu chỉ gửi trường đã đổi", async () => {
    mockTuning.save.mockResolvedValue(makeConfig({ retrieval: { hybrid_rrf_k: 30 } }));
    await renderTab();

    await typeInto(inputByLabel(container, "Hằng số k của RRF"), "30");
    await typeInto(inputByLabel(container, "Số tin nhắn tối đa"), "10");
    await act(async () => (container.querySelector('[aria-label="Hiện quá trình suy luận"]') as HTMLButtonElement).click());
    await vi.waitFor(() => expect(container.textContent).toContain("3 thay đổi chưa lưu"));
    await save();

    expect(mockTuning.save).toHaveBeenCalledWith({
      retrieval: { hybrid_rrf_k: 30 },
      conversation: { max_messages: 10 },
      answer: { reasoning_stream_enabled: false },
    });
    expect(mockNotify.success).toHaveBeenCalled();
    await vi.waitFor(() => expect(container.textContent).not.toContain("thay đổi chưa lưu"));
  });

  it("ô tùy chọn để trống gửi null", async () => {
    mockTuning.save.mockResolvedValue(makeConfig({ retrieval: { hybrid_folded_vector_weight: null } }));
    await renderTab();

    await typeInto(inputByLabel(container, "Trọng số vector cho câu thiếu dấu"), "");
    await save();

    expect(mockTuning.save).toHaveBeenCalledWith({ retrieval: { hybrid_folded_vector_weight: null } });
  });

  it("nút Mặc định điền giá trị trong tuning_defaults", async () => {
    mockTuning.get.mockResolvedValue(makeConfig({ guardrails: { min_bm25_folded_norm_score: null } }));
    mockTuning.save.mockResolvedValue(makeConfig());
    await renderTab();

    const input = inputByLabel(container, "Ngưỡng BM25 cho câu thiếu dấu");
    expect(input.value).toBe("");
    await act(async () => buttonByText(fieldOf(input), "Mặc định (0.4)")!.click());
    expect(input.value).toBe("0.4");
    await save();

    expect(mockTuning.save).toHaveBeenCalledWith({ guardrails: { min_bm25_folded_norm_score: 0.4 } });
  });

  it("giá trị ngoài miền báo lỗi tại ô và chặn lưu", async () => {
    await renderTab();

    const input = inputByLabel(container, "Hằng số k của RRF");
    await typeInto(input, "0");

    expect(fieldOf(input).textContent).toContain("Giá trị phải trong khoảng 1–1000.");
    expect(input.getAttribute("aria-invalid")).toBe("true");
    const bar = await vi.waitFor(() => container.querySelector('[aria-label="Thay đổi chưa lưu"]')!);
    expect(buttonByText(bar, "Lưu cấu hình")!.disabled).toBe(true);

    await typeInto(input, "2.5");
    expect(fieldOf(input).textContent).toContain("Giá trị phải là số nguyên.");
  });

  it("số đoạn không vượt RETRIEVAL_MAX_TOP_K của API", async () => {
    mockTuning.get.mockResolvedValue(makeConfig({ retrieval: { max_top_k: 8 } }));
    await renderTab();

    const input = inputByLabel(container, "Số đoạn đưa vào ngữ cảnh");
    await typeInto(input, "9");

    expect(fieldOf(input).textContent).toContain("Giá trị phải trong khoảng 1–8.");
  });

  it("lỗi 422 từ máy chủ hiện bằng ErrorAlert", async () => {
    mockTuning.save.mockRejectedValue(new ApiError({ status: 422, detail: "answer.cache_ttl_days phải trong khoảng 1..90." }));
    await renderTab();

    await typeInto(inputByLabel(container, "Thời hạn bộ nhớ đệm (ngày)"), "30");
    await save();

    await vi.waitFor(() =>
      expect(container.querySelector('[role="alert"]')?.textContent).toContain("answer.cache_ttl_days phải trong khoảng 1..90.")
    );
    expect(mockNotify.error).toHaveBeenCalled();
    // Ô đang sửa vẫn giữ giá trị để sửa lại.
    expect(inputByLabel(container, "Thời hạn bộ nhớ đệm (ngày)").value).toBe("30");
  });

  it("giá trị .env ngoài miền giao diện chỉ cảnh báo, không gửi lại", async () => {
    mockTuning.get.mockResolvedValue(makeConfig({ llm: { timeout: 900 } }));
    mockTuning.save.mockResolvedValue(makeConfig({ llm: { timeout: 900 } }));
    await renderTab();

    const timeout = inputByLabel(container, "Thời gian chờ mỗi lần gọi (giây)");
    expect(fieldOf(timeout).textContent).toContain("nằm ngoài khoảng 1–600");
    await typeInto(inputByLabel(container, "Số lần thử lại"), "3");
    await save();

    expect(mockTuning.save).toHaveBeenCalledWith({ llm: { max_retries: 3 } });
  });

  it("trọng số heuristic chỉ hiện khi reranker là heuristic", async () => {
    await renderTab();
    expect(container.textContent).not.toContain("RERANKER_VECTOR_WEIGHT");
    expect(container.textContent).toContain("mô hình đang dùng là jina");

    act(() => root.unmount());
    root = createRoot(container);
    mockTuning.get.mockResolvedValue(makeConfig({ reranker: { provider: "heuristic" } }));
    await renderTab();

    expect(inputByLabel(container, "Trọng số điểm vector").value).toBe("0.45");
    expect(container.textContent).toContain("RERANKER_LEXICAL_WEIGHT");
  });

  it("ô heuristic sửa dở bị ẩn khi đổi reranker thì không đếm, không chặn và không gửi", async () => {
    mockTuning.get.mockResolvedValue(makeConfig({ reranker: { provider: "heuristic" } }));
    await renderTab(true);
    await typeInto(inputByLabel(container, "Trọng số điểm vector"), "");
    await typeInto(inputByLabel(container, "Hằng số k của RRF"), "30");
    await vi.waitFor(() => expect(container.textContent).toContain("2 thay đổi chưa lưu"));

    // Tab Mô hình đổi sang jina: ô trọng số ẩn đi.
    await act(async () => root.render(<TuningTab active={false} />));
    mockTuning.get.mockResolvedValue(makeConfig({ reranker: { provider: "jina" } }));
    mockTuning.save.mockResolvedValue(makeConfig({ retrieval: { hybrid_rrf_k: 30 } }));
    await act(async () => root.render(<TuningTab active />));

    await vi.waitFor(() => expect(container.textContent).not.toContain("RERANKER_VECTOR_WEIGHT"));
    expect(container.textContent).toContain("1 thay đổi chưa lưu");
    await save();
    expect(mockTuning.save).toHaveBeenCalledWith({ retrieval: { hybrid_rrf_k: 30 } });
  });

  it("xoá trống ngưỡng khi mô hình chưa hiệu chỉnh thì báo tín hiệu bị tắt", async () => {
    mockTuning.get.mockResolvedValue(
      makeConfig({ guardrails: { min_rerank_score: 0.4, rerank_threshold_source: "override", calibrated_min_rerank_score: null } })
    );
    await renderTab();

    const input = inputByLabel(container, "Ngưỡng điểm xếp hạng lại");
    await typeInto(input, "");

    expect(fieldOf(input).textContent).toContain("chưa có bảng hiệu chỉnh nên tín hiệu này bị tắt");
    expect(fieldOf(input).textContent).not.toContain("dùng bảng hiệu chỉnh theo mô hình");
  });

  it("Dùng giá trị hiệu chỉnh bỏ ghi đè ngưỡng (gửi null)", async () => {
    mockTuning.get.mockResolvedValue(
      makeConfig({ guardrails: { min_vector_score: 0.5, vector_threshold_source: "override", calibrated_min_vector_score: 0.37 } })
    );
    mockTuning.save.mockResolvedValue(makeConfig());
    await renderTab();

    const input = inputByLabel(container, "Ngưỡng cosine vector");
    expect(fieldOf(input).textContent).toContain("Nguồn: Ghi đè");
    await act(async () => buttonByText(fieldOf(input), "Dùng giá trị hiệu chỉnh")!.click());
    expect(input.value).toBe("");
    expect(fieldOf(input).textContent).toContain("dùng bảng hiệu chỉnh theo mô hình");
    await save();

    expect(mockTuning.save).toHaveBeenCalledWith({ guardrails: { min_vector_score: null } });
  });

  it("reranker API chưa hiệu chỉnh thì hướng dẫn đo ngưỡng", async () => {
    await renderTab();

    expect(fieldOf(inputByLabel(container, "Ngưỡng điểm xếp hạng lại")).textContent).toContain("evaluation.confidence --sweep");
  });

  it("hiện lại tab thì tải lại cấu hình, giữ ô đang sửa", async () => {
    await renderTab(true);
    await typeInto(inputByLabel(container, "Hằng số k của RRF"), "30");

    await act(async () => root.render(<TuningTab active={false} />));
    // Tab Mô hình vừa đổi sang reranker heuristic; tab khác đổi top_k.
    mockTuning.get.mockResolvedValue(
      makeConfig({ reranker: { provider: "heuristic" }, retrieval: { top_k: 6 }, guardrails: { vector_threshold_source: "uncalibrated" } })
    );
    await act(async () => root.render(<TuningTab active />));

    await vi.waitFor(() => expect(inputByLabel(container, "Số đoạn đưa vào ngữ cảnh").value).toBe("6"));
    expect(mockTuning.get).toHaveBeenCalledTimes(2);
    expect(inputByLabel(container, "Hằng số k của RRF").value).toBe("30");
    expect(container.textContent).toContain("RERANKER_VECTOR_WEIGHT");
    expect(fieldOf(inputByLabel(container, "Ngưỡng cosine vector")).textContent).toContain("Nguồn: Chưa hiệu chỉnh");
    expect(container.textContent).toContain("1 thay đổi chưa lưu");
  });
});
