import type { TuningBlock, TuningConfig } from "@/api/types";

/**
 * Cờ điều khiển một ô: khi cờ tắt, ô mờ đi kèm lý do nhưng vẫn sửa và lưu được. `memory` đọc giá
 * trị đang nhập ở tab này; `reranker` đọc GET /config (tab Chatbot).
 */
export type TuningDependency = "memory" | "reranker";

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
  /** Ngưỡng căn cứ có bảng hiệu chỉnh: hiện nguồn, ô trống = bỏ ghi đè (về bảng hiệu chỉnh). */
  threshold?: "vector" | "rerank";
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

// Tab dành cho admin vận hành: chỉ các ô có tác động rõ. Tham số thực nghiệm (trọng số hybrid,
// trọng số heuristic, ngưỡng BM25, chia đoạn...) chỉ đặt trong `.env`. Thứ tự nhóm theo luồng một
// lượt chat; miền giá trị khớp TUNABLE_RANGES (trường mới) và cách kẹp hiện có (trường cũ) ở backend.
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
    ],
  },
  {
    id: "retrieval",
    title: "Truy xuất và căn cứ",
    description:
      "Số đoạn đưa vào ngữ cảnh và các ngưỡng căn cứ; đoạn đứng đầu không đạt mọi ngưỡng đang bật thì chatbot trả câu không đủ căn cứ",
    rows: [
      { kind: "number", block: "retrieval", key: "top_k", label: "Số đoạn đưa vào ngữ cảnh", name: "RETRIEVAL_DEFAULT_TOP_K", min: 1, max: 20, step: 1, integer: true },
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
    description: "Gọi LLM, câu hỏi liên quan và bộ nhớ đệm câu trả lời",
    rows: [
      { kind: "number", block: "llm", key: "temperature", label: "Temperature", name: "LLM_TEMPERATURE", min: 0, max: 2, step: 0.1 },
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
    description: "Áp dụng khi trích xuất tài liệu, không ảnh hưởng tài liệu đã nạp",
    rows: [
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
  if (!text) return row.threshold ? null : "Nhập một giá trị.";
  const value = Number(text);
  if (!Number.isFinite(value)) return "Giá trị phải là số.";
  if (row.integer && !Number.isInteger(value)) return "Giá trị phải là số nguyên.";
  if (value < row.min || value > max) return `Giá trị phải trong khoảng ${row.min}–${max}.`;
  return null;
}
