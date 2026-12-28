import type { ExperimentConfig } from "@/api/types";

type FlagKey =
  | "normalization_enabled"
  | "follow_up_rewrite_enabled"
  | "query_correction_enabled"
  | "query_rewrite_use_llm"
  | "multi_query_enabled"
  | "multi_query_use_llm"
  | "query_decomposition_enabled"
  | "reranker_enabled"
  | "cache_enabled"
  | "audience_priority_enabled"
  | "audience_context_enabled"
  | "official_priority_enabled"
  | "graph_curriculum_enabled"
  | "graph_regulation_enabled"
  | "graph_aggregate_enabled";
type ChoiceKey = "retrieval_mode";

export type ConfigRow =
  | { kind: "flag"; key: FlagKey; label: string; name: string; component: string; note?: string }
  | {
      kind: "choice";
      key: ChoiceKey;
      label: string;
      name: string;
      component: string;
      note?: string;
      // `requires`: lựa chọn chỉ hiện khi cờ đó bật.
      options: Array<{ value: string; label: string; requires?: FlagKey }>;
    };

// Bảng 2.25: cờ, giá trị, thành phần chịu tác động.
export const CONFIG_ROWS: ConfigRow[] = [
  { kind: "flag", key: "normalization_enabled", label: "Xử lý câu không dấu, viết tắt", name: "NORMALIZATION_ENABLED", component: "bộ chuẩn hóa" },
  { kind: "flag", key: "follow_up_rewrite_enabled", label: "Viết lại câu hỏi nối tiếp", name: "FOLLOW_UP_REWRITE_ENABLED", component: "bộ viết lại câu hỏi" },
  // Bước LLM trước truy xuất: dùng mô hình và mức suy luận chọn ở thẻ "Mô hình xử lý truy vấn" (tab Mô hình).
  {
    kind: "flag",
    key: "query_correction_enabled",
    label: "Sửa chính tả câu hỏi bằng LLM",
    name: "QUERY_CORRECTION_ENABLED",
    component: "bộ sửa câu hỏi",
    note: "Mỗi câu hỏi thêm một lần gọi LLM.",
  },
  {
    kind: "flag",
    key: "query_rewrite_use_llm",
    label: "Viết lại truy vấn bằng LLM",
    name: "QUERY_REWRITE_USE_LLM",
    component: "bộ viết lại câu hỏi",
    note: "Tắt thì viết lại theo luật. Mỗi câu hỏi thêm một lần gọi LLM.",
  },
  { kind: "flag", key: "multi_query_enabled", label: "Tạo nhiều truy vấn", name: "MULTI_QUERY_ENABLED", component: "bộ tạo nhiều truy vấn" },
  {
    kind: "flag",
    key: "multi_query_use_llm",
    label: "Tạo nhiều truy vấn bằng LLM",
    name: "MULTI_QUERY_USE_LLM",
    component: "bộ tạo nhiều truy vấn",
    note: "Chỉ có tác dụng khi bật Tạo nhiều truy vấn. Tắt thì tạo biến thể theo luật.",
  },
  {
    kind: "flag",
    key: "query_decomposition_enabled",
    label: "Tách câu hỏi nhiều ý",
    name: "QUERY_DECOMPOSITION_ENABLED",
    component: "bộ phân rã câu hỏi",
    note: "Tách câu ghép nhiều ý thành các truy vấn con, truy xuất và xếp hạng riêng từng ý. Bật thì câu đã tách bỏ qua Tạo nhiều truy vấn. Mỗi câu hỏi thêm một lần gọi LLM.",
  },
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
    kind: "flag",
    key: "audience_priority_enabled",
    label: "Ưu tiên đúng khóa, ngành",
    name: "AUDIENCE_PRIORITY_ENABLED",
    component: "bộ truy xuất",
    note: "Đoạn khớp khóa, ngành của sinh viên (hoặc áp dụng chung) đứng trước đoạn của khóa, ngành khác; không bỏ đoạn nào. Kho chưa khai báo đối tượng thì không đổi kết quả.",
  },
  {
    kind: "flag",
    key: "audience_context_enabled",
    label: "Nêu đối tượng áp dụng trong ngữ cảnh",
    name: "AUDIENCE_CONTEXT_ENABLED",
    component: "bộ tạo prompt",
    note: "Prompt nêu tên văn bản, ngày ban hành, đối tượng áp dụng của từng đoạn và hồ sơ sinh viên để LLM chọn trường hợp phù hợp.",
  },
  {
    kind: "flag",
    key: "official_priority_enabled",
    label: "Ưu tiên văn bản chính thức",
    name: "OFFICIAL_PRIORITY_ENABLED",
    component: "bộ truy xuất",
    note: "Đoạn từ văn bản chính thức đứng trước đoạn không chính thức cùng mức liên quan; không bỏ đoạn nào.",
  },
  {
    kind: "flag",
    key: "graph_curriculum_enabled",
    label: "Đồ thị chương trình đào tạo",
    name: "GRAPH_CURRICULUM_ENABLED",
    component: "đồ thị tri thức",
    note: "Trả lời câu về học phần, tín chỉ, chương trình bằng danh sách lấy từ Neo4j. Câu có dấu hiệu hỏi chương trình thêm một lần gọi LLM. Neo4j không chạy thì câu hỏi đi luồng thường.",
  },
  {
    kind: "flag",
    key: "graph_regulation_enabled",
    label: "Đồ thị quy chế",
    name: "GRAPH_REGULATION_ENABLED",
    component: "đồ thị tri thức",
    note: "Thêm tối đa hai đoạn liên quan qua đồ thị cho câu hỏi quy chế nhiều bước. Không gọi thêm LLM.",
  },
  {
    kind: "flag",
    key: "graph_aggregate_enabled",
    label: "Đồ thị cho câu tổng hợp",
    name: "GRAPH_AGGREGATE_ENABLED",
    component: "đồ thị tri thức",
    note: "Câu hỏi dạng liệt kê, tổng hợp về quy chế được gom đoạn qua đồ thị, tối đa 12 đoạn.",
  },
];

type ChoiceOption = Extract<ConfigRow, { kind: "choice" }>["options"][number];

/** Lựa chọn còn hiện: bỏ lựa chọn có cờ `requires` đang tắt. */
export function visibleOptions(options: ChoiceOption[], config: ExperimentConfig): ChoiceOption[] {
  return options.filter((option) => !option.requires || config[option.requires]);
}

/** Tắt cờ mà lựa chọn đang chọn phụ thuộc vào thì về lựa chọn đầu tiên còn hiện (như backend). */
export function resetChoicesMissingFlag(config: ExperimentConfig): ExperimentConfig {
  let next = config;
  for (const row of CONFIG_ROWS) {
    if (row.kind !== "choice") continue;
    const visible = visibleOptions(row.options, next);
    if (visible.length && !visible.some((option) => option.value === next[row.key])) {
      next = { ...next, [row.key]: visible[0].value } as ExperimentConfig;
    }
  }
  return next;
}

export const MODEL_KINDS = [
  { kind: "llm", label: "LLM" },
  { kind: "embedding", label: "Mô hình nhúng" },
  { kind: "reranker", label: "Xếp hạng lại" },
] as const;
