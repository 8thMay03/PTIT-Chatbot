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
    llm: { temperature: 0 },
    retrieval: { top_k: 4, max_top_k: 10 },
    reranker: { enabled: true, provider: "jina" },
    guardrails: {
      scope_enabled: true,
      min_vector_score: 0.37,
      min_rerank_score: null,
      vector_threshold_source: "calibrated",
      calibrated_min_vector_score: 0.37,
      rerank_threshold_source: "uncalibrated",
      calibrated_min_rerank_score: null,
    },
    conversation: { memory_enabled: true, max_messages: 6 },
    answer: { turn_deadline_seconds: 60, reasoning_stream_enabled: true, related_questions_count: 3, cache_ttl_days: 7, advisory_enabled: true },
    chunking: { scan_detection_enabled: true },
    tuning_defaults: { "answer.cache_ttl_days": 7, "conversation.max_messages": 6 },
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
    expect(container.textContent).toContain("Truy xuất và căn cứ");
    expect(container.textContent).not.toContain("Confidence gate");
  });

  it("chia 13 ô vận hành thành bốn nhóm theo luồng một lượt chat", async () => {
    await renderTab();

    const titles = [...container.querySelectorAll("section h2")].map((el) => el.textContent?.trim());
    expect(titles).toEqual(["Hội thoại", "Truy xuất và căn cứ", "Sinh câu trả lời", "Nạp tài liệu"]);
    const fieldsOf = (title: string) => [...sectionByTitle(title).querySelectorAll("[data-field]")].map((el) => el.getAttribute("data-field"));
    expect(fieldsOf("Hội thoại")).toEqual(["conversation.memory_enabled", "conversation.max_messages"]);
    expect(fieldsOf("Truy xuất và căn cứ")).toEqual([
      "retrieval.top_k",
      "guardrails.scope_enabled",
      "guardrails.min_vector_score",
      "guardrails.min_rerank_score",
    ]);
    expect(fieldsOf("Sinh câu trả lời")).toEqual([
      "llm.temperature",
      "answer.turn_deadline_seconds",
      "answer.reasoning_stream_enabled",
      "answer.related_questions_count",
      "answer.cache_ttl_days",
      "answer.advisory_enabled",
    ]);
    expect(fieldsOf("Nạp tài liệu")).toEqual(["chunking.scan_detection_enabled"]);
  });

  it("nhóm Truy xuất và căn cứ mô tả câu không đủ căn cứ", async () => {
    await renderTab();

    expect(sectionByTitle("Truy xuất và căn cứ").querySelector("[data-slot=card-header]")!.textContent).toContain("câu không đủ căn cứ");
  });

  it("tham số thực nghiệm chỉ đặt trong .env không có ô, kể cả khi reranker là heuristic", async () => {
    mockTuning.get.mockResolvedValue(makeConfig({ reranker: { provider: "heuristic" } }));
    await renderTab();

    for (const name of [
      "CONVERSATION_MEMORY_MAX_CHARS",
      "MULTI_QUERY_COUNT",
      "HYBRID_RRF_K",
      "AUDIENCE_CONTEXT_ENABLED",
      "RERANKER_VECTOR_WEIGHT",
      "RETRIEVAL_MIN_BM25_NORM_SCORE",
      "RETRIEVAL_MIN_GROUP_VECTOR_SCORE",
      "LLM_TIMEOUT",
      "LLM_MAX_RETRIES",
    ]) {
      expect(container.textContent).not.toContain(name);
    }
  });

  it("nhóm Nạp tài liệu chỉ còn công tắc bản scan, không còn danh sách chia đoạn chỉ đọc", async () => {
    await renderTab();

    const ingest = sectionByTitle("Nạp tài liệu");
    expect(ingest.querySelector('[aria-label="Tự nhận diện bản scan"]')).not.toBeNull();
    expect(ingest.textContent).toContain("Áp dụng ở lần nạp sau");
    expect(ingest.textContent).not.toContain("Chỉ đọc");
    expect(ingest.textContent).not.toContain("CHUNK_SIZE");
    expect(ingest.textContent).not.toContain("MIN_CHILD_CHUNK_CHARS");
  });

  it("không còn mục lục bên phải", async () => {
    await renderTab();

    expect(container.querySelector('nav[aria-label="Mục lục tham số"]')).toBeNull();
  });

  it("thay banner vàng bằng một dòng ghi chú", async () => {
    await renderTab();

    expect(container.querySelector('[role="note"]')).toBeNull();
    expect(container.textContent).toContain("Giá trị lưu ở đây được ưu tiên hơn tệp .env và còn sau khi khởi động lại.");
  });

  it("không tải tab Tham số khi chỉ mở tab Chatbot", async () => {
    await act(async () => root.render(<ConfigPage tab="experiment" />));

    expect(mockTuning.get).not.toHaveBeenCalled();
  });

  it("lưu chỉ gửi trường đã đổi", async () => {
    mockTuning.save.mockResolvedValue(makeConfig({ retrieval: { top_k: 6 } }));
    await renderTab();

    await typeInto(inputByLabel(container, "Số đoạn đưa vào ngữ cảnh"), "6");
    await typeInto(inputByLabel(container, "Số tin nhắn tối đa"), "10");
    await act(async () => (container.querySelector('[aria-label="Hiện quá trình suy luận"]') as HTMLButtonElement).click());
    await vi.waitFor(() => expect(container.textContent).toContain("3 thay đổi chưa lưu"));
    await save();

    expect(mockTuning.save).toHaveBeenCalledWith({
      conversation: { max_messages: 10 },
      retrieval: { top_k: 6 },
      answer: { reasoning_stream_enabled: false },
    });
    expect(mockNotify.success).toHaveBeenCalled();
    await vi.waitFor(() => expect(container.textContent).not.toContain("thay đổi chưa lưu"));
  });

  it("chip Mặc định của ô số điền giá trị trong tuning_defaults", async () => {
    mockTuning.get.mockResolvedValue(makeConfig({ answer: { cache_ttl_days: 30 } }));
    mockTuning.save.mockResolvedValue(makeConfig());
    await renderTab();

    const input = inputByLabel(container, "Thời hạn bộ nhớ đệm (ngày)");
    expect(input.value).toBe("30");
    await act(async () => buttonByText(fieldOf(input), "Mặc định: 7")!.click());
    expect(input.value).toBe("7");
    // Đã về mặc định thì chip biến mất.
    expect(buttonByText(fieldOf(input), "Mặc định: 7")).toBeUndefined();
    await save();

    expect(mockTuning.save).toHaveBeenCalledWith({ answer: { cache_ttl_days: 7 } });
  });

  it("ô đang bằng mặc định thì không có chip", async () => {
    await renderTab();

    const input = inputByLabel(container, "Thời hạn bộ nhớ đệm (ngày)");
    expect(buttonByText(fieldOf(input), "Mặc định: 7")).toBeUndefined();
    await typeInto(input, "30");
    expect(buttonByText(fieldOf(input), "Mặc định: 7")).toBeDefined();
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

  it("tắt lịch sử hội thoại thì ô số tin nhắn mờ đi nhưng vẫn sửa và gửi được", async () => {
    mockTuning.save.mockResolvedValue(makeConfig());
    await renderTab();

    const maxMessages = inputByLabel(container, "Số tin nhắn tối đa");
    expect(fieldOf(maxMessages).hasAttribute("data-inactive")).toBe(false);
    await act(async () => (container.querySelector('[aria-label="Dùng lịch sử hội thoại"]') as HTMLButtonElement).click());

    expect(fieldOf(maxMessages).hasAttribute("data-inactive")).toBe(true);
    expect(fieldOf(maxMessages).textContent).toContain("Dùng lịch sử hội thoại");
    expect(maxMessages.disabled).toBe(false);
    await typeInto(maxMessages, "10");
    await save();

    expect(mockTuning.save).toHaveBeenCalledWith({ conversation: { memory_enabled: false, max_messages: 10 } });
  });

  it("tắt xếp hạng lại thì ngưỡng điểm xếp hạng lại mờ đi, kèm liên kết sang tab Chatbot", async () => {
    mockTuning.get.mockResolvedValue(makeConfig({ reranker: { enabled: false } }));
    await renderTab();

    const rerank = fieldOf(inputByLabel(container, "Ngưỡng căn cứ: điểm xếp hạng lại"));
    expect(rerank.hasAttribute("data-inactive")).toBe(true);
    expect(rerank.textContent).toContain("Xếp hạng lại đang tắt ở tab Chatbot");
    expect(rerank.querySelector("a")?.getAttribute("href")).toBe("/admin/config");
    expect(fieldOf(inputByLabel(container, "Ngưỡng căn cứ: cosine vector")).hasAttribute("data-inactive")).toBe(false);
  });

  it("thanh lưu nhắc việc xóa bộ nhớ đệm câu trả lời", async () => {
    await renderTab();
    await typeInto(inputByLabel(container, "Số đoạn đưa vào ngữ cảnh"), "6");

    const bar = await vi.waitFor(() => container.querySelector('[aria-label="Thay đổi chưa lưu"]')!);
    expect(bar.textContent).toContain("Lưu sẽ xóa bộ nhớ đệm câu trả lời");
    expect(bar.textContent).not.toContain("ô lỗi");
  });

  it("liên kết N ô lỗi focus ô lỗi đầu tiên theo thứ tự hiển thị", async () => {
    await renderTab();
    await typeInto(inputByLabel(container, "Số đoạn đưa vào ngữ cảnh"), "0");
    await typeInto(inputByLabel(container, "Số tin nhắn tối đa"), "500");

    const bar = await vi.waitFor(() => container.querySelector('[aria-label="Thay đổi chưa lưu"]')!);
    await act(async () => buttonByText(bar, "2 ô lỗi")!.click());

    expect(document.activeElement).toBe(inputByLabel(container, "Số tin nhắn tối đa"));
  });

  it("ô đã sửa mà chưa lưu được đánh dấu, sửa về như cũ thì bỏ dấu", async () => {
    await renderTab();

    const input = inputByLabel(container, "Số đoạn đưa vào ngữ cảnh");
    expect(fieldOf(input).hasAttribute("data-dirty")).toBe(false);
    await typeInto(input, "6");
    expect(fieldOf(input).hasAttribute("data-dirty")).toBe(true);
    await typeInto(input, "4");
    expect(fieldOf(input).hasAttribute("data-dirty")).toBe(false);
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

    const input = inputByLabel(container, "Số đoạn đưa vào ngữ cảnh");
    await typeInto(input, "0");

    expect(fieldOf(input).textContent).toContain("Giá trị phải trong khoảng 1–10.");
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
    mockTuning.get.mockResolvedValue(makeConfig({ answer: { cache_ttl_days: 120 } }));
    mockTuning.save.mockResolvedValue(makeConfig({ answer: { cache_ttl_days: 120 } }));
    await renderTab();

    const ttl = inputByLabel(container, "Thời hạn bộ nhớ đệm (ngày)");
    expect(fieldOf(ttl).textContent).toContain("nằm ngoài khoảng 1–90");
    await typeInto(inputByLabel(container, "Số câu hỏi liên quan"), "2");
    await save();

    expect(mockTuning.save).toHaveBeenCalledWith({ answer: { related_questions_count: 2 } });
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

    const label = "Thời hạn LLM mỗi lượt chat (giây)";
    const field = fieldOf(inputByLabel(container, label));
    expect(field.textContent).toContain("Tính cả viết lại câu hỏi");
    expect(field.textContent).not.toContain("proxy");
    await act(async () => (field.querySelector(`[aria-label="Giải thích: ${label}"]`) as HTMLButtonElement).click());
    await vi.waitFor(() => expect(document.body.textContent).toContain("thời gian chờ 300 giây của proxy"));
    for (const toggleLabel of ["Khuyến cáo đối chiếu văn bản gốc", "Tự nhận diện bản scan"]) {
      const toggle = container.querySelector(`[aria-label="${toggleLabel}"]`)!;
      expect(fieldOf(toggle).querySelector(`[aria-label="Giải thích: ${toggleLabel}"]`)).not.toBeNull();
    }
  });

  it("hiện lại tab thì tải lại cấu hình, giữ ô đang sửa", async () => {
    await renderTab(true);
    await typeInto(inputByLabel(container, "Thời hạn bộ nhớ đệm (ngày)"), "30");

    await act(async () => root.render(<TuningTab active={false} />));
    // Tab Mô hình vừa đổi mô hình nhúng; tab khác đổi top_k.
    mockTuning.get.mockResolvedValue(makeConfig({ retrieval: { top_k: 6 }, guardrails: { vector_threshold_source: "uncalibrated" } }));
    await act(async () => root.render(<TuningTab active />));

    await vi.waitFor(() => expect(inputByLabel(container, "Số đoạn đưa vào ngữ cảnh").value).toBe("6"));
    expect(mockTuning.get).toHaveBeenCalledTimes(2);
    expect(inputByLabel(container, "Thời hạn bộ nhớ đệm (ngày)").value).toBe("30");
    expect(fieldOf(inputByLabel(container, "Ngưỡng căn cứ: cosine vector")).textContent).toContain("Nguồn: Chưa hiệu chỉnh");
    expect(container.textContent).toContain("1 thay đổi chưa lưu");
  });
});
