// API của trang quản trị: CN01 (admin), CN07 tài liệu, CN08 phiên bản, CN09 phản hồi, cấu hình mục 2.7.1.
import { api, apiStream } from "@/api/http";
import { parseNdjson } from "@/api/ndjson";
import type {
  AdminSession,
  BulkDeleteResult,
  BulkDownloadKind,
  BulkParseResult,
  ChunkStrategy,
  ConnectionTestPayload,
  ConnectionTestResult,
  DatasetCreatePayload,
  DatasetDeleteResult,
  DatasetItem,
  DatasetUpdatePayload,
  DocumentChunks,
  DocumentItem,
  DocumentMarkdown,
  DocumentMetadata,
  DocumentMetadataUpdate,
  ExperimentConfig,
  FeedbackListItem,
  KnowledgeGroup,
  ModelKind,
  ModelProfilePayload,
  ModelRegistry,
  ParseJob,
  ParserOption,
  ProviderModelList,
  QueryReasoningEffort,
  Rating,
  RetrievalPipeline,
  RetrievalTraceEvent,
  SkippedDocument,
  TuningConfig,
  TuningPayload,
} from "./types";

const id = encodeURIComponent;

export const adminAuth = {
  session: (signal?: AbortSignal) => api<AdminSession>("admin/session", { signal }),
  login: (email: string, password: string) => api<AdminSession>("admin/login", { method: "POST", body: { email, password } }),
  logout: () => api<AdminSession>("admin/logout", { method: "POST" }),
};

export const documents = {
  list: (signal?: AbortSignal) => api<{ documents: DocumentItem[] }>("documents", { signal }),
  /** Chọn bộ trích xuất cho cả lô; danh sách đọc theo định dạng tệp đầu tiên. */
  parsers: (fileName: string, signal?: AbortSignal) =>
    api<{ parsers: ParserOption[] }>("parsers", { query: { file_name: fileName }, signal }),
  /** `parserName` trống = bộ trích xuất mặc định của backend (Docling cho PDF/DOCX). */
  upload: (file: File, groupId: string, parserName?: string) => {
    const form = new FormData();
    form.append("file", file);
    form.append("dataset_id", groupId);
    if (parserName) form.append("parser_name", parserName);
    return api<ParseJob>("documents", { method: "POST", body: form, timeout: 120_000 });
  },
  /** Lưu tệp và thông tin văn bản, chưa trích xuất. */
  store: (file: File, groupId: string, metadata: DocumentMetadataUpdate, supersedesId?: string) => {
    const form = new FormData();
    form.append("file", file);
    form.append("dataset_id", groupId);
    if (supersedesId) form.append("supersedes_id", supersedesId);
    form.append("title", metadata.title ?? "");
    form.append("issued_date", metadata.issued_date ?? "");
    if (metadata.source) form.append("source", metadata.source);
    form.append("is_official", metadata.is_official === false ? "false" : "true");
    // Chỉ gửi khi quản trị viên đặt tay; bỏ trống thì bước trích xuất tự nhận diện bản scan.
    if (metadata.is_scanned !== undefined) form.append("is_scanned", metadata.is_scanned ? "true" : "false");
    if (metadata.expiry_date) form.append("expiry_date", metadata.expiry_date);
    form.append("audiences", JSON.stringify(metadata.audiences ?? []));
    return api<DocumentItem>("documents/store", { method: "POST", body: form, timeout: 120_000 });
  },
  documentParsers: (docId: string, signal?: AbortSignal) =>
    api<{ parsers: ParserOption[] }>(`documents/${id(docId)}/parsers`, { signal }),
  /** `parserName` trống = bộ trích xuất mặc định của tệp đã lưu. */
  parse: (docId: string, parserName?: string) =>
    api<ParseJob>(`documents/${id(docId)}/parse`, {
      method: "POST",
      query: parserName ? { parser_name: parserName } : undefined,
    }),
  job: (jobId: string, signal?: AbortSignal) => api<ParseJob>(`parse-jobs/${id(jobId)}`, { signal }),
  /** Job trích xuất/nhúng của một nhóm; `active_only` để chỉ lấy job đang chờ hoặc đang chạy. */
  jobs: (
    params: { dataset_id?: string; active_only?: boolean; limit?: number },
    signal?: AbortSignal
  ) => api<{ jobs: ParseJob[] }>("parse-jobs", { query: params, signal }),
  metadata: (docId: string, signal?: AbortSignal) => api<DocumentMetadata>(`documents/${id(docId)}/metadata`, { signal }),
  updateMetadata: (docId: string, payload: DocumentMetadataUpdate) =>
    api<DocumentMetadata>(`documents/${id(docId)}/metadata`, { method: "PATCH", body: payload }),
  chunk: (docId: string) => api<DocumentItem>(`documents/${id(docId)}/chunk`, { method: "POST", timeout: 600_000 }),
  /** Đoạn của một bộ (`legal` theo Điều/Khoản, `fixed` chia cố định); `total` đếm theo bộ đó. */
  chunks: (docId: string, strategy: ChunkStrategy, signal?: AbortSignal) =>
    api<DocumentChunks>(`documents/${id(docId)}/chunks`, { query: { limit: 200, strategy }, signal }),
  markdown: (docId: string, signal?: AbortSignal) => api<DocumentMarkdown>(`documents/${id(docId)}/markdown`, { signal }),
  /** Bản Markdown đã lưu dưới dạng tệp `.md` để tải về (blob). */
  markdownFile: (docId: string) =>
    api<Blob>(`documents/${id(docId)}/markdown/download`, { responseType: "blob", timeout: 120_000 }),
  /** Tệp người dùng đã tải lên (Content-Disposition: attachment) dưới dạng blob. */
  fileBlob: (docId: string) =>
    api<Blob>(`documents/${id(docId)}/file`, { responseType: "blob", timeout: 120_000 }),
  saveMarkdown: (docId: string, text: string, baseHash: string) =>
    api<DocumentMarkdown>(`documents/${id(docId)}/markdown`, { method: "PUT", body: { text, base_hash: baseHash } }),
  fileUrl: (docId: string) => `${(import.meta.env.VITE_API_BASE_URL ?? "/api").replace(/\/+$/, "")}/documents/${id(docId)}/file?inline=true`,
  /** URL tải xuống (Content-Disposition: attachment). */
  downloadUrl: (docId: string) => `${(import.meta.env.VITE_API_BASE_URL ?? "/api").replace(/\/+$/, "")}/documents/${id(docId)}/file`,
  /** Xóa hẳn tài liệu khỏi kho (đoạn, vector, tệp nguồn). */
  remove: (docId: string) => api<unknown>(`documents/${id(docId)}`, { method: "DELETE" }),
  /** Chuyển tài liệu sang nhóm tri thức khác; giữ nguyên id, đoạn và vector đã nhúng. */
  move: (docId: string, groupId: string) =>
    api<{ moved: number; dataset_id: string }>("documents/move", {
      method: "POST",
      body: { document_ids: [docId], dataset_id: groupId },
    }),
  /** Thao tác hàng loạt trên các tài liệu đã tích chọn trong một nhóm. */
  bulkDelete: (docIds: string[]) =>
    api<BulkDeleteResult>("documents/bulk-delete", { method: "POST", body: { document_ids: docIds }, timeout: 120_000 }),
  bulkParse: (docIds: string[], parserName?: string) =>
    api<BulkParseResult>("documents/bulk-parse", {
      method: "POST",
      body: { document_ids: docIds, ...(parserName ? { parser_name: parserName } : {}) },
      timeout: 120_000,
    }),
  bulkEmbed: (docIds: string[]) =>
    api<{ job: ParseJob; skipped: SkippedDocument[] }>("documents/bulk-embed", {
      method: "POST",
      body: { document_ids: docIds },
      timeout: 120_000,
    }),
  /** Gom tệp của các tài liệu đã chọn vào một ZIP; số tài liệu bị bỏ qua nằm ở header. */
  bulkDownload: async (docIds: string[], kind: BulkDownloadKind) => {
    const response = await api<Response>("documents/download-zip", {
      method: "POST",
      body: { document_ids: docIds, kind },
      responseType: "response",
      timeout: 180_000,
    });
    const skipped = Number(response.headers.get("X-Skipped-Documents") ?? "");
    return { blob: await response.blob(), skipped: Number.isFinite(skipped) ? skipped : 0 };
  },
};

export const groups = {
  list: (signal?: AbortSignal) => api<KnowledgeGroup[]>("knowledge-groups", { signal }),
  // Tạo/sửa/xóa và thống kê đi qua /datasets (tên API của bản multi-dataset cũ).
  get: (groupId: string, signal?: AbortSignal) => api<DatasetItem>(`datasets/${id(groupId)}`, { signal }),
  create: (payload: DatasetCreatePayload) => api<DatasetItem>("datasets", { method: "POST", body: payload }),
  update: (groupId: string, payload: DatasetUpdatePayload) =>
    api<DatasetItem>(`datasets/${id(groupId)}`, { method: "PATCH", body: payload }),
  /** Xóa file nguồn và vector của cả nhóm có thể lâu. */
  remove: (groupId: string) =>
    api<DatasetDeleteResult>(`datasets/${id(groupId)}`, { method: "DELETE", timeout: 180_000 }),
};

export const retrieval = {
  /**
   * Chạy thử một câu (RAG cải tiến với cấu hình đã lưu, hoặc RAG cơ bản để so sánh) và nhận từng
   * bước ngay khi xong; `datasetIds` trống = mọi nhóm đang bật; `generateAnswer` gọi thêm LLM để có
   * câu trả lời và nguồn trích dẫn.
   */
  testStream: async function* (
    query: string,
    options: { datasetIds?: string[]; pipeline?: RetrievalPipeline; generateAnswer?: boolean } = {},
    signal?: AbortSignal
  ): AsyncGenerator<RetrievalTraceEvent> {
    const response = await apiStream("retrieval/test/stream", {
      method: "POST",
      body: {
        query,
        ...(options.datasetIds?.length ? { dataset_ids: options.datasetIds } : {}),
        ...(options.pipeline && options.pipeline !== "improved" ? { pipeline: options.pipeline } : {}),
        ...(options.generateAnswer ? { generate_answer: true } : {}),
      },
      signal,
      timeout: 0,
    });
    if (!response.body) throw new Error("Trình duyệt không hỗ trợ hiển thị dần.");
    yield* parseNdjson<RetrievalTraceEvent>(response.body);
  },
};

/** Bảo trì toàn kho: chia lại đoạn (đồng bộ, lâu) và nhúng lại vector (job nền). */
export const maintenance = {
  chunkAll: () =>
    api<{ documents: number; chunks: number; skipped: number }>("ingest/chunk", { method: "POST", timeout: 1_800_000 }),
  reembed: (all: boolean) => api<ParseJob>("embeddings/reembed", { method: "POST", query: all ? { all: true } : undefined }),
};

export const adminFeedback = {
  list: (params: { rating?: Rating; answer_status?: string }, signal?: AbortSignal) =>
    api<{ total: number; items: FeedbackListItem[] }>("admin/feedback", { query: { ...params, limit: 100 }, signal }),
};

export const experiment = {
  get: (signal?: AbortSignal) => api<{ experiment: ExperimentConfig }>("config", { signal }),
  save: (payload: Partial<ExperimentConfig>) => api<{ experiment: ExperimentConfig }>("config", { method: "PUT", body: { experiment: payload } }),
};

// Tab Tham số: chỉ gửi trường đã đổi để không ghi đè thay đổi của tab khác.
export const tuning = {
  get: (signal?: AbortSignal) => api<TuningConfig>("config", { signal }),
  save: (payload: TuningPayload) => api<TuningConfig>("config", { method: "PUT", body: payload }),
};

// Kiểm tra kết nối gọi thật tới nhà cung cấp, có thể lâu hơn API thường.
const MODEL_TEST_TIMEOUT_MS = 60_000;

export const models = {
  registry: (signal?: AbortSignal) => api<ModelRegistry>("model-profiles", { signal }),
  activate: (kind: ModelKind, profileId: string | null) =>
    api<ModelRegistry>("model-profiles/activate", { method: "POST", body: { kind, profile_id: profileId } }),
  create: (kind: ModelKind, payload: ModelProfilePayload) =>
    api<ModelRegistry>("model-profiles", { method: "POST", body: { kind, ...payload } }),
  update: (profileId: string, payload: ModelProfilePayload) =>
    api<ModelRegistry>(`model-profiles/${id(profileId)}`, { method: "PUT", body: payload }),
  remove: (profileId: string) => api<ModelRegistry>(`model-profiles/${id(profileId)}`, { method: "DELETE" }),
  setQueryLlm: (profileId: string | null, reasoningEffort: QueryReasoningEffort | null) =>
    api<ModelRegistry>("model-profiles/query-llm", {
      method: "POST",
      body: { profile_id: profileId, reasoning_effort: reasoningEffort },
    }),
  setGraphLlm: (profileId: string | null) =>
    api<ModelRegistry>("model-profiles/graph-llm", { method: "POST", body: { profile_id: profileId } }),
  listProviderModels: (
    payload: { kind: ModelKind; provider: string; base_url?: string | null; api_key?: string; profile_id?: string },
    signal?: AbortSignal
  ) => api<ProviderModelList>("model-profiles/list-models", { method: "POST", body: payload, signal, timeout: MODEL_TEST_TIMEOUT_MS }),
  test: (kind: ModelKind, payload: ConnectionTestPayload, signal?: AbortSignal) =>
    api<ConnectionTestResult>(`model-profiles/test-${kind}`, {
      method: "POST",
      body: payload,
      signal,
      timeout: MODEL_TEST_TIMEOUT_MS,
    }),
};
