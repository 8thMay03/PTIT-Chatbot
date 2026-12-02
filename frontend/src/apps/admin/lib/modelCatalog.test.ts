import { describe, expect, it } from "vitest";
import type { ModelProfile, ModelRegistry } from "@/api/types";
import {
  PROVIDERS,
  buildProfilePayload,
  buildTestPayload,
  canTestConnection,
  embeddingDimIssue,
  initialForm,
  keyStatus,
  providerFields,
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
    expect(PROVIDERS.llm.map((p) => p.id)).toEqual(["openai", "gemini", "azure", "openai_compatible"]);
    expect(PROVIDERS.embedding.map((p) => p.id)).toEqual([
      "openai",
      "sentence-transformers",
      "voyage",
      "cohere",
      "gemini",
      "jina",
      "openai_compatible",
    ]);
    expect(PROVIDERS.reranker.map((p) => p.id)).toEqual(["cross-encoder", "rerank_api", "cohere", "jina", "voyage", "pinecone", "tei"]);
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
  });
});
