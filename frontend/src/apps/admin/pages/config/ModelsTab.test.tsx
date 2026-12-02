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
    await vi.waitFor(() => expect(container.textContent).toContain("Embedding đang chạy"));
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
    expect(editor.textContent).toContain("kích hoạt hồ sơ này cần nhúng lại toàn kho");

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
    const providerSelect = editor.querySelector("select")!;
    await act(async () => {
      providerSelect.value = "gemini";
      providerSelect.dispatchEvent(new Event("change", { bubbles: true }));
    });
    expect(editor.querySelector('[data-provider-logo="gemini"]')).not.toBeNull();
    expect(buttonByText(editor, "Thêm hồ sơ")!.disabled).toBe(false);
    await act(async () => {
      typeInto(inputByLabel(editor, "API key"), "sk-thu");
    });

    expect(editor.textContent).toContain("CONFIG_ENCRYPTION_KEY");
    expect(buttonByText(editor, "Thêm hồ sơ")!.disabled).toBe(true);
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
        retrieval_mode: "hybrid",
        reranker_enabled: true,
        cache_enabled: true,
        chunk_strategy: "legal",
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

  it("tab Thực nghiệm chỉ hiển thị mô hình đang dùng; bấm tab Mô hình đổi URL", async () => {
    await act(async () => {
      root.render(<ConfigPage tab="experiment" />);
    });
    await vi.waitFor(() => expect(container.textContent).toContain("Mô hình đang dùng"));
    expect(container.textContent).toContain("Qwen3 8B");
    expect(container.querySelector('[aria-current="page"]')?.textContent).toBe("Thực nghiệm");

    const modelsLink = [...container.querySelectorAll("a")].find((a) => a.textContent === "Mô hình")!;
    await act(async () => {
      modelsLink.click();
    });
    expect(window.location.pathname).toBe("/admin/config/models");
  });
});
