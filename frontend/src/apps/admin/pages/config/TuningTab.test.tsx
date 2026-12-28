import { act } from "react";
import { createRoot, type Root } from "react-dom/client";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { ApiError } from "@/api/errors";
import type { TuningConfig } from "@/api/types";
import { installIntersectionObserver, installViewport } from "@/test/viewport";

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
    experiment: {
      normalization_enabled: true,
      follow_up_rewrite_enabled: true,
      query_correction_enabled: true,
      query_rewrite_use_llm: true,
      multi_query_enabled: true,
      multi_query_use_llm: true,
      query_decomposition_enabled: true,
      retrieval_mode: "hybrid",
      reranker_enabled: true,
      cache_enabled: true,
      audience_priority_enabled: true,
      audience_context_enabled: true,
      official_priority_enabled: true,
      graph_curriculum_enabled: false,
      graph_regulation_enabled: false,
      graph_aggregate_enabled: false,
    },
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
    answer: { turn_deadline_seconds: 60, reasoning_stream_enabled: true, related_questions_count: 3, related_check_enabled: true, cache_ttl_days: 7, advisory_enabled: true },
    chunking: {
      chunk_size: 2048,
      chunk_overlap: 256,
      parent_child_enabled: true,
      child_chunk_size: 1024,
      child_chunk_overlap: 128,
      min_child_chunk_chars: 120,
      chunk_strategy: "legal",
      fixed_chunks_enabled: false,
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

function fieldOf(input: Element): HTMLElement {
  return input.closest("[data-field]") as HTMLElement;
}

function sectionByTitle(title: string): HTMLElement {
  const heading = [...document.querySelectorAll("section h2")].find((el) => el.textContent?.trim() === title);
  if (!heading) throw new Error(`Không thấy nhóm ${title}`);
  return heading.closest("section") as HTMLElement;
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
    expect(container.textContent).toContain("Ngưỡng căn cứ và phạm vi");
    expect(container.textContent).not.toContain("Confidence gate");
  });

  it("xếp nhóm theo luồng một lượt chat, nhóm Nạp tài liệu ở cuối", async () => {
    await renderTab();

    const titles = [...container.querySelectorAll("section h2")].map((el) => el.textContent?.trim());
    expect(titles).toEqual([
      "Hội thoại",
      "Truy vấn",
      "Truy xuất",
      "Xếp hạng lại",
      "Ngưỡng căn cứ và phạm vi",
      "Sinh câu trả lời",
      "Nạp tài liệu",
    ]);
  });

  it("nhóm Nạp tài liệu gồm công tắc bản scan và tham số chia đoạn chỉ đọc", async () => {
    await renderTab();

    const ingest = sectionByTitle("Nạp tài liệu");
    expect(ingest.querySelector('[aria-label="Tự nhận diện bản scan"]')).not.toBeNull();
    expect(ingest.textContent).toContain("Áp dụng ở lần nạp sau");
    expect(ingest.textContent).toContain("Chỉ đọc · chỉnh trong .env");
    expect(ingest.textContent).toContain("MIN_CHILD_CHUNK_CHARS");
    expect(ingest.textContent).toContain("2048");
    expect(sectionByTitle("Truy xuất").textContent).not.toContain("SCAN_DETECTION_ENABLED");
  });

  it("thay banner vàng bằng một dòng ghi chú", async () => {
    await renderTab();

    expect(container.querySelector('[role="note"]')).toBeNull();
    expect(container.textContent).toContain("Giá trị lưu ở đây được ưu tiên hơn tệp .env và còn sau khi khởi động lại.");
  });

  it("hiện các tham số mới của A1 ở tab Tham số: ngưỡng chọn nhóm, nhận diện bản scan", async () => {
    await renderTab();

    expect(inputByLabel(container, "Ngưỡng chọn nhóm").value).toBe("0.36");
    expect(container.querySelector('[aria-label="Tự nhận diện bản scan"]')).not.toBeNull();
    expect(container.textContent).toContain("RETRIEVAL_MIN_GROUP_VECTOR_SCORE");
    expect(container.textContent).toContain("SCAN_DETECTION_ENABLED");
    expect(container.textContent).not.toContain("AUDIENCE_CONTEXT_ENABLED");
    expect(container.textContent).not.toContain("OFFICIAL_PRIORITY_ENABLED");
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

  it("chip Mặc định của ô số điền giá trị trong tuning_defaults", async () => {
    mockTuning.get.mockResolvedValue(makeConfig({ guardrails: { min_bm25_folded_norm_score: null } }));
    mockTuning.save.mockResolvedValue(makeConfig());
    await renderTab();

    const input = inputByLabel(container, "Ngưỡng căn cứ: BM25 cho câu thiếu dấu");
    expect(input.value).toBe("");
    await act(async () => buttonByText(fieldOf(input), "Mặc định: 0.4")!.click());
    expect(input.value).toBe("0.4");
    // Đã về mặc định thì chip biến mất.
    expect(buttonByText(fieldOf(input), "Mặc định: 0.4")).toBeUndefined();
    await save();

    expect(mockTuning.save).toHaveBeenCalledWith({ guardrails: { min_bm25_folded_norm_score: 0.4 } });
  });

  it("ô đang bằng mặc định thì không có chip", async () => {
    await renderTab();

    expect(buttonByText(fieldOf(inputByLabel(container, "Hằng số k của RRF")), "Mặc định: 60")).toBeUndefined();
    await typeInto(inputByLabel(container, "Hằng số k của RRF"), "30");
    expect(buttonByText(fieldOf(inputByLabel(container, "Hằng số k của RRF")), "Mặc định: 60")).toBeDefined();
  });

  it("chip Mặc định của công tắc đặt lại công tắc", async () => {
    mockTuning.get.mockResolvedValue(makeConfig({ tuning_defaults: { "answer.advisory_enabled": false } }));
    mockTuning.save.mockResolvedValue(makeConfig());
    await renderTab();

    const toggle = container.querySelector('[aria-label="Khuyến cáo đối chiếu văn bản gốc"]') as HTMLButtonElement;
    await act(async () => buttonByText(fieldOf(toggle), "Mặc định: Tắt")!.click());
    expect(toggle.getAttribute("aria-checked")).toBe("false");
    await save();

    expect(mockTuning.save).toHaveBeenCalledWith({ answer: { advisory_enabled: false } });
  });

  it("chip Mặc định của ô để trống được ghi 'tắt' và xóa trắng ô", async () => {
    mockTuning.get.mockResolvedValue(makeConfig({ tuning_defaults: { "retrieval.hybrid_folded_vector_weight": null } }));
    mockTuning.save.mockResolvedValue(makeConfig());
    await renderTab();

    const input = inputByLabel(container, "Trọng số vector cho câu thiếu dấu");
    await act(async () => buttonByText(fieldOf(input), "Mặc định: tắt")!.click());
    expect(input.value).toBe("");
    await save();

    expect(mockTuning.save).toHaveBeenCalledWith({ retrieval: { hybrid_folded_vector_weight: null } });
  });

  it("tắt lịch sử hội thoại thì ô phụ thuộc mờ đi nhưng vẫn sửa và gửi được", async () => {
    mockTuning.save.mockResolvedValue(makeConfig());
    await renderTab();

    const maxMessages = inputByLabel(container, "Số tin nhắn tối đa");
    expect(fieldOf(maxMessages).hasAttribute("data-inactive")).toBe(false);
    await act(async () => (container.querySelector('[aria-label="Dùng lịch sử hội thoại"]') as HTMLButtonElement).click());

    expect(fieldOf(maxMessages).hasAttribute("data-inactive")).toBe(true);
    expect(fieldOf(inputByLabel(container, "Số ký tự tối đa")).hasAttribute("data-inactive")).toBe(true);
    expect(fieldOf(maxMessages).textContent).toContain("Dùng lịch sử hội thoại");
    expect(maxMessages.disabled).toBe(false);
    await typeInto(maxMessages, "10");
    await save();

    expect(mockTuning.save).toHaveBeenCalledWith({ conversation: { memory_enabled: false, max_messages: 10 } });
  });

  it("cờ tab Chatbot đang tắt thì ô truy vấn mờ đi, kèm liên kết sang tab Chatbot", async () => {
    mockTuning.get.mockResolvedValue(makeConfig({ experiment: { multi_query_enabled: false } }));
    mockTuning.save.mockResolvedValue(makeConfig());
    await renderTab();

    const count = fieldOf(inputByLabel(container, "Số biến thể truy vấn"));
    expect(count.hasAttribute("data-inactive")).toBe(true);
    expect(count.textContent).toContain("Đang tắt ở tab Chatbot");
    expect(count.querySelector("a")?.getAttribute("href")).toBe("/admin/config");
    expect(fieldOf(inputByLabel(container, "Số truy vấn con tối đa")).hasAttribute("data-inactive")).toBe(false);

    await typeInto(inputByLabel(container, "Số biến thể truy vấn"), "5");
    await save();
    expect(mockTuning.save).toHaveBeenCalledWith({ retrieval: { multi_query_count: 5 } });
  });

  it("tắt tách câu hỏi nhiều ý thì ô số truy vấn con mờ đi", async () => {
    mockTuning.get.mockResolvedValue(makeConfig({ experiment: { query_decomposition_enabled: false } }));
    await renderTab();

    const field = fieldOf(inputByLabel(container, "Số truy vấn con tối đa"));
    expect(field.hasAttribute("data-inactive")).toBe(true);
    expect(field.textContent).toContain("Đang tắt ở tab Chatbot");
  });

  it("tắt xếp hạng lại thì cả nhóm và ngưỡng điểm xếp hạng lại mờ đi", async () => {
    mockTuning.get.mockResolvedValue(makeConfig({ reranker: { enabled: false } }));
    await renderTab();

    const section = sectionByTitle("Xếp hạng lại");
    expect(section.hasAttribute("data-inactive")).toBe(true);
    expect(section.textContent).toContain("đang tắt ở tab Chatbot");
    expect(fieldOf(inputByLabel(container, "Ngưỡng căn cứ: điểm xếp hạng lại")).hasAttribute("data-inactive")).toBe(true);
    expect(fieldOf(inputByLabel(container, "Ngưỡng căn cứ: cosine vector")).hasAttribute("data-inactive")).toBe(false);
    expect(sectionByTitle("Truy xuất").hasAttribute("data-inactive")).toBe(false);
  });

  it("ngưỡng chọn nhóm không thấp hơn ngưỡng cosine đang nhập thì cảnh báo, không chặn lưu", async () => {
    await renderTab();

    const group = inputByLabel(container, "Ngưỡng chọn nhóm");
    expect(fieldOf(group).textContent).not.toContain("không bao giờ chạy");
    await typeInto(inputByLabel(container, "Ngưỡng căn cứ: cosine vector"), "0.3");

    expect(fieldOf(group).textContent).toContain("nhánh chọn nhóm sẽ không bao giờ chạy");
    const bar = await vi.waitFor(() => container.querySelector('[aria-label="Thay đổi chưa lưu"]')!);
    expect(buttonByText(bar, "Lưu cấu hình")!.disabled).toBe(false);
  });

  it("ô cosine trống thì so ngưỡng chọn nhóm với giá trị hiệu chỉnh", async () => {
    mockTuning.get.mockResolvedValue(
      makeConfig({ guardrails: { min_vector_score: null, vector_threshold_source: "uncalibrated", calibrated_min_vector_score: 0.37 } })
    );
    await renderTab();

    const group = inputByLabel(container, "Ngưỡng chọn nhóm");
    await typeInto(group, "0.37");
    expect(fieldOf(group).textContent).toContain("nhánh chọn nhóm sẽ không bao giờ chạy");
    await typeInto(group, "0.3");
    expect(fieldOf(group).textContent).not.toContain("không bao giờ chạy");
  });

  it("không có ngưỡng cosine lẫn giá trị hiệu chỉnh thì không cảnh báo ngưỡng chọn nhóm", async () => {
    mockTuning.get.mockResolvedValue(
      makeConfig({ guardrails: { min_vector_score: null, vector_threshold_source: "uncalibrated", calibrated_min_vector_score: null } })
    );
    await renderTab();

    const group = inputByLabel(container, "Ngưỡng chọn nhóm");
    await typeInto(group, "0.9");
    expect(fieldOf(group).textContent).not.toContain("không bao giờ chạy");
  });

  it("tín hiệu vector không áp dụng thì không cảnh báo ngưỡng chọn nhóm", async () => {
    mockTuning.get.mockResolvedValue(
      makeConfig({ guardrails: { min_vector_score: 0.37, vector_threshold_source: "not_applicable", calibrated_min_vector_score: 0.37 } })
    );
    await renderTab();

    const group = inputByLabel(container, "Ngưỡng chọn nhóm");
    await typeInto(group, "0.9");
    expect(fieldOf(group).textContent).not.toContain("không bao giờ chạy");
  });

  it("thanh lưu nhắc việc xóa bộ nhớ đệm câu trả lời", async () => {
    await renderTab();
    await typeInto(inputByLabel(container, "Hằng số k của RRF"), "30");

    const bar = await vi.waitFor(() => container.querySelector('[aria-label="Thay đổi chưa lưu"]')!);
    expect(bar.textContent).toContain("Lưu sẽ xóa bộ nhớ đệm câu trả lời");
    expect(bar.textContent).not.toContain("ô lỗi");
  });

  it("liên kết N ô lỗi focus ô lỗi đầu tiên theo thứ tự hiển thị", async () => {
    await renderTab();
    await typeInto(inputByLabel(container, "Hằng số k của RRF"), "0");
    await typeInto(inputByLabel(container, "Số tin nhắn tối đa"), "500");

    const bar = await vi.waitFor(() => container.querySelector('[aria-label="Thay đổi chưa lưu"]')!);
    await act(async () => buttonByText(bar, "2 ô lỗi")!.click());

    expect(document.activeElement).toBe(inputByLabel(container, "Số tin nhắn tối đa"));
  });

  it("ô đã sửa mà chưa lưu được đánh dấu, sửa về như cũ thì bỏ dấu", async () => {
    await renderTab();

    const input = inputByLabel(container, "Hằng số k của RRF");
    expect(fieldOf(input).hasAttribute("data-dirty")).toBe(false);
    await typeInto(input, "30");
    expect(fieldOf(input).hasAttribute("data-dirty")).toBe(true);
    await typeInto(input, "60");
    expect(fieldOf(input).hasAttribute("data-dirty")).toBe(false);
  });

  it("mục lục: mỗi nhóm một mục, kèm số ô đã sửa và chấm lỗi, bấm thì cuộn tới nhóm", async () => {
    await renderTab();

    const toc = container.querySelector('nav[aria-label="Mục lục tham số"]')!;
    const items = () => [...toc.querySelectorAll("button")];
    expect(items().map((btn) => btn.textContent)).toEqual([
      "Hội thoại",
      "Truy vấn",
      "Truy xuất",
      "Xếp hạng lại",
      "Ngưỡng căn cứ và phạm vi",
      "Sinh câu trả lời",
      "Nạp tài liệu",
    ]);

    await typeInto(inputByLabel(container, "Hằng số k của RRF"), "30");
    await typeInto(inputByLabel(container, "Trọng số vector"), "2");
    const retrieval = items().find((btn) => btn.textContent?.startsWith("Truy xuất"))!;
    expect(retrieval.textContent).toBe("Truy xuất · 2");
    expect(retrieval.querySelector('[aria-label="Có ô lỗi"]')).not.toBeNull();
    expect(items()[0].querySelector('[aria-label="Có ô lỗi"]')).toBeNull();

    const scroll = vi.spyOn(Element.prototype, "scrollIntoView");
    await act(async () => retrieval.click());
    expect(scroll.mock.contexts[0]).toBe(sectionByTitle("Truy xuất"));
    expect(retrieval.getAttribute("aria-current")).toBe("true");
    scroll.mockRestore();
  });

  describe("mục lục theo dõi nhóm đang xem", () => {
    // Nhóm (theo tiêu đề) đang giao với vùng theo dõi; phần tử không phải nhóm là mốc cuối nội dung.
    let inView: string[];
    let endVisible: boolean;
    let viewport: ReturnType<typeof installViewport>;
    let observer: ReturnType<typeof installIntersectionObserver>;

    const setScrollY = (value: number) => Object.defineProperty(window, "scrollY", { configurable: true, value });
    const activeTocItem = () =>
      container.querySelector('nav[aria-label="Mục lục tham số"] [aria-current="true"]')?.textContent;

    beforeEach(() => {
      inView = [];
      endVisible = false;
      setScrollY(0);
      viewport = installViewport(1440);
      observer = installIntersectionObserver((element) =>
        element.tagName === "SECTION" ? inView.includes(element.querySelector("h2")?.textContent ?? "") : endVisible
      );
    });

    afterEach(() => {
      viewport.restore();
      observer.restore();
      setScrollY(0);
    });

    it("đánh dấu nhóm đang xem ngay khi mở tab, chưa cần cuộn", async () => {
      setScrollY(800);
      inView = ["Truy xuất"];
      await renderTab();

      await vi.waitFor(() => expect(activeTocItem()).toBe("Truy xuất"));
    });

    it("cuộn thì đánh dấu nhóm đầu tiên giao với vùng theo dõi", async () => {
      await renderTab();
      await vi.waitFor(() => expect(activeTocItem()).toBe("Hội thoại"));

      setScrollY(1500);
      inView = ["Ngưỡng căn cứ và phạm vi", "Sinh câu trả lời"];
      await act(async () => observer.notifyAll());

      expect(activeTocItem()).toBe("Ngưỡng căn cứ và phạm vi");
    });

    it("cuộn tới cuối thì đánh dấu Nạp tài liệu dù nhóm này không lên tới vùng theo dõi", async () => {
      await renderTab();

      setScrollY(2400);
      inView = ["Sinh câu trả lời"];
      endVisible = true;
      await act(async () => observer.notifyAll());

      expect(activeTocItem()).toBe("Nạp tài liệu");
    });

    it("hiện lại tab thì tính lại nhóm đang xem", async () => {
      await renderTab();
      await vi.waitFor(() => expect(activeTocItem()).toBe("Hội thoại"));

      await act(async () => root.render(<TuningTab active={false} />));
      expect(observer.activeCount).toBe(0);
      // Trong lúc tab ẩn, vùng cuộn đã bị tab khác dời đi.
      setScrollY(1200);
      inView = ["Xếp hạng lại"];
      await act(async () => root.render(<TuningTab active />));

      await vi.waitFor(() => expect(activeTocItem()).toBe("Xếp hạng lại"));
    });

    it("dưới lg (mục lục ẩn) không theo dõi; rộng tới lg thì bắt đầu theo dõi", async () => {
      viewport.setWidth(900);
      setScrollY(800);
      inView = ["Truy xuất"];
      await renderTab();

      expect(observer.activeCount).toBe(0);
      expect(activeTocItem()).toBe("Hội thoại");

      await act(async () => viewport.setWidth(1440));
      await vi.waitFor(() => expect(activeTocItem()).toBe("Truy xuất"));

      await act(async () => viewport.setWidth(900));
      expect(observer.activeCount).toBe(0);
    });
  });

  it("tên biến .env chung dòng với khoảng hợp lệ, max của số đoạn theo API", async () => {
    mockTuning.get.mockResolvedValue(makeConfig({ retrieval: { max_top_k: 8 } }));
    await renderTab();

    expect(fieldOf(inputByLabel(container, "Số đoạn đưa vào ngữ cảnh")).textContent).toContain("RETRIEVAL_DEFAULT_TOP_K · 1–8");
    expect(fieldOf(container.querySelector('[aria-label="Hiện quá trình suy luận"]')!).textContent).toContain("LLM_REASONING_STREAM_ENABLED");
    expect(fieldOf(container.querySelector('[aria-label="Hiện quá trình suy luận"]')!).textContent).not.toContain("·");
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
    expect(sectionByTitle("Xếp hạng lại").querySelector("[data-slot=card-header]")!.textContent).toContain("Mô hình: jina");
    expect(container.textContent).not.toContain("Trọng số điểm chỉ dùng");

    act(() => root.unmount());
    root = createRoot(container);
    mockTuning.get.mockResolvedValue(makeConfig({ reranker: { provider: "heuristic" } }));
    await renderTab();

    expect(inputByLabel(container, "Trọng số điểm vector").value).toBe("0.45");
    expect(container.textContent).toContain("RERANKER_LEXICAL_WEIGHT");
    expect(container.textContent).not.toContain("Mô hình: heuristic");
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

    const input = inputByLabel(container, "Ngưỡng căn cứ: điểm xếp hạng lại");
    await typeInto(input, "");

    expect(fieldOf(input).textContent).toContain("chưa có bảng hiệu chỉnh nên tín hiệu này bị tắt");
    expect(fieldOf(input).textContent).not.toContain("dùng bảng hiệu chỉnh theo mô hình");
  });

  it("chip Mặc định của ngưỡng có bảng hiệu chỉnh bỏ ghi đè (gửi null)", async () => {
    mockTuning.get.mockResolvedValue(
      makeConfig({
        guardrails: { min_vector_score: 0.5, vector_threshold_source: "override", calibrated_min_vector_score: 0.37 },
        tuning_defaults: { "guardrails.min_vector_score": null },
      })
    );
    mockTuning.save.mockResolvedValue(makeConfig());
    await renderTab();

    const input = inputByLabel(container, "Ngưỡng căn cứ: cosine vector");
    expect(fieldOf(input).textContent).toContain("Nguồn: Ghi đè");
    expect(buttonByText(fieldOf(input), "Dùng giá trị hiệu chỉnh")).toBeUndefined();
    await act(async () => buttonByText(fieldOf(input), "Mặc định: hiệu chỉnh (0.37)")!.click());
    expect(input.value).toBe("");
    expect(fieldOf(input).textContent).toContain("dùng bảng hiệu chỉnh theo mô hình");
    await save();

    expect(mockTuning.save).toHaveBeenCalledWith({ guardrails: { min_vector_score: null } });
  });

  it("ngưỡng chưa có giá trị hiệu chỉnh thì chip ghi (chưa có)", async () => {
    mockTuning.get.mockResolvedValue(
      makeConfig({
        guardrails: { min_rerank_score: 0.4, rerank_threshold_source: "override", calibrated_min_rerank_score: null },
        tuning_defaults: { "guardrails.min_rerank_score": null },
      })
    );
    await renderTab();

    const input = inputByLabel(container, "Ngưỡng căn cứ: điểm xếp hạng lại");
    await act(async () => buttonByText(fieldOf(input), "Mặc định: hiệu chỉnh (chưa có)")!.click());
    expect(input.value).toBe("");
  });

  it("ngưỡng đang theo bảng hiệu chỉnh thì không có chip Mặc định", async () => {
    mockTuning.get.mockResolvedValue(makeConfig({ tuning_defaults: { "guardrails.min_vector_score": null } }));
    await renderTab();

    const field = fieldOf(inputByLabel(container, "Ngưỡng căn cứ: cosine vector"));
    expect([...field.querySelectorAll("button")].some((btn) => btn.textContent?.startsWith("Mặc định"))).toBe(false);
  });

  it("reranker API chưa hiệu chỉnh thì nút ⓘ hướng dẫn đo ngưỡng", async () => {
    await renderTab();

    const field = fieldOf(inputByLabel(container, "Ngưỡng căn cứ: điểm xếp hạng lại"));
    expect(field.textContent).toContain("Điểm của jina chưa có bảng hiệu chỉnh");
    expect(field.textContent).not.toContain("evaluation.confidence --sweep");
    await act(async () => (field.querySelector('[aria-label^="Giải thích"]') as HTMLButtonElement).click());
    await vi.waitFor(() => expect(document.body.textContent).toContain("python -m evaluation.confidence --sweep"));
  });

  it("ghi chú dài nằm trong popover ⓘ, dưới ô chỉ còn một câu", async () => {
    await renderTab();

    const field = fieldOf(inputByLabel(container, "Ngưỡng chọn nhóm"));
    expect(field.textContent).not.toContain("nhóm mặc định");
    await act(async () => (field.querySelector('[aria-label="Giải thích: Ngưỡng chọn nhóm"]') as HTMLButtonElement).click());
    await vi.waitFor(() => expect(document.body.textContent).toContain("không thì chỉ nhóm mặc định"));
    for (const label of ["Tách từ tiếng Việt cho tìm kiếm từ khoá", "Tự nhận diện bản scan"]) {
      const toggle = container.querySelector(`[aria-label="${label}"]`)!;
      expect(fieldOf(toggle).querySelector(`[aria-label="Giải thích: ${label}"]`)).not.toBeNull();
    }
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
    expect(fieldOf(inputByLabel(container, "Ngưỡng căn cứ: cosine vector")).textContent).toContain("Nguồn: Chưa hiệu chỉnh");
    expect(container.textContent).toContain("1 thay đổi chưa lưu");
  });

  it("ẩn lựa chọn Cố định của Cách chia đoạn khi Bộ đoạn chia cố định đang tắt", async () => {
    await renderTab();

    const toggle = container.querySelector('[aria-label="Cách chia đoạn"]')!;
    expect(toggle).not.toBeNull();
    expect(buttonByText(toggle, "Theo Điều, Khoản")).toBeDefined();
    expect(buttonByText(toggle, "Cố định")).toBeUndefined();
    expect(container.textContent).toContain("CHUNK_STRATEGY");
    expect(container.textContent).toContain("FIXED_CHUNKS_ENABLED");
  });

  it("bật bộ đoạn cố định thì hiện lựa chọn Cố định, tắt lại thì Cách chia đoạn về Theo Điều, Khoản", async () => {
    mockTuning.get.mockResolvedValue(makeConfig({ chunking: { fixed_chunks_enabled: true, chunk_strategy: "fixed" } }));
    mockTuning.save.mockResolvedValue(makeConfig({ chunking: { fixed_chunks_enabled: false, chunk_strategy: "legal" } }));
    await renderTab();

    const toggle = container.querySelector('[aria-label="Cách chia đoạn"]')!;
    expect(buttonByText(toggle, "Cố định")?.getAttribute("data-state")).toBe("on");

    await act(async () => {
      container.querySelector<HTMLButtonElement>('[aria-label="Bộ đoạn chia cố định"]')!.click();
    });

    expect(buttonByText(toggle, "Cố định")).toBeUndefined();
    await save();

    expect(mockTuning.save).toHaveBeenCalledWith({
      chunking: { fixed_chunks_enabled: false, chunk_strategy: "legal" },
    });
  });
});
