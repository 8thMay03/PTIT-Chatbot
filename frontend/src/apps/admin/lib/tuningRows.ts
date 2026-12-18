import type { TuningBlock, TuningConfig } from "@/api/types";

/**
 * Cờ điều khiển một ô hay một nhóm: khi cờ tắt, ô mờ đi kèm lý do nhưng vẫn sửa và lưu được.
 * `memory` đọc giá trị đang nhập ở tab này; ba cờ còn lại đọc GET /config (tab Chatbot).
 */
export type TuningDependency = "memory" | "multi_query" | "decomposition" | "reranker";

interface RowBase {
  block: TuningBlock;
  key: string;
  label: string;
  /** Tên biến `.env` tương ứng. */
  name: string;
  /** Ghi chú hiện dưới ô: tối đa một câu. */
  note?: string;
  /** Giải thích dài, mở bằng nút ⓘ; đoạn trong dấu `…` hiện dạng mã. */
  detail?: string;
  /** Chip cạnh nhãn, vd. thời điểm áp dụng. */
  chip?: string;
  requires?: TuningDependency;
}

export interface NumberRow extends RowBase {
  kind: "number";
  min: number;
  max: number;
  step: number;
  integer?: boolean;
  /** Ô trống gửi `null`. */
  optional?: boolean;
  /** Ngưỡng căn cứ có bảng hiệu chỉnh: hiện nguồn, ô trống = bỏ ghi đè (về bảng hiệu chỉnh). */
  threshold?: "vector" | "rerank";
  /** Chỉ hiện khi reranker đang dùng provider `heuristic`. */
  heuristicOnly?: boolean;
  /**
   * Khoá (`rowId`) của ô ngưỡng mà ô này phải thấp hơn. Giá trị đang nhập không thấp hơn ngưỡng có
   * hiệu lực của ô đó (ô trống thì giá trị hiệu chỉnh) thì cảnh báo, không chặn lưu.
   */
  belowRow?: string;
}

export interface FlagRow extends RowBase {
  kind: "flag";
}

export interface ChoiceOption {
  value: string;
  label: string;
  /** `rowId` của cờ trong cùng form; tắt cờ thì ẩn lựa chọn này. */
  requires?: string;
}

export interface ChoiceRow extends RowBase {
  kind: "choice";
  options: ChoiceOption[];
}

export type TuningRow = NumberRow | FlagRow | ChoiceRow;

export interface TuningSection {
  id: string;
  title: string;
  description: string;
  rows: TuningRow[];
  /** Cả nhóm mờ đi khi cờ này tắt. */
  requires?: TuningDependency;
  /** Chip "Mô hình: <provider>" cạnh tiêu đề khi reranker không dùng `heuristic`. */
  providerChip?: boolean;
  /** Cuối thẻ có danh sách tham số chia đoạn chỉ đọc (CHUNK_ROWS). */
  readOnlyChunking?: boolean;
}

/** Khoá "<khối>.<khóa>" như trong `tuning_defaults`. */
export const rowId = (row: Pick<RowBase, "block" | "key">) => `${row.block}.${row.key}`;

// Thứ tự nhóm theo luồng một lượt chat. Miền giá trị khớp TUNABLE_RANGES (trường mới) và cách kẹp
// hiện có (trường cũ) ở backend.
export const TUNING_SECTIONS: TuningSection[] = [
  {
    id: "conversation",
    title: "Hội thoại",
    description: "Lịch sử đưa vào khi viết lại câu hỏi nối tiếp và sinh câu trả lời",
    rows: [
      { kind: "flag", block: "conversation", key: "memory_enabled", label: "Dùng lịch sử hội thoại", name: "CONVERSATION_MEMORY_ENABLED" },
      {
        kind: "number",
        block: "conversation",
        key: "max_messages",
        label: "Số tin nhắn tối đa",
        name: "CONVERSATION_MEMORY_MAX_MESSAGES",
        min: 0,
        max: 50,
        step: 1,
        integer: true,
        requires: "memory",
      },
      {
        kind: "number",
        block: "conversation",
        key: "max_chars",
        label: "Số ký tự tối đa",
        name: "CONVERSATION_MEMORY_MAX_CHARS",
        min: 0,
        max: 50000,
        step: 100,
        integer: true,
        requires: "memory",
      },
    ],
  },
  {
    id: "query",
    title: "Truy vấn",
    description: "Áp dụng khi bật các cờ tương ứng ở tab Chatbot",
    rows: [
      {
        kind: "number",
        block: "retrieval",
        key: "multi_query_count",
        label: "Số biến thể truy vấn",
        name: "MULTI_QUERY_COUNT",
        min: 1,
        max: 8,
        step: 1,
        integer: true,
        requires: "multi_query",
      },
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
        requires: "decomposition",
      },
    ],
  },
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
        note: "Để trống thì dùng trọng số vector ở trên.",
        detail: "Dùng khi câu hỏi gõ thiếu dấu và BM25 xếp theo chỉ mục bỏ dấu.",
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
        note: "Từ ghép như \"học phần\" được tính là một từ thay vì hai từ rời.",
        detail: "Tắt thì BM25 tách theo khoảng trắng, dùng để so với RAG cơ bản.",
      },
    ],
  },
  {
    id: "reranker",
    title: "Xếp hạng lại",
    description: "Mô hình xếp hạng lại chọn ở tab Mô hình",
    requires: "reranker",
    providerChip: true,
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
    title: "Ngưỡng căn cứ và phạm vi",
    description: "Đoạn đứng đầu phải đạt mọi ngưỡng căn cứ đang bật; không đạt thì chatbot trả câu không đủ căn cứ",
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
        label: "Ngưỡng căn cứ: BM25 chuẩn hóa",
        name: "RETRIEVAL_MIN_BM25_NORM_SCORE",
        min: 0,
        max: 1,
        step: 0.01,
      },
      {
        kind: "number",
        block: "guardrails",
        key: "min_bm25_folded_norm_score",
        label: "Ngưỡng căn cứ: BM25 cho câu thiếu dấu",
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
        label: "Ngưỡng căn cứ: cosine vector",
        name: "RETRIEVAL_MIN_VECTOR_SCORE",
        min: -1,
        max: 1,
        step: 0.01,
        threshold: "vector",
        detail:
          "Để trống thì dùng bảng hiệu chỉnh theo mô hình nhúng. Đo lại ngưỡng trên bộ câu hỏi đánh giá bằng `python -m evaluation.confidence --sweep`.",
      },
      {
        kind: "number",
        block: "guardrails",
        key: "min_group_vector_score",
        label: "Ngưỡng chọn nhóm",
        name: "RETRIEVAL_MIN_GROUP_VECTOR_SCORE",
        min: 0,
        max: 1,
        step: 0.01,
        belowRow: "guardrails.min_vector_score",
        note: "Chọn phòng ban nêu trong câu không đủ căn cứ; phải thấp hơn ngưỡng căn cứ cosine.",
        detail:
          "Câu không đủ căn cứ: đoạn đứng đầu (đã xếp hạng lại) đạt ngưỡng này thì chỉ phòng ban của nhóm tri thức chứa đoạn đó, không thì chỉ nhóm mặc định. Phải thấp hơn ngưỡng căn cứ cosine, nếu không nhánh này không bao giờ chạy.",
      },
      {
        kind: "number",
        block: "guardrails",
        key: "min_rerank_score",
        label: "Ngưỡng căn cứ: điểm xếp hạng lại",
        name: "RETRIEVAL_MIN_RERANK_SCORE",
        min: -20,
        max: 20,
        step: 0.01,
        threshold: "rerank",
        requires: "reranker",
        detail:
          "Mỗi mô hình xếp hạng lại cho điểm theo thang riêng; bảng hiệu chỉnh chỉ có cho cross-encoder. Với mô hình khác, đo bằng `python -m evaluation.confidence --sweep` rồi nhập ngưỡng.",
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
        note: "Tính cả viết lại câu hỏi, tạo truy vấn và sinh câu trả lời.",
        detail:
          "Phải dưới thời gian chờ 300 giây của proxy. Hết hạn thì các lần gọi còn lại bị cắt, kể cả khi thời gian chờ × số lần thử lại dài hơn.",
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
      {
        kind: "flag",
        block: "answer",
        key: "related_check_enabled",
        label: "Chạy thử câu hỏi liên quan",
        name: "RELATED_CHECK_ENABLED",
        note: "Chỉ hiện câu hỏi liên quan đã chạy thử và trả lời được.",
        detail: "Mỗi câu trả lời tốn thêm tối đa số câu hỏi liên quan lần chạy. Tắt thì không hiện câu hỏi liên quan nào.",
      },
      { kind: "number", block: "answer", key: "cache_ttl_days", label: "Thời hạn bộ nhớ đệm (ngày)", name: "CACHE_TTL_DAYS", min: 1, max: 90, step: 1, integer: true },
      {
        kind: "flag",
        block: "answer",
        key: "advisory_enabled",
        label: "Khuyến cáo đối chiếu văn bản gốc",
        name: "ADVISORY_ENABLED",
        note: "Nối một câu khuyến cáo khi câu hỏi chạm học phí, hạn nộp, điều kiện tốt nghiệp…",
        detail: "Câu không đủ căn cứ và câu ngoài phạm vi không kèm khuyến cáo.",
      },
    ],
  },
  {
    id: "ingest",
    title: "Nạp tài liệu",
    description: "Chiến lược chia đoạn, bộ đoạn cố định và nhận diện bản scan khi nạp tài liệu",
    readOnlyChunking: true,
    rows: [
      {
        kind: "choice",
        block: "chunking",
        key: "chunk_strategy",
        label: "Cách chia đoạn",
        name: "CHUNK_STRATEGY",
        note: "Lựa chọn Cố định chỉ có khi bật Bộ đoạn chia cố định.",
        options: [
          { value: "fixed", label: "Cố định", requires: "chunking.fixed_chunks_enabled" },
          { value: "legal", label: "Theo Điều, Khoản" },
        ],
      },
      {
        kind: "flag",
        block: "chunking",
        key: "fixed_chunks_enabled",
        label: "Bộ đoạn chia cố định",
        name: "FIXED_CHUNKS_ENABLED",
        note: "Đường cơ sở thực nghiệm. Tắt thì Cách chia đoạn về Theo Điều, Khoản.",
        detail:
          "Bật cờ chưa tạo đoạn: chạy `python -m scripts.backfill_chunks --apply` hoặc chia lại đoạn toàn kho. Tắt thì chỉ sinh bộ `legal` và Cách chia đoạn về Theo Điều, Khoản.",
      },
      {
        kind: "flag",
        block: "chunking",
        key: "scan_detection_enabled",
        label: "Tự nhận diện bản scan",
        name: "SCAN_DETECTION_ENABLED",
        chip: "Áp dụng ở lần nạp sau",
        note: "PDF ít chữ được đánh dấu là bản scan và parse bằng OCR.",
        detail:
          "PDF ít chữ bị đánh dấu là bản scan và bật OCR cho riêng lượt parse. Tắt thì tài liệu giữ cờ đang có và parse theo công tắc OCR chung. Áp dụng ở lần parse sau.",
      },
    ],
  },
];

export const TUNING_ROWS: TuningRow[] = TUNING_SECTIONS.flatMap((section) => section.rows);

/** Lựa chọn còn hiện của một dòng `choice`: bỏ lựa chọn có cờ `requires` đang tắt trong form. */
export function visibleChoiceOptions(row: ChoiceRow, form: Record<string, string | boolean>): ChoiceOption[] {
  return row.options.filter((option) => !option.requires || Boolean(form[option.requires]));
}

/** Tắt cờ mà một lựa chọn đang chọn phụ thuộc vào thì quay về lựa chọn đầu tiên còn hiện (như backend). */
export function resetTuningChoicesMissingFlag(form: Record<string, string | boolean>): Record<string, string | boolean> {
  let next = form;
  for (const row of TUNING_ROWS) {
    if (row.kind !== "choice") continue;
    const id = rowId(row);
    const visible = visibleChoiceOptions(row, next);
    if (visible.length && !visible.some((option) => option.value === next[id])) {
      next = { ...next, [id]: visible[0].value };
    }
  }
  return next;
}

/** Các trường chia đoạn chỉ đọc (không nằm trong khối chỉnh được ở tab Tham số). */
type ChunkKey = Exclude<
  keyof TuningConfig["chunking"],
  "applies" | "scan_detection_enabled" | "chunk_strategy" | "fixed_chunks_enabled"
>;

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
export function rowValue(config: TuningConfig, row: TuningRow): string | number | boolean | null {
  const block = config[row.block] as Record<string, unknown>;
  return (block[row.key] ?? null) as string | number | boolean | null;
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
