import type { TuningBlock, TuningConfig } from "@/api/types";

interface RowBase {
  block: TuningBlock;
  key: string;
  label: string;
  /** Tên biến `.env` tương ứng. */
  name: string;
  note?: string;
}

export interface NumberRow extends RowBase {
  kind: "number";
  min: number;
  max: number;
  step: number;
  integer?: boolean;
  /** Ô trống gửi `null`; có nút "Mặc định" (giá trị trong `tuning_defaults`). */
  optional?: boolean;
  /** Ngưỡng confidence gate: hiện nguồn, ô trống = bỏ ghi đè (về bảng hiệu chỉnh). */
  threshold?: "vector" | "rerank";
  /** Chỉ hiện khi reranker đang dùng provider `heuristic`. */
  heuristicOnly?: boolean;
}

export interface FlagRow extends RowBase {
  kind: "flag";
}

export type TuningRow = NumberRow | FlagRow;

export interface TuningSection {
  id: string;
  title: string;
  description: string;
  rows: TuningRow[];
}

/** Khoá "<khối>.<khóa>" như trong `tuning_defaults`. */
export const rowId = (row: Pick<RowBase, "block" | "key">) => `${row.block}.${row.key}`;

// Miền giá trị khớp TUNABLE_RANGES (trường mới) và cách kẹp hiện có (trường cũ) ở backend.
export const TUNING_SECTIONS: TuningSection[] = [
  {
    id: "retrieval",
    title: "Truy xuất",
    description: "Số đoạn đưa vào ngữ cảnh và cách trộn kết quả vector với BM25",
    rows: [
      { kind: "number", block: "retrieval", key: "top_k", label: "Số đoạn đưa vào ngữ cảnh", name: "RETRIEVAL_DEFAULT_TOP_K", min: 1, max: 20, step: 1, integer: true },
      {
        kind: "number",
        block: "retrieval",
        key: "hybrid_vector_weight",
        label: "Trọng số vector",
        name: "HYBRID_VECTOR_WEIGHT",
        min: 0,
        max: 1,
        step: 0.05,
        note: "Trọng số nhánh vector khi trộn (RRF); BM25 nhận phần còn lại.",
      },
      {
        kind: "number",
        block: "retrieval",
        key: "hybrid_folded_vector_weight",
        label: "Trọng số vector cho câu thiếu dấu",
        name: "HYBRID_FOLDED_VECTOR_WEIGHT",
        min: 0,
        max: 1,
        step: 0.05,
        optional: true,
        note: "Dùng khi BM25 xếp theo chỉ mục bỏ dấu. Để trống thì dùng trọng số vector ở trên.",
      },
      {
        kind: "number",
        block: "retrieval",
        key: "hybrid_candidate_multiplier",
        label: "Hệ số ứng viên mỗi nhánh",
        name: "HYBRID_CANDIDATE_MULTIPLIER",
        min: 1,
        max: 10,
        step: 1,
        integer: true,
        note: "Mỗi nhánh lấy số đoạn × hệ số ứng viên trước khi trộn.",
      },
      { kind: "number", block: "retrieval", key: "hybrid_rrf_k", label: "Hằng số k của RRF", name: "HYBRID_RRF_K", min: 1, max: 1000, step: 1, integer: true },
      {
        kind: "flag",
        block: "retrieval",
        key: "bm25_segmentation_enabled",
        label: "Tách từ tiếng Việt cho tìm kiếm từ khoá",
        name: "BM25_SEGMENTATION_ENABLED",
        note: "Từ ghép như \"học phần\" được tính là một từ thay vì hai từ rời. Tắt để so với RAG cơ bản.",
      },
      {
        kind: "flag",
        block: "retrieval",
        key: "official_priority_enabled",
        label: "Ưu tiên văn bản chính thức",
        name: "OFFICIAL_PRIORITY_ENABLED",
        note: "Đoạn từ văn bản chính thức đứng trước đoạn không chính thức cùng mức liên quan; không bỏ đoạn nào.",
      },
      {
        kind: "flag",
        block: "retrieval",
        key: "audience_context_enabled",
        label: "Nêu đối tượng áp dụng trong ngữ cảnh",
        name: "AUDIENCE_CONTEXT_ENABLED",
        note: "Prompt ghi tên văn bản, ngày ban hành, đối tượng áp dụng của từng đoạn và hồ sơ sinh viên. Tắt để so với RAG cơ bản (prompt cũ, không có ba dòng đó).",
      },
      {
        kind: "flag",
        block: "chunking",
        key: "scan_detection_enabled",
        label: "Tự nhận diện bản scan",
        name: "SCAN_DETECTION_ENABLED",
        note: "PDF ít chữ bị đánh dấu là bản scan và bật OCR cho riêng lượt parse. Tắt thì tài liệu giữ cờ đang có và parse theo công tắc OCR chung. Áp dụng ở lần parse sau.",
      },
    ],
  },
  {
    id: "query",
    title: "Truy vấn",
    description: "Áp dụng khi bật các cờ tương ứng ở tab Chatbot",
    rows: [
      { kind: "number", block: "retrieval", key: "multi_query_count", label: "Số biến thể truy vấn", name: "MULTI_QUERY_COUNT", min: 1, max: 8, step: 1, integer: true },
      {
        kind: "number",
        block: "retrieval",
        key: "query_decomposition_max_queries",
        label: "Số truy vấn con tối đa",
        name: "QUERY_DECOMPOSITION_MAX_QUERIES",
        min: 2,
        max: 5,
        step: 1,
        integer: true,
      },
    ],
  },
  {
    id: "reranker",
    title: "Xếp hạng lại",
    description: "Mô hình xếp hạng lại chọn ở tab Mô hình",
    rows: [
      {
        kind: "number",
        block: "reranker",
        key: "candidate_multiplier",
        label: "Hệ số ứng viên xếp hạng lại",
        name: "RERANKER_CANDIDATE_MULTIPLIER",
        min: 1,
        max: 8,
        step: 1,
        integer: true,
        note: "Số ứng viên đưa vào xếp hạng lại = số đoạn × hệ số.",
      },
      { kind: "number", block: "reranker", key: "vector_weight", label: "Trọng số điểm vector", name: "RERANKER_VECTOR_WEIGHT", min: 0, max: 1, step: 0.05, heuristicOnly: true },
      { kind: "number", block: "reranker", key: "bm25_weight", label: "Trọng số điểm BM25", name: "RERANKER_BM25_WEIGHT", min: 0, max: 1, step: 0.05, heuristicOnly: true },
      {
        kind: "number",
        block: "reranker",
        key: "lexical_weight",
        label: "Trọng số độ phủ từ khóa",
        name: "RERANKER_LEXICAL_WEIGHT",
        min: 0,
        max: 1,
        step: 0.05,
        heuristicOnly: true,
      },
    ],
  },
  {
    id: "gate",
    title: "Confidence gate & guardrail",
    description: "Ngưỡng để trả lời; dưới ngưỡng thì chatbot báo không tìm thấy thông tin",
    rows: [
      {
        kind: "flag",
        block: "guardrails",
        key: "scope_enabled",
        label: "Từ chối câu hỏi ngoài phạm vi",
        name: "GUARDRAIL_SCOPE_ENABLED",
      },
      {
        kind: "number",
        block: "guardrails",
        key: "min_bm25_norm_score",
        label: "Ngưỡng BM25 chuẩn hóa",
        name: "RETRIEVAL_MIN_BM25_NORM_SCORE",
        min: 0,
        max: 1,
        step: 0.01,
      },
      {
        kind: "number",
        block: "guardrails",
        key: "min_bm25_folded_norm_score",
        label: "Ngưỡng BM25 cho câu thiếu dấu",
        name: "RETRIEVAL_MIN_BM25_FOLDED_NORM_SCORE",
        min: 0,
        max: 1,
        step: 0.01,
        optional: true,
        note: "Để trống thì tắt tín hiệu bỏ dấu.",
      },
      {
        kind: "number",
        block: "guardrails",
        key: "min_vector_score",
        label: "Ngưỡng cosine vector",
        name: "RETRIEVAL_MIN_VECTOR_SCORE",
        min: -1,
        max: 1,
        step: 0.01,
        threshold: "vector",
      },
      {
        kind: "number",
        block: "guardrails",
        key: "min_group_vector_score",
        label: "Ngưỡng chọn nhóm khi không đủ căn cứ",
        name: "RETRIEVAL_MIN_GROUP_VECTOR_SCORE",
        min: 0,
        max: 1,
        step: 0.01,
        note: "Câu không đủ căn cứ: đoạn đứng đầu (đã xếp hạng lại) đạt ngưỡng này thì chỉ phòng ban của nhóm chứa đoạn đó, không thì chỉ nhóm mặc định. Phải thấp hơn ngưỡng cosine vector, nếu không nhánh này không bao giờ chạy.",
      },
      {
        kind: "number",
        block: "guardrails",
        key: "min_rerank_score",
        label: "Ngưỡng điểm xếp hạng lại",
        name: "RETRIEVAL_MIN_RERANK_SCORE",
        min: -20,
        max: 20,
        step: 0.01,
        threshold: "rerank",
      },
    ],
  },
  {
    id: "answer",
    title: "Sinh câu trả lời",
    description: "Gọi LLM, thời gian chờ và bộ nhớ đệm câu trả lời",
    rows: [
      { kind: "number", block: "llm", key: "temperature", label: "Temperature", name: "LLM_TEMPERATURE", min: 0, max: 2, step: 0.1 },
      { kind: "number", block: "llm", key: "timeout", label: "Thời gian chờ mỗi lần gọi (giây)", name: "LLM_TIMEOUT", min: 1, max: 600, step: 1 },
      { kind: "number", block: "llm", key: "max_retries", label: "Số lần thử lại", name: "LLM_MAX_RETRIES", min: 0, max: 10, step: 1, integer: true },
      {
        kind: "number",
        block: "answer",
        key: "turn_deadline_seconds",
        label: "Thời hạn LLM mỗi lượt chat (giây)",
        name: "LLM_TURN_DEADLINE_SECONDS",
        min: 5,
        max: 290,
        step: 1,
        note: "Tính cả viết lại câu hỏi, tạo truy vấn và sinh câu trả lời. Phải dưới thời gian chờ 300 giây của proxy.",
      },
      {
        kind: "flag",
        block: "answer",
        key: "reasoning_stream_enabled",
        label: "Hiện quá trình suy luận",
        name: "LLM_REASONING_STREAM_ENABLED",
        note: "Tắt khi mô hình từ chối trả quá trình suy luận.",
      },
      {
        kind: "number",
        block: "answer",
        key: "related_questions_count",
        label: "Số câu hỏi liên quan",
        name: "RELATED_QUESTIONS_COUNT",
        min: 0,
        max: 5,
        step: 1,
        integer: true,
        note: "0 là tắt gợi ý câu hỏi liên quan.",
      },
      { kind: "number", block: "answer", key: "cache_ttl_days", label: "Thời hạn bộ nhớ đệm (ngày)", name: "CACHE_TTL_DAYS", min: 1, max: 90, step: 1, integer: true },
      {
        kind: "flag",
        block: "answer",
        key: "advisory_enabled",
        label: "Khuyến cáo đối chiếu văn bản gốc",
        name: "ADVISORY_ENABLED",
        note: "Nối một câu khuyến cáo khi câu hỏi chạm học phí, hạn nộp, điều kiện tốt nghiệp… Câu không đủ căn cứ và câu bị từ chối không kèm.",
      },
    ],
  },
  {
    id: "conversation",
    title: "Hội thoại",
    description: "Lịch sử đưa vào khi viết lại câu hỏi nối tiếp và sinh câu trả lời",
    rows: [
      { kind: "flag", block: "conversation", key: "memory_enabled", label: "Dùng lịch sử hội thoại", name: "CONVERSATION_MEMORY_ENABLED" },
      { kind: "number", block: "conversation", key: "max_messages", label: "Số tin nhắn tối đa", name: "CONVERSATION_MEMORY_MAX_MESSAGES", min: 0, max: 50, step: 1, integer: true },
      { kind: "number", block: "conversation", key: "max_chars", label: "Số ký tự tối đa", name: "CONVERSATION_MEMORY_MAX_CHARS", min: 0, max: 50000, step: 100, integer: true },
    ],
  },
];

export const TUNING_ROWS: TuningRow[] = TUNING_SECTIONS.flatMap((section) => section.rows);

/** Các trường chia đoạn chỉ đọc (không nằm trong khối chỉnh được ở tab Tham số). */
type ChunkKey = Exclude<keyof TuningConfig["chunking"], "applies" | "scan_detection_enabled">;

/** Tham số chia đoạn: chỉ đọc ở giai đoạn này, đặt trong `.env`. */
export const CHUNK_ROWS: Array<{ key: ChunkKey; label: string; name: string }> = [
  { key: "chunk_size", label: "Kích thước đoạn", name: "CHUNK_SIZE" },
  { key: "chunk_overlap", label: "Phần chồng lấn", name: "CHUNK_OVERLAP" },
  { key: "parent_child_enabled", label: "Chia đoạn cha–con", name: "PARENT_CHILD_CHUNKING_ENABLED" },
  { key: "child_chunk_size", label: "Kích thước đoạn con", name: "CHILD_CHUNK_SIZE" },
  { key: "child_chunk_overlap", label: "Chồng lấn đoạn con", name: "CHILD_CHUNK_OVERLAP" },
  { key: "min_child_chunk_chars", label: "Số ký tự tối thiểu của đoạn con", name: "MIN_CHILD_CHUNK_CHARS" },
];

/** Giá trị hiện tại của một dòng trong cấu hình đọc từ GET /config. */
export function rowValue(config: TuningConfig, row: TuningRow): number | boolean | null {
  const block = config[row.block] as Record<string, unknown>;
  return (block[row.key] ?? null) as number | boolean | null;
}

/** Giới hạn trên thực tế: `top_k` không vượt RETRIEVAL_MAX_TOP_K của API. */
export function rowMax(config: TuningConfig, row: NumberRow): number {
  return row.block === "retrieval" && row.key === "top_k" ? Math.min(row.max, config.retrieval.max_top_k) : row.max;
}

/** Lỗi của giá trị đang nhập (chuỗi trong ô), hoặc null nếu hợp lệ. */
export function validateNumber(raw: string, row: NumberRow, max: number): string | null {
  const text = raw.trim();
  if (!text) return row.optional || row.threshold ? null : "Nhập một giá trị.";
  const value = Number(text);
  if (!Number.isFinite(value)) return "Giá trị phải là số.";
  if (row.integer && !Number.isInteger(value)) return "Giá trị phải là số nguyên.";
  if (value < row.min || value > max) return `Giá trị phải trong khoảng ${row.min}–${max}.`;
  return null;
}
