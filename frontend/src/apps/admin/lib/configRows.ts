type FlagKey = "normalization_enabled" | "follow_up_rewrite_enabled" | "reranker_enabled" | "cache_enabled";
type ChoiceKey = "retrieval_mode" | "chunk_strategy";

/** Giá trị Select của mục "dùng cấu hình mặc định" (Radix Select không nhận chuỗi rỗng). */
export const DEFAULT_MODEL = "__default__";

export type ConfigRow =
  | { kind: "flag"; key: FlagKey; label: string; name: string; component: string; note?: string }
  | {
      kind: "choice";
      key: ChoiceKey;
      label: string;
      name: string;
      component: string;
      note?: string;
      options: Array<{ value: string; label: string }>;
    };

// Bảng 2.25: cờ, giá trị, thành phần chịu tác động.
export const CONFIG_ROWS: ConfigRow[] = [
  { kind: "flag", key: "normalization_enabled", label: "Xử lý câu không dấu, viết tắt", name: "NORMALIZATION_ENABLED", component: "bộ chuẩn hóa" },
  { kind: "flag", key: "follow_up_rewrite_enabled", label: "Viết lại câu hỏi nối tiếp", name: "FOLLOW_UP_REWRITE_ENABLED", component: "bộ viết lại câu hỏi" },
  {
    kind: "choice",
    key: "retrieval_mode",
    label: "Chế độ truy xuất",
    name: "RETRIEVAL_MODE",
    component: "bộ truy xuất lai",
    options: [
      { value: "vector", label: "Vector" },
      { value: "bm25", label: "BM25" },
      { value: "hybrid", label: "Lai" },
    ],
  },
  { kind: "flag", key: "reranker_enabled", label: "Xếp hạng lại", name: "RERANKER_ENABLED", component: "bộ xếp hạng lại" },
  { kind: "flag", key: "cache_enabled", label: "Bộ nhớ đệm", name: "CACHE_ENABLED", component: "bộ nhớ đệm" },
  {
    kind: "choice",
    key: "chunk_strategy",
    label: "Cách chia đoạn",
    name: "CHUNK_STRATEGY",
    component: "bộ đoạn được truy xuất",
    note: "Chưa có tác dụng, đang chờ bộ đoạn chia cố định",
    options: [
      { value: "fixed", label: "Cố định" },
      { value: "legal", label: "Theo Điều, Khoản" },
    ],
  },
];

export const MODEL_KINDS = [
  { kind: "llm", label: "LLM" },
  { kind: "embedding", label: "Mô hình nhúng" },
  { kind: "reranker", label: "Xếp hạng lại" },
] as const;
