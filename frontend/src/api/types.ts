// Kiểu dữ liệu theo hợp đồng API (backend/app/api/schemas.py, routes_quyen.py).

export type AnswerStatus = "answered" | "out_of_scope" | "injection" | "no_context" | "error";
export type Rating = "helpful" | "not_helpful";
export type DocumentStatus = "processing" | "needs_review" | "active" | "superseded";

export interface StudentProfile {
  id: string;
  student_code: string | null;
  full_name: string;
  email?: string | null;
  role: string;
  auth_source?: string;
  cohort: string | null;
  major: string | null;
}

export interface MeResponse {
  authenticated: boolean;
  user: StudentProfile | null;
}

export interface StudentSessionResponse {
  authenticated: boolean;
  user: StudentProfile | null;
}

export interface ShellIdentity {
  student_code: string;
  full_name: string;
  timestamp: number;
  nonce: string;
  signature: string;
}

export interface Source {
  citation_id: number;
  chunk_id: string | null;
  document_id: string | null;
  document_title: string | null;
  issued_date: string | null;
  is_official?: boolean | null;
  audiences?: Array<Pick<AudienceItem, "cohort" | "major">>;
  excerpt: string | null;
  source_name: string;
  section_path: string | null;
  article: string | null;
  clauses: string[];
  points: string[];
  locator: string | null;
}

export interface SourceDetail {
  chunk_id: string;
  document_id: string;
  document_title: string | null;
  issued_date: string | null;
  expiry_date: string | null;
  source: string | null;
  is_official: boolean;
  status: DocumentStatus;
  section_path: string | null;
  content: string;
}

export interface SuggestedQuestion {
  id: string;
  question: string;
  group_id: string | null;
  group_name: string | null;
  source: string;
  ask_count: number;
  is_active: boolean;
}

export interface ConversationItem {
  id: string;
  title: string | null;
  message_count: number;
  created_at: string | null;
  updated_at: string | null;
}

export interface ConversationMessage {
  id: string;
  role: "user" | "assistant";
  content: string;
  sources: Source[];
  steps?: Array<Record<string, unknown>>;
  error: { type: string; request_id: string | null } | null;
  interrupted?: boolean;
  answer_status: AnswerStatus | null;
  from_cache: boolean;
  related_questions: string[];
  rating: Rating | null;
  created_at: string | null;
}

export interface ConversationDetail extends ConversationItem {
  messages: ConversationMessage[];
}

export interface FeedbackResponse {
  id: string;
  message_id: string;
  rating: Rating;
  comment: string | null;
}

// Event NDJSON của POST /chat/stream.
export type StreamEvent =
  | { type: "start"; conversation_id: string }
  | { type: "step"; [key: string]: unknown }
  | { type: "delta"; content: string }
  | { type: "reasoning"; [key: string]: unknown }
  | { type: "replace"; content: string; answer_status: AnswerStatus }
  | { type: "related"; questions: string[] }
  | {
      type: "done";
      answer: string;
      sources: Source[];
      conversation_id: string;
      answer_status: AnswerStatus | null;
      related_questions: string[] | null;
      // Câu hỏi liên quan đang được chạy thử; câu đạt đến sau qua event `related`.
      related_pending?: boolean;
      from_cache: boolean;
      message_id: string | null;
    }
  | { type: "error"; message: string; request_id?: string };

// ---- Quản trị ----
export interface AdminSession {
  authenticated: boolean;
  expires_at: string | null;
  configured: boolean;
}

export interface AudienceItem {
  cohort: string | null;
  major: string | null;
  chunk_id?: string | null;
}

export interface DocumentItem {
  id: string;
  dataset_id: string | null;
  title: string;
  file_name: string;
  file_type: string | null;
  status: DocumentStatus;
  parsed_at: string | null;
  chunk_count: number;
  source: string | null;
  is_official: boolean;
  is_scanned: boolean;
  issued_date: string | null;
  expiry_date: string | null;
  version: number;
  supersedes_id: string | null;
  audiences: AudienceItem[];
  created_at: string | null;
}

export interface DocumentMetadata {
  id: string;
  group_id: string;
  title: string | null;
  file_name: string | null;
  source: string | null;
  is_official: boolean;
  is_scanned: boolean;
  /**
   * Nguồn của cờ bản scan: "manual" = admin đặt tay (thắng bộ dò ở lần parse sau),
   * "auto" = để bộ dò tự nhận diện.
   */
  is_scanned_source: "manual" | "auto";
  issued_date: string | null;
  expiry_date: string | null;
  version: number;
  supersedes_id: string | null;
  superseded_by_id: string | null;
  status: DocumentStatus;
  audiences: AudienceItem[];
}

export interface DocumentMetadataUpdate {
  title?: string;
  source?: string;
  is_official?: boolean;
  is_scanned?: boolean;
  /**
   * "auto" trả cờ bản scan về cho bộ dò tự nhận diện ở lần parse sau.
   * Không gửi thì cờ đặt tay chỉ được ghi khi `is_scanned` thật sự đổi giá trị.
   */
  is_scanned_source?: "manual" | "auto";
  issued_date?: string;
  expiry_date?: string;
  clear_expiry?: boolean;
  audiences?: AudienceItem[];
}

/** Bộ trích xuất đọc được một loại tệp (GET /parsers?file_name=…). */
export interface ParserOption {
  name: string;
  is_default: boolean;
  variants?: string[];
  default_variant?: string;
}

export interface ParseJob {
  id: string;
  kind: string;
  status: "queued" | "running" | "succeeded" | "failed" | string;
  document_id: string | null;
  dataset_id: string | null;
  file_name: string | null;
  error: string | null;
  result: DocumentItem | null;
  progress: number;
  progress_message: string | null;
}

/** Đoạn trong vết của `POST /retrieval/test` (chỉ các trường màn Thử câu hỏi dùng). */
export interface RetrievalTestChunk {
  rank: number;
  chunk_id?: string;
  parent_id?: string;
  document_id?: string;
  source_name?: string;
  /** Đoạn thêm qua đồ thị quy chế, không qua xếp hạng lại. */
  from_graph?: boolean;
  heading?: string;
  section_path?: string;
  chunk_index?: number;
  parent_index?: number;
  child_index?: number;
  matched_child_count?: number;
  /** Đoạn con khớp câu hỏi; `text` là đoạn cha (hoặc chính đoạn) đưa cho LLM. */
  evidence_text?: string;
  text?: string;
  /** Điểm xếp thứ hạng của danh sách chứa đoạn: RRF trước xếp hạng lại, điểm reranker sau đó. */
  score?: number;
  rrf_score?: number;
  vector_score?: number;
  bm25_score?: number;
  bm25_norm_score?: number;
  bm25_folded_norm_score?: number;
  /** Chỉ mục BM25 quyết định thứ hạng: `accented` hoặc `folded`. */
  bm25_index?: string;
  rerank_score?: number;
  query_hits?: number;
  audience_match?: string;
  is_official?: boolean;
}

export interface RetrievalGateThresholds {
  min_bm25_norm_score: number | null;
  min_bm25_folded_norm_score: number | null;
  min_vector_score: number | null;
  min_rerank_score: number | null;
}

/** `improved`: pipeline của chat với cấu hình đã lưu; `basic`: câu nguyên văn → top-k cosine → LLM. */
export type RetrievalPipeline = "improved" | "basic";

export interface RetrievalTestSource {
  citation_id: number;
  document_id?: string | null;
  source_name: string;
  section_path?: string | null;
  locator?: string | null;
}

/** Một quan hệ của đồ thị đã đi qua khi trả lời. */
export interface GraphRelation {
  source: string;
  relation: string;
  target: string;
  chunk_id?: string | null;
}

/** Bước "Tra đồ thị chương trình đào tạo": khớp thì có mẫu câu và quan hệ, không thì có `reason`. */
export interface CurriculumGraphTrace {
  matched: boolean;
  reason: string;
  route?: {
    template: string;
    programmes: string[];
    courses: string[];
    semesters: number[];
    specialisation?: string | null;
    kind?: string | null;
  };
  programmes?: string[];
  courses?: string[];
  rows?: number;
  dropped_rows?: number;
  graph_ms?: number;
  relations?: GraphRelation[];
}

/** Một đoạn được thêm qua đồ thị quy chế: đoạn cũ → thực thể chung → đoạn mới. */
export interface RegulationPath {
  chunk_id: string;
  entity: string;
  score?: number;
  /** Quan hệ ở đoạn đã có; null khi gom theo thực thể nhắc trong câu hỏi. */
  from: (GraphRelation & { quote?: string }) | null;
  to: GraphRelation & { quote?: string };
}

/** Bước "Thêm đoạn qua đồ thị quy chế"; `added` = 0 thì `reason` nói vì sao. */
export interface RegulationGraphTrace {
  added: number;
  reason: string;
  mode?: "extend" | "gather";
  dropped?: Record<string, number>;
  graph_ms?: number;
  paths?: RegulationPath[];
}

export interface RetrievalTestResult {
  query: string;
  pipeline?: RetrievalPipeline;
  strong_context: boolean;
  retrieval_debug: {
    original_query?: string;
    rewritten_query?: string;
    corrected_query?: string;
    query_corrected?: boolean;
    retrieval_queries?: string[];
    query_decomposed?: boolean;
    sub_queries?: string[];
    retrieved_chunks?: RetrievalTestChunk[];
    selected_chunks?: RetrievalTestChunk[];
    confidence?: {
      reason: string;
      signals: Record<string, number | null>;
      thresholds: RetrievalGateThresholds;
    };
    guardrail?: { allowed: boolean; reason?: string };
    /** Bước đồ thị tri thức; chỉ có ở màn Thử câu hỏi. */
    graph?: { curriculum?: CurriculumGraphTrace; regulation?: RegulationGraphTrace };
  };
  /** Thời gian từng bước truy xuất (ms), theo thứ tự chạy. */
  timings?: Array<{ step: string; elapsed_ms: number }>;
  retrieval_ms?: number;
  /** Chỉ có khi gửi `generate_answer`. */
  generate_ms?: number;
  total_ms?: number;
  answer?: string | null;
  answer_status?: string | null;
  answer_error?: string;
  llm_called?: boolean;
  sources?: RetrievalTestSource[];
}

/** Một dòng NDJSON của `POST /retrieval/test/stream`: từng bước theo thứ tự pipeline, rồi kết quả hoặc lỗi. */
export type RetrievalTraceEvent =
  | { type: "step"; step: string; elapsed_ms?: number; detail?: Record<string, unknown> }
  | ({ type: "result" } & RetrievalTestResult)
  | { type: "error"; detail: string };

/** Tài liệu bị bỏ qua trong một thao tác hàng loạt, kèm lý do hiển thị cho admin. */
export interface SkippedDocument {
  id: string;
  title: string | null;
  reason: string;
}

/** Kết quả `POST /documents/bulk-delete`: xóa hẳn khỏi kho, tài liệu bị giữ lại nêu lý do. */
export interface BulkDeleteResult {
  deleted: string[];
  skipped: SkippedDocument[];
}

/** Kết quả `POST /documents/bulk-parse`. */
export interface BulkParseResult {
  jobs: ParseJob[];
  skipped: SkippedDocument[];
}

/** Nội dung ZIP khi tải hàng loạt: bản Markdown đã trích xuất hoặc tệp gốc đã tải lên. */
export type BulkDownloadKind = "markdown" | "original";

/** Cách chia đoạn: `legal` theo Điều/Khoản (mặc định), `fixed` cửa sổ ký tự cố định (RAG cơ bản). */
export type ChunkStrategy = "legal" | "fixed";

export interface ChunkItem {
  id: string;
  chunk_index: number;
  text: string;
  chunk_strategy: ChunkStrategy | null;
  /** Vị trí [start, end) trong văn bản đã trích xuất; null khi chưa định vị được. */
  start_offset?: number | null;
  end_offset?: number | null;
  section_path: string | null;
  academic_year: string | null;
  expiry_date: string | null;
  chunk_metadata: Record<string, unknown> | null;
}

export interface DocumentChunks {
  total: number;
  chunks: ChunkItem[];
  strategy_counts: Record<string, number>;
}

export interface DocumentMarkdown {
  document_id: string;
  text: string;
  content_hash: string;
  status: DocumentStatus;
}

export interface KnowledgeGroup {
  id: string;
  name: string;
  department: string;
  contact: string | null;
  is_default: boolean;
  is_enabled: boolean;
}

/** Nhóm tri thức kèm thống kê (`/datasets`, tên API giữ "dataset" của bản cũ). */
export interface DatasetItem {
  id: string;
  name: string;
  description: string | null;
  enabled: boolean;
  department: string;
  contact: string | null;
  is_default: boolean;
  document_count: number;
  /** Số đoạn bộ `legal`. */
  chunk_count: number;
  pending_count: number;
  stale_document_count: number;
  stale_chunk_count: number;
  size_bytes: number | null;
  created_at: string | null;
  updated_at: string | null;
}

export interface DatasetCreatePayload {
  name: string;
  description?: string;
  department: string;
  contact?: string;
  enabled?: boolean;
  is_default?: boolean;
}

/** Chỉ gửi trường cần đổi; `clear_*` xóa mô tả/liên hệ về null. */
export interface DatasetUpdatePayload {
  name?: string;
  description?: string;
  clear_description?: boolean;
  department?: string;
  contact?: string;
  clear_contact?: boolean;
  enabled?: boolean;
  is_default?: boolean;
}

export interface DatasetDeleteResult {
  id: string;
  deleted: boolean;
  documents: number;
  /** Số đoạn bộ `legal` đã xóa, khớp `DatasetItem.chunk_count`. */
  chunks: number;
}

export interface FeedbackListItem {
  message_id: string;
  conversation_id: string;
  question: string | null;
  answer: string;
  answer_status: AnswerStatus | null;
  from_cache: boolean;
  rating: Rating | null;
  comment: string | null;
  student_code: string | null;
  cohort: string | null;
  major: string | null;
  sources: Array<Partial<Source>>;
  created_at: string;
}

export interface ExperimentConfig {
  normalization_enabled: boolean;
  follow_up_rewrite_enabled: boolean;
  query_correction_enabled: boolean;
  query_rewrite_use_llm: boolean;
  multi_query_enabled: boolean;
  multi_query_use_llm: boolean;
  query_decomposition_enabled: boolean;
  retrieval_mode: "vector" | "bm25" | "hybrid";
  reranker_enabled: boolean;
  cache_enabled: boolean;
  /** QT4: ưu tiên đoạn đúng khóa, ngành của sinh viên (không lọc cứng). */
  audience_priority_enabled: boolean;
  /** A1 (QT4): nêu đối tượng áp dụng, tên văn bản, ngày ban hành và hồ sơ sinh viên trong prompt. */
  audience_context_enabled: boolean;
  /** A1: đưa đoạn từ văn bản chính thức lên trước (sắp xếp ổn định, không lọc). */
  official_priority_enabled: boolean;
  /** Đồ thị tri thức trong Neo4j, mỗi nhóm câu hỏi một cờ. */
  graph_curriculum_enabled: boolean;
  graph_regulation_enabled: boolean;
  graph_aggregate_enabled: boolean;
}

/** Phần GET /config tab Tham số đọc (mục 2.7.1, env-to-admin-config). */
export interface TuningConfig {
  /** Cờ tab Chatbot: tab Tham số chỉ đọc để làm mờ ô phụ thuộc cờ đang tắt. */
  experiment: ExperimentConfig;
  llm: { temperature: number; timeout: number; max_retries: number };
  retrieval: {
    top_k: number;
    max_top_k: number;
    hybrid_vector_weight: number;
    /** null = câu gõ thiếu dấu cũng dùng hybrid_vector_weight. */
    hybrid_folded_vector_weight: number | null;
    hybrid_candidate_multiplier: number;
    hybrid_rrf_k: number;
    multi_query_count: number;
    query_decomposition_max_queries: number;
    /** A1: tách từ tiếng Việt cho chỉ mục từ khoá; tắt = tách theo khoảng trắng. */
    bm25_segmentation_enabled: boolean;
    /** A1: đưa đoạn từ văn bản chính thức lên trước (sắp xếp ổn định, không lọc). */
    official_priority_enabled: boolean;
    /** A1 (QT4): nêu đối tượng áp dụng, tên văn bản, ngày ban hành trong prompt. */
    audience_context_enabled: boolean;
  };
  reranker: {
    enabled: boolean;
    provider: string;
    model: string;
    candidate_multiplier: number;
    vector_weight: number;
    bm25_weight: number;
    lexical_weight: number;
  };
  guardrails: {
    scope_enabled: boolean;
    /** Ngưỡng hiệu lực (bảng hiệu chỉnh hoặc ghi đè); null khi chưa hiệu chỉnh/không áp dụng. */
    min_vector_score: number | null;
    /** QT2: ngưỡng chọn nhóm cho câu không đủ căn cứ (luôn thấp hơn ngưỡng căn cứ). */
    min_group_vector_score: number;
    min_bm25_norm_score: number;
    min_bm25_folded_norm_score: number | null;
    min_rerank_score: number | null;
    vector_threshold_source: string;
    calibrated_min_vector_score: number | null;
    rerank_threshold_source: string;
    calibrated_min_rerank_score: number | null;
  };
  conversation: { memory_enabled: boolean; max_messages: number; max_chars: number };
  answer: {
    turn_deadline_seconds: number;
    reasoning_stream_enabled: boolean;
    related_questions_count: number;
    /** Chạy thử câu hỏi liên quan trước khi hiện; tắt = không hiện câu hỏi liên quan. */
    related_check_enabled: boolean;
    cache_ttl_days: number;
    /** A1 (QT5): nối khuyến cáo đối chiếu văn bản gốc khi chạm chủ đề quan trọng. */
    advisory_enabled: boolean;
  };
  chunking: {
    chunk_size: number;
    chunk_overlap: number;
    parent_child_enabled: boolean;
    child_chunk_size: number;
    child_chunk_overlap: number;
    min_child_chunk_chars: number;
    chunk_strategy: "fixed" | "legal";
    /** Bộ đoạn chia cố định (đường cơ sở thực nghiệm); tắt thì chunk_strategy chỉ nhận legal. */
    fixed_chunks_enabled: boolean;
    /** A1: tự nhận diện bản scan. */
    scan_detection_enabled: boolean;
    applies: "next_chunk";
  };
  /** Mặc định code, khoá "<khối>.<khóa>". */
  tuning_defaults: Record<string, string | number | boolean | null>;
}

export type TuningBlock = "llm" | "retrieval" | "reranker" | "guardrails" | "conversation" | "answer" | "chunking";
export type TuningValue = string | number | boolean | null;
/** Body PUT /config của tab Tham số: chỉ các trường đã đổi. */
export type TuningPayload = Partial<Record<TuningBlock, Record<string, TuningValue>>>;

export type ModelKind = "llm" | "embedding" | "reranker";

/** Hồ sơ mô hình (model_profiles). Backend không bao giờ trả khoá, chỉ `has_api_key`. */
export interface ModelProfile {
  id: string;
  kind: ModelKind;
  name: string;
  provider: string;
  model: string | null;
  base_url?: string | null;
  endpoint?: string | null;
  deployment_name?: string | null;
  api_version?: string | null;
  dimension?: number | null;
  has_api_key?: boolean;
  created_at?: string | null;
  updated_at?: string | null;
}

export interface EmbeddingRuntime {
  provider: string;
  model: string;
  /** Hồ sơ embedder đang chạy được tạo từ đó; null = `.env`. */
  profile_id: string | null;
  vector_dim: number;
  /** Lựa chọn hiện tại khác embedder đang chạy: cần khởi động lại backend. */
  restart_required: boolean;
  status: "ready" | "not_configured" | "error";
  load_error: string | null;
}

/** Mức suy luận của các bước xử lý truy vấn; null = không gửi, model tự quyết. */
export type QueryReasoningEffort = "none" | "low" | "medium" | "high";

/** Mô hình cho sửa câu, viết lại truy vấn và multi-query; profile_id null = dùng model trả lời. */
export interface QueryLlmSelection {
  profile_id: string | null;
  reasoning_effort: QueryReasoningEffort | null;
}

/** Mô hình trích quan hệ quy chế; profile_id null = chưa chọn, lệnh trích sẽ dừng. */
export interface GraphLlmSelection {
  profile_id: string | null;
}

export interface ModelRegistry {
  profiles: ModelProfile[];
  active: Record<ModelKind, string | null>;
  embedding_runtime?: EmbeddingRuntime;
  env_defaults?: Record<ModelKind, { provider: string; model: string | null }>;
  query_llm?: QueryLlmSelection;
  graph_llm?: GraphLlmSelection;
  secret_encryption_enabled: boolean;
}

/** Thân POST/PUT /model-profiles. Trường không thuộc nhà cung cấp đang chọn thì không gửi. */
export interface ModelProfilePayload {
  name: string;
  provider: string;
  model?: string | null;
  base_url?: string | null;
  endpoint?: string | null;
  deployment_name?: string | null;
  api_version?: string | null;
  dimension?: number | null;
  /** Không gửi = giữ khoá cũ khi sửa. */
  api_key?: string;
  /** Chỉ khi sửa. */
  clear_api_key?: boolean;
}

/** Thân các POST /model-profiles/test-*; `profile_id` để backend dùng khoá đã lưu. */
export interface ConnectionTestPayload {
  provider: string;
  model?: string | null;
  base_url?: string | null;
  endpoint?: string | null;
  deployment_name?: string | null;
  api_version?: string | null;
  dimension?: number | null;
  api_key?: string;
  profile_id?: string;
}

export interface ConnectionTestResult {
  success: boolean;
  message: string;
  latency_ms?: number | null;
  sample_output?: string | null;
}

export interface ProviderModelList {
  success: boolean;
  message?: string | null;
  models: string[];
}
