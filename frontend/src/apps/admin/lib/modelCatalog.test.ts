import { describe, expect, it } from "vitest";
import type { ModelProfile, ModelRegistry } from "@/api/types";
import {
  PROVIDERS,
  autoListsModels,
  buildProfilePayload,
  buildTestPayload,
  canTestConnection,
  embeddingDimIssue,
  initialForm,
  keyStatus,
  providerFields,
  runningModel,
  runningProviderLabel,
  switchProvider,
} from "./modelCatalog";

const geminiEmbedding: ModelProfile = {
  id: "emb-gemini",
  kind: "embedding",
  name: "Gemini Embedding",
  provider: "gemini",
  model: "gemini-embedding-001",
  dimension: 768,
  has_api_key: true,
};

describe("modelCatalog", () => {
  it("bảng nhà cung cấp khớp backend: đủ cặp và trường bắt buộc", () => {
    expect(PROVIDERS.llm.map((p) => p.id)).toEqual(["openai", "gemini", "azure", "openai_compatible", "ollama"]);
    expect(PROVIDERS.embedding.map((p) => p.id)).toEqual([
      "openai",
      "sentence-transformers",
      "voyage",
      "cohere",
      "gemini",
      "jina",
      "openai_compatible",
      "ollama",
    ]);
    expect(PROVIDERS.reranker.map((p) => p.id)).toEqual(["cross-encoder", "rerank_api", "cohere", "jina", "voyage", "pinecone", "tei", "qwen"]);
    expect(providerFields("llm", "azure")).toEqual([
      { field: "endpoint", required: true },
      { field: "deployment_name", required: true },
      { field: "api_version", required: true },
    ]);
    expect(providerFields("llm", "openai")).toEqual([
      { field: "base_url", required: false },
      { field: "model", required: true },
    ]);
  });

  it("sửa hồ sơ mà để trống khoá thì không gửi api_key (giữ khoá cũ)", () => {
    const payload = buildProfilePayload("embedding", initialForm("embedding", geminiEmbedding), true);
    expect(payload).toEqual({ name: "Gemini Embedding", provider: "gemini", model: "gemini-embedding-001", dimension: 768 });
    expect(payload).not.toHaveProperty("api_key");
    expect(payload).not.toHaveProperty("clear_api_key");
  });

  it("nhập khoá mới thì gửi api_key; tick xóa khoá thì gửi clear_api_key và bỏ khoá", () => {
    const form = { ...initialForm("embedding", geminiEmbedding), apiKey: "  sk-moi  " };
    expect(buildProfilePayload("embedding", form, true).api_key).toBe("sk-moi");
    const cleared = buildProfilePayload("embedding", { ...form, clearKey: true }, true);
    expect(cleared.clear_api_key).toBe(true);
    expect(cleared).not.toHaveProperty("api_key");
  });

  it("đổi nhà cung cấp bỏ giá trị trường không còn dùng và không gửi trường thừa", () => {
    const azure = { ...initialForm("llm", null), provider: "azure", endpoint: "https://x.openai.azure.com", deployment_name: "gpt", api_version: "2024-10-21" };
    const switched = switchProvider("llm", azure, "openai_compatible");
    expect(switched.endpoint).toBe("");
    expect(switched.deployment_name).toBe("");
    const payload = buildProfilePayload("llm", { ...switched, name: "Ollama", base_url: "http://ollama:11434/v1", model: "qwen3:8b" }, false);
    expect(payload).toEqual({ name: "Ollama", provider: "openai_compatible", base_url: "http://ollama:11434/v1", model: "qwen3:8b" });
  });

  it("kiểm tra kết nối: không nhập khoá thì gửi profile_id, nhập khoá hoặc xóa khoá thì không", () => {
    const form = initialForm("embedding", geminiEmbedding);
    expect(buildTestPayload("embedding", form, geminiEmbedding.id)).toEqual({
      provider: "gemini",
      model: "gemini-embedding-001",
      dimension: 768,
      profile_id: "emb-gemini",
    });
    expect(buildTestPayload("embedding", { ...form, apiKey: "sk-thu" }, geminiEmbedding.id)).toEqual({
      provider: "gemini",
      model: "gemini-embedding-001",
      dimension: 768,
      api_key: "sk-thu",
    });
    expect(buildTestPayload("embedding", { ...form, clearKey: true }, geminiEmbedding.id)).not.toHaveProperty("profile_id");
    expect(buildTestPayload("embedding", form, null)).not.toHaveProperty("profile_id");
  });

  it("nhãn khoá theo loại và nhà cung cấp", () => {
    expect(keyStatus(geminiEmbedding)).toEqual({ label: "Có khoá", tone: "neutral" });
    expect(keyStatus({ ...geminiEmbedding, has_api_key: false })).toEqual({ label: "Chưa có khoá", tone: "warning" });
    expect(keyStatus({ ...geminiEmbedding, provider: "sentence-transformers", has_api_key: false }).label).toBe("Chạy cục bộ");
    expect(keyStatus({ id: "l", kind: "llm", name: "GPT", provider: "openai", model: "gpt-4o-mini", has_api_key: false }).label).toBe("Dùng khoá .env");
    expect(keyStatus({ id: "o", kind: "llm", name: "Ollama", provider: "openai_compatible", model: "qwen3:8b" }).label).toBe("Không dùng khoá");
  });
});

describe("Ollama cục bộ", () => {
  it("không có ô Base URL/khoá, vẫn kiểm tra kết nối và tự lấy danh sách mô hình", () => {
    expect(providerFields("llm", "ollama")).toEqual([{ field: "model", required: true }]);
    expect(providerFields("embedding", "ollama")).toEqual([
      { field: "model", required: true },
      { field: "dimension", required: true },
    ]);
    expect(canTestConnection("llm", "ollama")).toBe(true);
    expect(canTestConnection("embedding", "ollama")).toBe(true);
    expect(canTestConnection("embedding", "sentence-transformers")).toBe(false);
    expect(autoListsModels("llm", "ollama")).toBe(true);
    expect(autoListsModels("llm", "openai_compatible")).toBe(false);
  });

  it("đổi sang Ollama bỏ Base URL và khoá; payload chỉ có tên mô hình", () => {
    const compatible = { ...initialForm("llm", null), provider: "openai_compatible", base_url: "http://ollama:11434/v1", apiKey: "sk-x" };
    const switched = switchProvider("llm", compatible, "ollama");
    expect(switched.base_url).toBe("");
    expect(switched.apiKey).toBe("");
    const form = { ...switched, name: "Qwen3 · Ollama", model: "qwen3:8b" };
    expect(buildProfilePayload("llm", form, false)).toEqual({ name: "Qwen3 · Ollama", provider: "ollama", model: "qwen3:8b" });
    expect(buildTestPayload("llm", form, null)).toEqual({ provider: "ollama", model: "qwen3:8b" });
    expect(keyStatus({ id: "o", kind: "llm", name: "Ollama", provider: "ollama", model: "qwen3:8b" }).label).toBe("Chạy cục bộ");
  });
});

describe("số chiều embedding", () => {
  const registry = (profileId: string | null): ModelRegistry => ({
    profiles: [geminiEmbedding],
    active: { llm: null, embedding: profileId, reranker: null },
    embedding_runtime: {
      provider: "gemini",
      model: "gemini-embedding-001",
      profile_id: profileId,
      vector_dim: 1024,
      restart_required: false,
      status: "ready",
      load_error: null,
    },
    secret_encryption_enabled: true,
  });

  it("so với hồ sơ đang nạp; vector_dim chỉ là trần của kho", () => {
    expect(embeddingDimIssue(registry("emb-gemini"), 768)).toBeNull();
    expect(embeddingDimIssue(registry("emb-gemini"), 1024)).toEqual({ type: "differs", runningDim: 768 });
    expect(embeddingDimIssue(registry("emb-gemini"), 3072)).toEqual({ type: "over_store", storeDim: 1024 });
  });

  it("nạp từ .env thì không biết số chiều đang chạy, chỉ còn kiểm tra trần kho", () => {
    expect(embeddingDimIssue(registry(null), 512)).toBeNull();
    expect(embeddingDimIssue(registry(null), 1536)).toEqual({ type: "over_store", storeDim: 1024 });
  });

  it("nhà cung cấp chạy cục bộ không kiểm tra kết nối qua API", () => {
    expect(canTestConnection("embedding", "sentence-transformers")).toBe(false);
    expect(canTestConnection("reranker", "cross-encoder")).toBe(false);
    expect(canTestConnection("reranker", "tei")).toBe(true);
    expect(canTestConnection("reranker", "qwen")).toBe(true);
  });
});

describe("mô hình đang chạy", () => {
  const registry = (overrides: Partial<ModelRegistry> = {}): ModelRegistry => ({
    profiles: [
      { id: "llm-gpt", kind: "llm", name: "GPT-4o mini", provider: "openai", model: "gpt-4o-mini", has_api_key: true },
      { id: "llm-azure", kind: "llm", name: "Azure GPT", provider: "azure", model: null, deployment_name: "gpt4o", has_api_key: true },
      geminiEmbedding,
    ],
    active: { llm: "llm-gpt", embedding: "emb-gemini", reranker: null },
    embedding_runtime: {
      provider: "gemini",
      model: "gemini-embedding-001",
      profile_id: "emb-gemini",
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
  });

  it("embedding lấy mô hình đã nạp, không lấy hồ sơ vừa chọn", () => {
    const running = runningModel(
      registry({
        active: { llm: "llm-gpt", embedding: null, reranker: null },
        embedding_runtime: { ...registry().embedding_runtime!, restart_required: true },
      }),
      "embedding"
    );
    expect(running).toEqual({
      provider: "gemini",
      model: "gemini-embedding-001",
      source: "Hồ sơ “Gemini Embedding”",
      pendingRestart: true,
      loadError: null,
    });
  });

  it("embedder của hồ sơ Ollama hiện nhà cung cấp Ollama, không phải client tương thích OpenAI", () => {
    const ollama: ModelProfile = { id: "emb-ollama", kind: "embedding", name: "Qwen3 · Ollama", provider: "ollama", model: "qwen3-embedding:0.6b", dimension: 1024 };
    const base = registry();
    const running = runningModel(
      {
        ...base,
        profiles: [...base.profiles, ollama],
        active: { llm: "llm-gpt", embedding: "emb-ollama", reranker: null },
        embedding_runtime: { ...base.embedding_runtime!, provider: "openai_compatible", model: "qwen3-embedding:0.6b", profile_id: "emb-ollama" },
      },
      "embedding"
    );
    expect(running.provider).toBe("ollama");
    expect(runningProviderLabel("embedding", running.provider)).toBe("Ollama (cục bộ)");
  });

  it("embedder nạp từ .env thì nguồn là tệp .env", () => {
    const running = runningModel(
      registry({
        active: { llm: "llm-gpt", embedding: null, reranker: null },
        embedding_runtime: { ...registry().embedding_runtime!, provider: "sentence-transformers", model: "BAAI/bge-m3", profile_id: null },
      }),
      "embedding"
    );
    expect(running.source).toBe("Tệp .env");
    expect(running.pendingRestart).toBe(false);
  });

  it("LLM dùng hồ sơ đang chọn; Azure không có tên mô hình thì hiện deployment", () => {
    const gpt = runningModel(registry(), "llm");
    expect(gpt).toEqual({ provider: "openai", model: "gpt-4o-mini", source: "Hồ sơ “GPT-4o mini”", pendingRestart: false, loadError: null });
    const azure = runningModel(registry({ active: { llm: "llm-azure", embedding: "emb-gemini", reranker: null } }), "llm");
    expect(azure.model).toBe("gpt4o");
  });

  it("chưa chọn hồ sơ thì reranker là heuristic mặc định, LLM theo .env", () => {
    const reranker = runningModel(registry(), "reranker");
    expect(reranker).toEqual({
      provider: "heuristic",
      model: null,
      source: "Heuristic (mặc định)",
      pendingRestart: false,
      loadError: null,
    });
    expect(runningProviderLabel("reranker", "heuristic")).toBe("Heuristic");
    expect(runningModel(registry({ active: { llm: null, embedding: "emb-gemini", reranker: null } }), "llm").source).toBe("Tệp .env");
  });
});
