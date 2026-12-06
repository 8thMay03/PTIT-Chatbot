import type { ConnectionTestPayload, ModelKind, ModelProfile, ModelProfilePayload, ModelRegistry } from "@/api/types";

/**
 * Trường nhập theo (loại, nhà cung cấp), khớp `_PROVIDER_FIELDS`, `_KEYED`, `_KEY_REQUIRED`
 * (backend/app/core/model_profiles.py) và `SUPPORTED` (backend/app/core/provider_models.py).
 * Sửa backend thì sửa bảng này theo.
 */
export type ProfileField = "model" | "base_url" | "endpoint" | "deployment_name" | "api_version" | "dimension";

/** none: chạy cục bộ, không có ô khoá; optional: có thể bỏ trống; required: bắt buộc. */
type KeyMode = "none" | "optional" | "required";

/** Lấy danh sách mô hình: Base URL "required" | "optional" | null (URL cố định của hãng). */
type ListModelsMode = "required" | "optional" | null;

interface ProviderSpec {
  id: string;
  label: string;
  fields: Partial<Record<ProfileField, boolean>>;
  key: KeyMode;
  /** undefined = nhà cung cấp không hỗ trợ lấy danh sách mô hình. */
  listModels?: ListModelsMode;
  /** Gợi ý trong ô nhập, thay gợi ý chung của trường. */
  placeholders?: Partial<Record<ProfileField, string>>;
  /**
   * Máy chủ do backend cấu hình (OLLAMA_BASE_URL): không có ô Base URL/khoá nhưng vẫn gọi qua API,
   * nên kiểm tra kết nối được và tự lấy danh sách mô hình khi chọn.
   */
  serverUrl?: boolean;
}

export const KIND_LABELS: Record<ModelKind, string> = {
  llm: "LLM",
  embedding: "Embedding",
  reranker: "Reranker",
};

export const PROVIDERS: Record<ModelKind, ProviderSpec[]> = {
  llm: [
    { id: "openai", label: "OpenAI", fields: { model: true, base_url: false }, key: "optional", listModels: "optional" },
    { id: "gemini", label: "Google Gemini", fields: { model: true }, key: "optional", listModels: null },
    {
      id: "azure",
      label: "Azure OpenAI",
      fields: { endpoint: true, deployment_name: true, api_version: true },
      key: "optional",
    },
    {
      id: "openai_compatible",
      label: "Tương thích OpenAI (vLLM, LM Studio…)",
      fields: { base_url: true, model: true },
      key: "optional",
      listModels: "required",
    },
    {
      id: "ollama",
      label: "Ollama (cục bộ)",
      fields: { model: true },
      key: "none",
      listModels: null,
      serverUrl: true,
      placeholders: { model: "qwen3:8b" },
    },
  ],
  embedding: [
    { id: "openai", label: "OpenAI", fields: { model: true, dimension: true }, key: "optional", listModels: null },
    {
      id: "sentence-transformers",
      label: "Sentence-Transformers (chạy cục bộ)",
      fields: { model: true, dimension: true },
      key: "none",
    },
    { id: "voyage", label: "Voyage AI", fields: { model: true, dimension: true }, key: "required" },
    { id: "cohere", label: "Cohere", fields: { model: true, dimension: true }, key: "required", listModels: null },
    { id: "gemini", label: "Google Gemini", fields: { model: true, dimension: true }, key: "required", listModels: null },
    { id: "jina", label: "Jina AI", fields: { model: true, dimension: true }, key: "required" },
    {
      id: "openai_compatible",
      label: "Tương thích OpenAI (vLLM, LM Studio…)",
      fields: { base_url: true, model: true, dimension: true },
      key: "optional",
      listModels: "required",
    },
    {
      id: "ollama",
      label: "Ollama (cục bộ)",
      fields: { model: true, dimension: true },
      key: "none",
      listModels: null,
      serverUrl: true,
      placeholders: { model: "qwen3-embedding:0.6b" },
    },
  ],
  reranker: [
    { id: "cross-encoder", label: "Cross-encoder (chạy cục bộ)", fields: { model: true }, key: "none" },
    { id: "rerank_api", label: "Rerank API (tự triển khai)", fields: { base_url: true, model: true }, key: "optional", listModels: "required" },
    { id: "cohere", label: "Cohere", fields: { model: true }, key: "required", listModels: null },
    { id: "jina", label: "Jina AI", fields: { model: true }, key: "required" },
    { id: "voyage", label: "Voyage AI", fields: { model: true }, key: "required" },
    { id: "pinecone", label: "Pinecone", fields: { model: true }, key: "required", listModels: null },
    {
      id: "tei",
      label: "Text Embeddings Inference (TEI)",
      fields: { base_url: true, model: true },
      key: "optional",
      listModels: "required",
    },
    {
      id: "qwen",
      label: "Qwen (DashScope)",
      fields: { base_url: true, model: true },
      key: "required",
      placeholders: { base_url: "https://ap-southeast-1.maas.qwencloudapi.com/api/v1", model: "qwen3-rerank" },
    },
  ],
};

export const FIELD_LABELS: Record<ProfileField, string> = {
  model: "Mô hình",
  base_url: "Base URL",
  endpoint: "Endpoint",
  deployment_name: "Tên deployment",
  api_version: "API version",
  dimension: "Số chiều vector",
};

const FIELD_ORDER: ProfileField[] = ["endpoint", "deployment_name", "api_version", "base_url", "model", "dimension"];

// LLM không có khoá riêng thì dùng khoá `.env` (`_LLM_ENV_KEY_FALLBACK`), trừ tương thích OpenAI.
const LLM_ENV_KEY_FALLBACK = new Set(["openai", "gemini", "azure"]);

export function providerSpec(kind: ModelKind, provider: string): ProviderSpec | undefined {
  return PROVIDERS[kind].find((item) => item.id === provider);
}

export function providerLabel(kind: ModelKind, provider: string): string {
  return providerSpec(kind, provider)?.label ?? provider;
}

/** Các trường của nhà cung cấp, theo thứ tự hiển thị, kèm cờ bắt buộc. */
export function providerFields(kind: ModelKind, provider: string): Array<{ field: ProfileField; required: boolean }> {
  const fields = providerSpec(kind, provider)?.fields ?? {};
  return FIELD_ORDER.filter((field) => field in fields).map((field) => ({ field, required: Boolean(fields[field]) }));
}

export type KeyStatus = { label: string; tone: "neutral" | "warning" };

/** Nhãn khoá trên một dòng hồ sơ. */
export function keyStatus(profile: ModelProfile): KeyStatus {
  if (profile.has_api_key) return { label: "Có khoá", tone: "neutral" };
  const mode = providerSpec(profile.kind, profile.provider)?.key ?? "optional";
  if (mode === "none") return { label: "Chạy cục bộ", tone: "neutral" };
  if (profile.kind === "llm" && LLM_ENV_KEY_FALLBACK.has(profile.provider)) return { label: "Dùng khoá .env", tone: "neutral" };
  if (mode === "required") return { label: "Chưa có khoá", tone: "warning" };
  return { label: "Không dùng khoá", tone: "neutral" };
}

/** Giá trị form hộp thoại hồ sơ; mọi ô là chuỗi để gắn trực tiếp vào input. */
export interface ProfileForm {
  name: string;
  provider: string;
  model: string;
  base_url: string;
  endpoint: string;
  deployment_name: string;
  api_version: string;
  dimension: string;
  apiKey: string;
  clearKey: boolean;
}

export function initialForm(kind: ModelKind, profile: ModelProfile | null): ProfileForm {
  return {
    name: profile?.name ?? "",
    provider: profile?.provider ?? PROVIDERS[kind][0].id,
    model: profile?.model ?? "",
    base_url: profile?.base_url ?? "",
    endpoint: profile?.endpoint ?? "",
    deployment_name: profile?.deployment_name ?? "",
    api_version: profile?.api_version ?? "",
    dimension: profile?.dimension != null ? String(profile.dimension) : "",
    apiKey: "",
    clearKey: false,
  };
}

/** Đổi nhà cung cấp: bỏ giá trị của trường nhà cung cấp mới không dùng. */
export function switchProvider(kind: ModelKind, form: ProfileForm, provider: string): ProfileForm {
  const kept = new Set(providerFields(kind, provider).map(({ field }) => field));
  const next: ProfileForm = { ...form, provider };
  for (const field of FIELD_ORDER) {
    if (!kept.has(field)) next[field] = "";
  }
  if (providerSpec(kind, provider)?.key === "none") next.apiKey = "";
  return next;
}

type FieldValues = Partial<Record<Exclude<ProfileField, "dimension">, string | null>> & { dimension?: number | null };

function fieldValues(kind: ModelKind, form: ProfileForm): FieldValues {
  const values: FieldValues = {};
  for (const { field } of providerFields(kind, form.provider)) {
    const raw = form[field].trim();
    if (field === "dimension") values.dimension = raw === "" ? null : Number(raw);
    else values[field] = raw === "" ? null : raw;
  }
  return values;
}

/** Thân lưu hồ sơ: chỉ trường của nhà cung cấp; khoá trống = giữ khoá cũ. */
export function buildProfilePayload(kind: ModelKind, form: ProfileForm, editing: boolean): ModelProfilePayload {
  const payload: ModelProfilePayload = { name: form.name.trim(), provider: form.provider, ...fieldValues(kind, form) };
  const key = form.apiKey.trim();
  if (editing && form.clearKey) payload.clear_api_key = true;
  else if (key) payload.api_key = key;
  return payload;
}

/** Thân kiểm tra kết nối; sửa hồ sơ mà không nhập khoá mới thì gửi `profile_id` để dùng khoá đã lưu. */
export function buildTestPayload(kind: ModelKind, form: ProfileForm, profileId: string | null): ConnectionTestPayload {
  const payload: ConnectionTestPayload = { provider: form.provider, ...fieldValues(kind, form) };
  const key = form.apiKey.trim();
  if (key) payload.api_key = key;
  else if (profileId && !form.clearKey) payload.profile_id = profileId;
  return payload;
}

/** Mô hình chạy trong backend (key "none", trừ máy chủ do backend cấu hình) không kiểm tra kết nối qua API được: backend trả 422. */
export function canTestConnection(kind: ModelKind, provider: string): boolean {
  const spec = providerSpec(kind, provider);
  return spec?.key !== "none" || Boolean(spec.serverUrl);
}

/** Nhà cung cấp không cần nhập gì để lấy danh sách mô hình: hộp thoại tự tải khi chọn. */
export function autoListsModels(kind: ModelKind, provider: string): boolean {
  return Boolean(providerSpec(kind, provider)?.serverUrl);
}

/**
 * Số chiều mô hình embedding đang nạp, lấy từ hồ sơ `embedding_runtime.profile_id`.
 * Nạp từ `.env` thì registry không có số này. `vector_dim` là cỡ cột kho, không phải số chiều mô hình.
 */
export function runningEmbeddingDim(registry: ModelRegistry): number | null {
  const id = registry.embedding_runtime?.profile_id;
  if (!id) return null;
  return registry.profiles.find((item) => item.id === id)?.dimension ?? null;
}

export type EmbeddingDimIssue = { type: "over_store"; storeDim: number } | { type: "differs"; runningDim: number } | null;

/**
 * over_store: lớn hơn cỡ cột kho, backend từ chối kích hoạt (nhỏ hơn thì được đệm 0).
 * differs: khác số chiều mô hình đang nạp, kích hoạt xong phải nhúng lại toàn kho.
 */
export function embeddingDimIssue(registry: ModelRegistry, dimension: number | null | undefined): EmbeddingDimIssue {
  const runtime = registry.embedding_runtime;
  if (!runtime || dimension == null || !Number.isFinite(dimension)) return null;
  if (dimension > runtime.vector_dim) return { type: "over_store", storeDim: runtime.vector_dim };
  const runningDim = runningEmbeddingDim(registry);
  if (runningDim != null && dimension !== runningDim) return { type: "differs", runningDim };
  return null;
}

/** Hồ sơ đang được chọn cho một loại (chưa chắc là mô hình backend đang nạp). */
function activeProfile(registry: ModelRegistry, kind: ModelKind): ModelProfile | undefined {
  const activeId = registry.active[kind];
  return activeId ? registry.profiles.find((item) => item.id === activeId) : undefined;
}

/** Tên hồ sơ đang dùng cho một loại, hoặc mặc định `.env`. */
export function activeLabel(registry: ModelRegistry, kind: ModelKind): string {
  const profile = activeProfile(registry, kind);
  if (profile) return profile.name;
  if (kind === "reranker") return "Heuristic (mặc định)";
  const env = registry.env_defaults?.[kind];
  return env?.model ? `Mặc định .env · ${env.model}` : "Mặc định .env";
}

/** Mô hình backend đang dùng cho một loại, và nguồn cấu hình của nó. */
export interface RunningModel {
  provider: string;
  model: string | null;
  /** Hồ sơ đã cấu hình mô hình này, hoặc `.env` / heuristic khi không có hồ sơ. */
  source: string;
  /** Embedding: hồ sơ đã chọn khác mô hình đang nạp nên phải khởi động lại backend. */
  pendingRestart: boolean;
  /** Embedding: lý do mô hình đã chọn không nạp được, hoặc embedder đang lỗi. */
  loadError: string | null;
}

/**
 * Mô hình đang chạy của một loại, theo thứ tự: embedder đã nạp (`embedding_runtime`),
 * hồ sơ đang chọn, rồi mặc định `.env` / heuristic. LLM và reranker áp cấu hình hồ sơ
 * ngay khi chọn nên mô hình đang chạy chính là hồ sơ đang chọn.
 */
export function runningModel(registry: ModelRegistry, kind: ModelKind): RunningModel {
  const runtime = kind === "embedding" ? registry.embedding_runtime : undefined;
  if (runtime) {
    // Hiện mô hình đã nạp, không hiện hồ sơ vừa chọn: đó mới là mô hình đang phục vụ.
    const running = runtime.profile_id ? registry.profiles.find((item) => item.id === runtime.profile_id) : undefined;
    return {
      // Hồ sơ Ollama chạy qua client tương thích OpenAI: hiện nhà cung cấp của hồ sơ, không phải client.
      provider: running?.provider ?? runtime.provider,
      model: runtime.model,
      source: running ? `Hồ sơ “${running.name}”` : "Tệp .env",
      pendingRestart: runtime.restart_required,
      loadError: runtime.load_error,
    };
  }
  const profile = activeProfile(registry, kind);
  if (profile) {
    return {
      provider: profile.provider,
      // Azure không có tên mô hình: tên deployment là thứ đang gọi.
      model: profile.model ?? profile.deployment_name ?? null,
      source: `Hồ sơ “${profile.name}”`,
      pendingRestart: false,
      loadError: null,
    };
  }
  const env = registry.env_defaults?.[kind];
  return {
    provider: env?.provider ?? (kind === "reranker" ? "heuristic" : "openai"),
    model: env?.model ?? null,
    source: kind === "reranker" ? "Heuristic (mặc định)" : "Tệp .env",
    pendingRestart: false,
    loadError: null,
  };
}

/** Nhãn nhà cung cấp của mô hình đang chạy; reranker mặc định chạy heuristic, không có hãng. */
export function runningProviderLabel(kind: ModelKind, provider: string): string {
  if (kind === "reranker" && provider === "heuristic") return "Heuristic";
  return providerLabel(kind, provider);
}
