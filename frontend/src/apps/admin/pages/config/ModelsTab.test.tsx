import { act } from "react";
import { createRoot, type Root } from "react-dom/client";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { ApiError } from "@/api/errors";
import type { ModelRegistry } from "@/api/types";

const mockModels = {
  registry: vi.fn(),
  activate: vi.fn(),
  create: vi.fn(),
  update: vi.fn(),
  remove: vi.fn(),
  setQueryLlm: vi.fn(),
  setGraphLlm: vi.fn(),
  listProviderModels: vi.fn(),
  test: vi.fn(),
};
const mockExperiment = { get: vi.fn(), save: vi.fn() };
const mockNotify = { success: vi.fn(), error: vi.fn(), info: vi.fn(), loading: vi.fn(), dismiss: vi.fn() };

vi.mock("@/api/admin", () => ({ models: mockModels, experiment: mockExperiment }));
vi.mock("@/lib/notify", () => ({ notify: mockNotify }));

const { ModelsTab } = await import("./ModelsTab");
const { ConfigPage } = await import("@/apps/admin/pages/ConfigPage");

function makeRegistry(overrides: Partial<ModelRegistry> = {}): ModelRegistry {
  return {
    profiles: [
      { id: "llm-qwen", kind: "llm", name: "Qwen3 8B", provider: "openai_compatible", model: "qwen3:8b", base_url: "http://ollama:11434/v1", has_api_key: false },
      { id: "llm-gpt", kind: "llm", name: "GPT-4o mini", provider: "openai", model: "gpt-4o-mini", has_api_key: true },
      { id: "emb-qwen", kind: "embedding", name: "Qwen3 Embedding", provider: "openai_compatible", model: "qwen3-embedding:0.6b", base_url: "http://ollama:11434/v1", dimension: 1024, has_api_key: false },
      { id: "emb-gemini", kind: "embedding", name: "Gemini Embedding", provider: "gemini", model: "gemini-embedding-001", dimension: 768, has_api_key: true },
    ],
    active: { llm: "llm-qwen", embedding: "emb-qwen", reranker: null },
    embedding_runtime: {
      provider: "openai_compatible",
      model: "qwen3-embedding:0.6b",
      profile_id: "emb-qwen",
      vector_dim: 1024,
      restart_required: false,
      status: "ready",
      load_error: null,
    },
    env_defaults: {
      llm: { provider: "openai", model: "gpt-4o-mini" },
      embedding: { provider: "sentence-transformers", model: "BAAI/bge-m3" },
      reranker: { provider: "heuristic", model: null },
    },
    secret_encryption_enabled: true,
    ...overrides,
  };
}

function buttonByText(scope: ParentNode, text: string): HTMLButtonElement | undefined {
  return [...scope.querySelectorAll("button")].find((btn) => btn.textContent?.trim() === text);
}

function rowOf(scope: ParentNode, name: string): HTMLLIElement {
  const row = [...scope.querySelectorAll("li")].find((li) => li.querySelector("p")?.textContent === name);
  if (!row) throw new Error(`Không thấy dòng ${name}`);
  return row;
}

function typeInto(input: HTMLInputElement, value: string) {
  const setter = Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, "value")!.set!;
  setter.call(input, value);
  input.dispatchEvent(new Event("input", { bubbles: true }));
}

function inputByLabel(scope: ParentNode, label: string): HTMLInputElement {
  const target = [...scope.querySelectorAll("label")].find((el) => el.textContent?.trim().startsWith(label));
  const input = target?.htmlFor ? (scope.querySelector(`[id="${target.htmlFor}"]`) as HTMLInputElement | null) : null;
  if (!input) throw new Error(`Không thấy ô ${label}`);
  return input;
}

const dialog = () => vi.waitFor(() => document.body.querySelector<HTMLElement>('[role="dialog"], [role="alertdialog"]')!);

describe("ModelsTab", () => {
  let container: HTMLDivElement;
  let root: Root;

  beforeEach(() => {
    vi.clearAllMocks();
    container = document.createElement("div");
    document.body.appendChild(container);
    root = createRoot(container);
  });

  afterEach(() => {
    act(() => root.unmount());
    container.remove();
  });

  async function renderTab(registry: ModelRegistry) {
    mockModels.registry.mockResolvedValue(registry);
    await act(async () => {
      root.render(<ModelsTab />);
    });
    await vi.waitFor(() => expect(container.textContent).toContain("Mô hình đang chạy"));
  }

  it("hiện hồ sơ theo loại, trạng thái đang dùng, banner khởi động lại và nhóm rỗng", async () => {
    await renderTab(
      makeRegistry({
        active: { llm: "llm-qwen", embedding: "emb-gemini", reranker: null },
        embedding_runtime: { ...makeRegistry().embedding_runtime!, restart_required: true },
      })
    );

    expect(container.textContent).toContain("Cần khởi động lại backend.");
    expect(rowOf(container, "Gemini Embedding").textContent).toContain("Đã chọn · chờ khởi động lại");
    expect(rowOf(container, "Gemini Embedding").textContent).toContain("Khác số chiều đang chạy");
    expect(rowOf(container, "Qwen3 Embedding").textContent).toContain("Đang chạy");
    expect(rowOf(container, "Qwen3 8B").textContent).toContain("Đang dùng");
    expect(rowOf(container, "GPT-4o mini").textContent).toContain("Có khoá");
    expect(container.textContent).toContain("Chưa có hồ sơ Reranker");
    // Logo theo nhà cung cấp; máy chủ tương thích OpenAI dùng icon chung, không có ảnh hãng.
    expect(rowOf(container, "GPT-4o mini").querySelector('[data-provider-logo="openai"] img')).not.toBeNull();
    expect(rowOf(container, "Gemini Embedding").querySelector('[data-provider-logo="gemini"] img')).not.toBeNull();
    const genericLogo = rowOf(container, "Qwen3 8B").querySelector('[data-provider-logo="openai_compatible"]');
    expect(genericLogo?.querySelector("img")).toBeNull();
    expect(genericLogo?.querySelector("svg")).not.toBeNull();
    const lockedDelete = container.querySelector<HTMLButtonElement>('[aria-label="Không xóa được Qwen3 8B: hồ sơ đang dùng"]');
    expect(lockedDelete?.disabled).toBe(true);
  });

  it("thẻ đầu tiên tổng quát mô hình đang chạy của cả LLM, Embedding và Reranker", async () => {
    const registry = makeRegistry({
      active: { llm: "llm-gpt", embedding: "emb-gemini", reranker: null },
      embedding_runtime: { ...makeRegistry().embedding_runtime!, restart_required: true },
    });
    await renderTab(registry);

    const runtimeCard = container.querySelector('[aria-labelledby="model-runtime-title"]')!;
    expect(runtimeCard.textContent).toContain("Mô hình đang chạy");
    // LLM: hồ sơ đang chọn áp ngay, không cần khởi động lại.
    const llmRow = runtimeCard.querySelector('[data-model-runtime="llm"]')!;
    expect(llmRow.textContent).toContain("LLM · OpenAI");
    expect(llmRow.textContent).toContain("gpt-4o-mini");
    expect(llmRow.textContent).toContain("Hồ sơ “GPT-4o mini”");
    expect(llmRow.textContent).not.toContain("Chờ khởi động lại");
    // Embedding: hiện mô hình đã nạp, không hiện hồ sơ vừa chọn, và báo chờ khởi động lại.
    const embeddingRow = runtimeCard.querySelector('[data-model-runtime="embedding"]')!;
    expect(embeddingRow.textContent).toContain("qwen3-embedding:0.6b");
    expect(embeddingRow.textContent).not.toContain("gemini-embedding-001");
    expect(embeddingRow.textContent).toContain("Chờ khởi động lại");
    // Reranker: chưa có hồ sơ thì chạy heuristic mặc định.
    const rerankerRow = runtimeCard.querySelector('[data-model-runtime="reranker"]')!;
    expect(rerankerRow.textContent).toContain("Reranker · Heuristic");
    expect(rerankerRow.textContent).toContain("Mặc định");
    // Chỉ một thẻ tổng quan, không còn thẻ riêng cho embedding.
    expect(container.querySelectorAll('[aria-labelledby="model-runtime-title"]').length).toBe(1);
  });

  it("kích hoạt embedding khác số chiều phải qua hộp thoại cảnh báo", async () => {
    await renderTab(makeRegistry());
    mockModels.activate.mockResolvedValue(
      makeRegistry({
        active: { llm: "llm-qwen", embedding: "emb-gemini", reranker: null },
        embedding_runtime: { ...makeRegistry().embedding_runtime!, restart_required: true },
      })
    );

    await act(async () => {
      buttonByText(rowOf(container, "Gemini Embedding"), "Dùng hồ sơ này")!.click();
    });
    const warning = await dialog();
    expect(warning.textContent).toContain("768 chiều, khác 1024 chiều");
    expect(mockModels.activate).not.toHaveBeenCalled();

    await act(async () => {
      buttonByText(warning, "Vẫn dùng hồ sơ này")!.click();
    });
    await vi.waitFor(() => expect(mockModels.activate).toHaveBeenCalledWith("embedding", "emb-gemini"));
    await vi.waitFor(() => expect(container.textContent).toContain("Cần khởi động lại backend."));
    expect(mockNotify.success).toHaveBeenCalledWith(
      "Đã chuyển Embedding sang “Gemini Embedding”",
      "Khởi động lại backend để áp dụng, rồi nhúng lại toàn kho."
    );
  });

  it("số chiều so với hồ sơ đang nạp, không so với cỡ kho vector (R-04)", async () => {
    // Đang chạy hồ sơ 768 chiều trong kho 1024 chiều: backend đệm 0, không phải lệch.
    const registry = makeRegistry({
      active: { llm: "llm-qwen", embedding: "emb-gemini", reranker: null },
      embedding_runtime: { ...makeRegistry().embedding_runtime!, provider: "gemini", model: "gemini-embedding-001", profile_id: "emb-gemini" },
    });
    registry.profiles.push({ id: "emb-big", kind: "embedding", name: "OpenAI Large", provider: "openai", model: "text-embedding-3-large", dimension: 3072, has_api_key: true });
    await renderTab(registry);

    expect(rowOf(container, "Gemini Embedding").textContent).not.toContain("Khác số chiều đang chạy");
    expect(rowOf(container, "Qwen3 Embedding").textContent).toContain("Khác số chiều đang chạy");
    expect(rowOf(container, "OpenAI Large").textContent).toContain("Vượt cỡ kho 1024 chiều");
    expect(rowOf(container, "OpenAI Large").textContent).not.toContain("Khác số chiều đang chạy");
    const runtimeCard = container.querySelector('[aria-labelledby="model-runtime-title"]')!;
    const embeddingRow = runtimeCard.querySelector('[data-model-runtime="embedding"]')!;
    expect(embeddingRow.textContent).toContain("768 chiều");
    expect(embeddingRow.textContent).toContain("kho 1024 chiều");

    // Vượt cỡ kho: không hỏi "nhúng lại", để backend từ chối và hiện lỗi.
    mockModels.activate.mockRejectedValue(new ApiError({ status: 422, detail: "'OpenAI Large' có 3072 chiều, nhiều hơn VECTOR_DIM=1024." }));
    await act(async () => {
      buttonByText(rowOf(container, "OpenAI Large"), "Dùng hồ sơ này")!.click();
    });
    await vi.waitFor(() => expect(mockModels.activate).toHaveBeenCalledWith("embedding", "emb-big"));
    expect(document.body.querySelector('[role="alertdialog"]')).toBeNull();
    await vi.waitFor(() => expect(mockNotify.error).toHaveBeenCalledWith("Không đổi được mô hình", expect.stringContaining("VECTOR_DIM=1024")));
  });

  it("embedder nạp từ .env: không bịa số chiều, kích hoạt không qua hộp thoại", async () => {
    await renderTab(
      makeRegistry({
        active: { llm: "llm-qwen", embedding: null, reranker: null },
        embedding_runtime: { ...makeRegistry().embedding_runtime!, provider: "sentence-transformers", model: "BAAI/bge-m3", profile_id: null },
      })
    );
    mockModels.activate.mockResolvedValue(makeRegistry());

    expect(container.textContent).not.toContain("Khác số chiều đang chạy");
    const embeddingRow = container.querySelector('[data-model-runtime="embedding"]')!;
    expect(embeddingRow.textContent).toContain("không rõ số chiều mô hình");
    expect(embeddingRow.textContent).toContain("Tệp .env");
    await act(async () => {
      buttonByText(rowOf(container, "Gemini Embedding"), "Dùng hồ sơ này")!.click();
    });
    await vi.waitFor(() => expect(mockModels.activate).toHaveBeenCalledWith("embedding", "emb-gemini"));
    expect(document.body.querySelector('[role="alertdialog"]')).toBeNull();
  });

  it("kích hoạt LLM gọi activate ngay, không có dòng mặc định .env", async () => {
    await renderTab(makeRegistry());
    mockModels.activate.mockResolvedValue(makeRegistry({ active: { llm: "llm-gpt", embedding: "emb-qwen", reranker: null } }));

    const llmCard = container.querySelector('[aria-labelledby="models-llm-title"]')!;
    expect(llmCard.textContent).not.toContain("Mặc định .env");
    expect(buttonByText(llmCard, "Dùng mặc định")).toBeUndefined();
    await act(async () => {
      buttonByText(rowOf(llmCard, "GPT-4o mini"), "Dùng hồ sơ này")!.click();
    });
    await vi.waitFor(() => expect(mockModels.activate).toHaveBeenCalledWith("llm", "llm-gpt"));
    await vi.waitFor(() => expect(rowOf(container, "GPT-4o mini").textContent).toContain("Đang dùng"));
  });

  it("xóa hồ sơ bị backend từ chối (409) thì hiện lỗi trong hộp thoại và giữ hộp thoại", async () => {
    await renderTab(makeRegistry());
    mockModels.remove.mockRejectedValue(
      new ApiError({ status: 409, detail: "'GPT-4o mini' đang được dùng. Chọn mô hình khác trước khi xoá." })
    );

    await act(async () => {
      container.querySelector<HTMLButtonElement>('[aria-label="Xóa GPT-4o mini"]')!.click();
    });
    const confirm = await dialog();
    expect(confirm.textContent).toContain("Xóa luôn API key đã lưu của hồ sơ.");
    await act(async () => {
      buttonByText(confirm, "Xóa hồ sơ")!.click();
    });

    await vi.waitFor(() => expect(confirm.textContent).toContain("đang được dùng. Chọn mô hình khác trước khi xoá."));
    expect(mockModels.remove).toHaveBeenCalledWith("llm-gpt");
    expect(document.body.contains(confirm)).toBe(true);
  });

  it("sửa hồ sơ: kiểm tra kết nối dùng khoá đã lưu, lưu mà để trống khoá thì không gửi api_key", async () => {
    await renderTab(makeRegistry());
    mockModels.test.mockResolvedValue({ success: true, message: "Nhận về vector 768 chiều.", latency_ms: 412 });
    mockModels.update.mockResolvedValue(makeRegistry());

    await act(async () => {
      container.querySelector<HTMLButtonElement>('[aria-label="Sửa Gemini Embedding"]')!.click();
    });
    const editor = await dialog();
    expect(inputByLabel(editor, "API key").placeholder).toBe("•••• đã lưu trên máy chủ");
    expect(editor.textContent).toContain("Mô hình đang chạy tạo 1024 chiều: kích hoạt hồ sơ này cần nhúng lại toàn kho.");
    expect(editor.textContent).toContain("Ô khoá trống nên dùng khoá đã lưu.");

    await act(async () => {
      buttonByText(editor, "Kiểm tra kết nối")!.click();
    });
    await vi.waitFor(() => expect(editor.textContent).toContain("Kết nối được · 412 ms"));
    expect(mockModels.test).toHaveBeenCalledWith(
      "embedding",
      { provider: "gemini", model: "gemini-embedding-001", dimension: 768, profile_id: "emb-gemini" },
      expect.any(AbortSignal)
    );

    await act(async () => {
      typeInto(inputByLabel(editor, "Tên hiển thị"), "Gemini mới");
    });
    await act(async () => {
      buttonByText(editor, "Lưu thay đổi")!.click();
    });
    await vi.waitFor(() =>
      expect(mockModels.update).toHaveBeenCalledWith("emb-gemini", {
        name: "Gemini mới",
        provider: "gemini",
        model: "gemini-embedding-001",
        dimension: 768,
      })
    );
  });

  it("gợi ý khoá đã lưu chỉ hiện khi thật sự gửi profile_id; nhà cung cấp cục bộ không có nút kiểm tra", async () => {
    await renderTab(makeRegistry());

    await act(async () => {
      container.querySelector<HTMLButtonElement>('[aria-label="Sửa Gemini Embedding"]')!.click();
    });
    const editor = await dialog();
    expect(editor.textContent).toContain("Ô khoá trống nên dùng khoá đã lưu.");
    const clearKey = [...editor.querySelectorAll<HTMLInputElement>('input[type="checkbox"]')][0];
    await act(async () => {
      clearKey.click();
    });
    expect(editor.textContent).not.toContain("Ô khoá trống nên dùng khoá đã lưu.");

    const providerSelect = editor.querySelector<HTMLButtonElement>('button[aria-label="Nhà cung cấp"]')!;
    await choose(providerSelect, "Sentence-Transformers");
    expect(buttonByText(editor, "Kiểm tra kết nối")).toBeUndefined();
    expect(editor.textContent).toContain("không kiểm tra kết nối qua API được");
  });

  it("chọn Ollama (cục bộ): tự tải danh sách mô hình, không có ô Base URL/API key", async () => {
    await renderTab(makeRegistry());
    mockModels.listProviderModels.mockResolvedValue({ success: true, models: ["llama3.2:3b", "qwen3:8b"] });
    mockModels.create.mockResolvedValue(makeRegistry());

    const llmCard = container.querySelector('[aria-labelledby="models-llm-title"]')!;
    await act(async () => {
      buttonByText(llmCard, "Thêm hồ sơ")!.click();
    });
    const editor = await dialog();
    expect(mockModels.listProviderModels).not.toHaveBeenCalled();
    const providerSelect = editor.querySelector<HTMLButtonElement>('button[aria-label="Nhà cung cấp"]')!;
    await choose(providerSelect, "Ollama");

    expect(mockModels.listProviderModels).toHaveBeenCalledTimes(1);
    expect(mockModels.listProviderModels.mock.calls[0][0]).toEqual({
      kind: "llm",
      provider: "ollama",
      base_url: undefined,
      api_key: undefined,
      profile_id: undefined,
    });
    expect(() => inputByLabel(editor, "Base URL")).toThrow();
    expect(() => inputByLabel(editor, "API key")).toThrow();
    expect(buttonByText(editor, "Kiểm tra kết nối")).toBeDefined();
    await vi.waitFor(() => expect(buttonByText(editor, "qwen3:8b")).toBeDefined());
    expect(buttonByText(editor, "Tải lại")).toBeDefined();

    await act(async () => {
      typeInto(inputByLabel(editor, "Tên hiển thị"), "Qwen3 · Ollama");
      buttonByText(editor, "qwen3:8b")!.click();
    });
    await act(async () => {
      buttonByText(editor, "Thêm hồ sơ")!.click();
    });
    expect(mockModels.create).toHaveBeenCalledWith("llm", { name: "Qwen3 · Ollama", provider: "ollama", model: "qwen3:8b" });
  });

  it("mở sửa hồ sơ Ollama thì tải sẵn danh sách mô hình", async () => {
    const registry = makeRegistry();
    registry.profiles.push({ id: "emb-ollama", kind: "embedding", name: "Ollama Embedding", provider: "ollama", model: "bge-m3", dimension: 1024, has_api_key: false });
    await renderTab(registry);
    mockModels.listProviderModels.mockResolvedValue({ success: true, models: ["bge-m3", "qwen3-embedding:0.6b"] });

    await act(async () => {
      container.querySelector<HTMLButtonElement>('[aria-label="Sửa Ollama Embedding"]')!.click();
    });
    const editor = await dialog();
    await vi.waitFor(() => expect(buttonByText(editor, "qwen3-embedding:0.6b")).toBeDefined());
    expect(mockModels.listProviderModels.mock.calls[0][0]).toMatchObject({ kind: "embedding", provider: "ollama" });
    expect(buttonByText(editor, "bge-m3")!.getAttribute("aria-pressed")).toBe("true");
  });

  it("lỗi lưu (422) hiện trong hộp thoại và giữ dữ liệu đã nhập", async () => {
    await renderTab(makeRegistry());
    mockModels.create.mockRejectedValue(new ApiError({ status: 422, detail: "Nhập Base URL." }));

    const llmCard = container.querySelector('[aria-labelledby="models-llm-title"]')!;
    await act(async () => {
      buttonByText(llmCard, "Thêm hồ sơ")!.click();
    });
    const editor = await dialog();
    await act(async () => {
      typeInto(inputByLabel(editor, "Tên hiển thị"), "GPT mới");
      typeInto(inputByLabel(editor, "Mô hình"), "gpt-4.1-mini");
    });
    await act(async () => {
      buttonByText(editor, "Thêm hồ sơ")!.click();
    });

    await vi.waitFor(() => expect(editor.textContent).toContain("Nhập Base URL."));
    expect(mockModels.create).toHaveBeenCalledWith("llm", { name: "GPT mới", provider: "openai", base_url: null, model: "gpt-4.1-mini" });
    expect(inputByLabel(editor, "Tên hiển thị").value).toBe("GPT mới");
  });

  it("máy chủ chưa bật mã hoá: nhập khoá thì cảnh báo và chặn lưu", async () => {
    await renderTab(makeRegistry({ secret_encryption_enabled: false }));

    const llmCard = container.querySelector('[aria-labelledby="models-llm-title"]')!;
    await act(async () => {
      buttonByText(llmCard, "Thêm hồ sơ")!.click();
    });
    const editor = await dialog();
    expect(editor.querySelector('[data-provider-logo="openai"]')).not.toBeNull();
    const providerSelect = editor.querySelector<HTMLButtonElement>('button[aria-label="Nhà cung cấp"]')!;
    await choose(providerSelect, "Google Gemini");
    expect(editor.querySelector('[data-provider-logo="gemini"]')).not.toBeNull();
    expect(buttonByText(editor, "Thêm hồ sơ")!.disabled).toBe(false);
    await act(async () => {
      typeInto(inputByLabel(editor, "API key"), "sk-thu");
    });

    expect(editor.textContent).toContain("CONFIG_ENCRYPTION_KEY");
    expect(buttonByText(editor, "Thêm hồ sơ")!.disabled).toBe(true);
  });

  function queryCard(name = "Mô hình xử lý truy vấn"): HTMLElement {
    const title = [...container.querySelectorAll("[id]")].find((el) => el.textContent?.trim() === name);
    if (!title) throw new Error(`Không thấy thẻ ${name}`);
    return container.querySelector<HTMLElement>(`[aria-labelledby="${title.id}"]`)!;
  }

  async function openSelect(trigger: HTMLElement): Promise<HTMLElement[]> {
    await act(async () => {
      trigger.focus();
      trigger.dispatchEvent(new KeyboardEvent("keydown", { key: "ArrowDown", bubbles: true }));
    });
    return [...document.body.querySelectorAll<HTMLElement>('[role="option"]')];
  }

  async function choose(trigger: HTMLElement, label: string) {
    const options = await openSelect(trigger);
    const item = options.find((el) => el.textContent?.includes(label));
    if (!item) throw new Error(`Không thấy lựa chọn "${label}"`);
    await act(async () => {
      item.click();
    });
  }

  it("thẻ xử lý truy vấn: mặc định dùng mô hình trả lời, chọn hồ sơ thì lưu ngay và khoá nút xóa", async () => {
    await renderTab(makeRegistry({ query_llm: { profile_id: null, reasoning_effort: "none" } }));
    const card = queryCard();
    const profileSelect = card.querySelector<HTMLButtonElement>('button[aria-label="Hồ sơ LLM"]')!;
    const effortSelect = card.querySelector<HTMLButtonElement>('button[aria-label="Mức suy luận"]')!;
    expect(profileSelect.textContent).toContain("Dùng mô hình trả lời (qwen3:8b)");
    const profileOptions = (await openSelect(profileSelect)).map((el) => el.textContent?.trim());
    expect(profileOptions).toEqual([
      "Dùng mô hình trả lời (qwen3:8b)",
      "Qwen3 8B · qwen3:8b",
      "GPT-4o mini · gpt-4o-mini",
    ]);
    await act(async () => {
      profileSelect.dispatchEvent(new KeyboardEvent("keydown", { key: "Escape", bubbles: true }));
    });
    expect(effortSelect.textContent).toContain("Tắt suy luận (khuyến nghị)");
    expect(rowOf(container, "GPT-4o mini").textContent).not.toContain("Xử lý truy vấn");

    mockModels.setQueryLlm.mockResolvedValue(makeRegistry({ query_llm: { profile_id: "llm-gpt", reasoning_effort: "none" } }));
    await choose(profileSelect, "GPT-4o mini");

    expect(mockModels.setQueryLlm).toHaveBeenCalledWith("llm-gpt", "none");
    await vi.waitFor(() => expect(rowOf(container, "GPT-4o mini").textContent).toContain("Xử lý truy vấn"));
    expect(mockNotify.success).toHaveBeenCalledWith("Đã cập nhật mô hình xử lý truy vấn");
    const lockedDelete = container.querySelector<HTMLButtonElement>('[aria-label="Không xóa được GPT-4o mini: hồ sơ đang dùng"]');
    expect(lockedDelete?.disabled).toBe(true);
  });

  it("thẻ xử lý truy vấn: đổi mức suy luận giữ hồ sơ; lỗi lưu thì báo và giữ lựa chọn cũ", async () => {
    await renderTab(makeRegistry({ query_llm: { profile_id: "llm-gpt", reasoning_effort: "none" } }));
    const effortSelect = () => queryCard().querySelector<HTMLButtonElement>('button[aria-label="Mức suy luận"]')!;

    mockModels.setQueryLlm.mockResolvedValue(makeRegistry({ query_llm: { profile_id: "llm-gpt", reasoning_effort: null } }));
    await choose(effortSelect(), "Để mô hình tự quyết");
    expect(mockModels.setQueryLlm).toHaveBeenCalledWith("llm-gpt", null);
    await vi.waitFor(() => expect(effortSelect().textContent).toContain("Để mô hình tự quyết"));

    mockModels.setQueryLlm.mockRejectedValue(new ApiError({ status: 422, detail: "Mức suy luận không hợp lệ." }));
    await choose(effortSelect(), "Thấp");
    await vi.waitFor(() =>
      expect(mockNotify.error).toHaveBeenCalledWith("Không đổi được mô hình xử lý truy vấn", "Mức suy luận không hợp lệ.")
    );
    expect(effortSelect().textContent).toContain("Để mô hình tự quyết");
  });

  it("thẻ trích quan hệ quy chế: chưa chọn thì nói rõ, chọn thì lưu ngay và khoá nút xóa, bỏ chọn được", async () => {
    await renderTab(makeRegistry());
    const select = () =>
      queryCard("Mô hình trích quan hệ quy chế").querySelector<HTMLButtonElement>('button[aria-label="Hồ sơ LLM"]')!;
    expect(select().textContent).toContain("Chưa chọn (không trích)");

    mockModels.setGraphLlm.mockResolvedValue(makeRegistry({ graph_llm: { profile_id: "llm-gpt" } }));
    await choose(select(), "GPT-4o mini");
    expect(mockModels.setGraphLlm).toHaveBeenCalledWith("llm-gpt");
    await vi.waitFor(() => expect(rowOf(container, "GPT-4o mini").textContent).toContain("Trích quan hệ"));
    expect(
      container.querySelector<HTMLButtonElement>('[aria-label="Không xóa được GPT-4o mini: hồ sơ đang dùng"]')?.disabled
    ).toBe(true);

    mockModels.setGraphLlm.mockRejectedValue(new ApiError({ status: 422, detail: "Không lưu được." }));
    await choose(select(), "Chưa chọn");
    expect(mockModels.setGraphLlm).toHaveBeenLastCalledWith(null);
    await vi.waitFor(() =>
      expect(mockNotify.error).toHaveBeenCalledWith("Không đổi được mô hình trích quan hệ quy chế", "Không lưu được.")
    );
    expect(select().textContent).toContain("GPT-4o mini");
  });
});

describe("ConfigPage — tab", () => {
  let container: HTMLDivElement;
  let root: Root;

  beforeEach(() => {
    vi.clearAllMocks();
    window.history.replaceState(null, "", "/admin/config");
    mockExperiment.get.mockResolvedValue({
      experiment: {
        normalization_enabled: true,
        follow_up_rewrite_enabled: true,
        query_correction_enabled: false,
        query_rewrite_use_llm: false,
        multi_query_enabled: true,
        multi_query_use_llm: false,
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
    });
    mockModels.registry.mockResolvedValue(makeRegistry());
    container = document.createElement("div");
    document.body.appendChild(container);
    root = createRoot(container);
  });

  afterEach(() => {
    act(() => root.unmount());
    container.remove();
  });

  it("tab Chatbot chỉ hiển thị mô hình đang dùng; bấm tab Mô hình đổi URL", async () => {
    await act(async () => {
      root.render(<ConfigPage tab="experiment" />);
    });
    await vi.waitFor(() => expect(container.textContent).toContain("Mô hình đang dùng"));
    expect(container.textContent).toContain("Qwen3 8B");
    expect(container.querySelector('[aria-current="page"]')?.textContent).toBe("Chatbot");

    const modelsLink = [...container.querySelectorAll("a")].find((a) => a.textContent === "Mô hình")!;
    await act(async () => {
      modelsLink.click();
    });
    expect(window.location.pathname).toBe("/admin/config/models");
  });

  it("sang tab Mô hình rồi quay lại vẫn giữ cờ chưa lưu (R-05)", async () => {
    await act(async () => {
      root.render(<ConfigPage tab="experiment" />);
    });
    const flag = await vi.waitFor(() => container.querySelector<HTMLButtonElement>('[aria-label="Xử lý câu không dấu, viết tắt"]')!);
    await vi.waitFor(() => expect(flag.getAttribute("aria-checked")).toBe("true"));
    await act(async () => {
      flag.click();
    });
    expect(container.textContent).toContain("1 thay đổi chưa lưu");

    await act(async () => {
      root.render(<ConfigPage tab="models" />);
    });
    await vi.waitFor(() => expect(container.textContent).toContain("Mô hình đang chạy"));
    expect(container.querySelector('[aria-label="Thay đổi chưa lưu"]')?.closest("[hidden]")).not.toBeNull();

    await act(async () => {
      root.render(<ConfigPage tab="experiment" />);
    });
    expect(container.textContent).toContain("1 thay đổi chưa lưu");
    expect(mockExperiment.get).toHaveBeenCalledTimes(1);
    expect(mockModels.registry).toHaveBeenCalledTimes(3);
  });
});
