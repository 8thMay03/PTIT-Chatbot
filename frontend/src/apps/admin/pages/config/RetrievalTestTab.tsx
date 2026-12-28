import { createContext, useContext, useEffect, useId, useRef, useState, type KeyboardEvent, type ReactNode } from "react";
import { ArrowDown, ArrowUp, Loader2, Play } from "lucide-react";
import { ErrorAlert } from "@/components/common";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Label } from "@/components/ui/label";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { Sheet, SheetContent, SheetDescription, SheetHeader, SheetTitle } from "@/components/ui/sheet";
import { Switch } from "@/components/ui/switch";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { Textarea } from "@/components/ui/textarea";
import { retrieval as retrievalApi } from "@/api/admin";
import { errorMessage, isAbortError } from "@/api/errors";
import type {
  CurriculumGraphTrace,
  GraphRelation,
  RegulationGraphTrace,
  RegulationPath,
  RetrievalGateThresholds,
  RetrievalPipeline,
  RetrievalTestChunk,
  RetrievalTestResult,
  RetrievalTestSource,
  RetrievalTraceEvent,
} from "@/api/types";
import { useGroups } from "@/apps/admin/hooks/useGroups";
import { navigate, paths } from "@/apps/admin/lib/nav";

const ALL_GROUPS = "__all__";

type RunMode = RetrievalPipeline | "compare";

const RUN_MODES: Array<{ value: RunMode; label: string }> = [
  { value: "improved", label: "RAG cải tiến (cấu hình đã lưu)" },
  { value: "basic", label: "RAG cơ bản (chỉ vector)" },
  { value: "compare", label: "So sánh cơ bản và cải tiến" },
];

const PIPELINE_TITLE: Record<RetrievalPipeline, string> = {
  improved: "RAG cải tiến",
  basic: "RAG cơ bản",
};

const REASON_COPY: Record<string, string> = {
  passed: "Mọi tín hiệu đang dùng đều đạt ngưỡng nên chatbot sẽ gọi mô hình trả lời.",
  passed_uncalibrated_model:
    "Các tín hiệu đang dùng đều đạt ngưỡng; mô hình nhúng chưa hiệu chỉnh nên bỏ qua tín hiệu ngữ nghĩa.",
  graph_match: "Khớp đồ thị chương trình đào tạo nên trả lời bằng danh sách dựng sẵn, không xét ngưỡng căn cứ.",
  no_context: "Không tìm thấy đoạn tài liệu nào phù hợp nên chatbot sẽ từ chối.",
  below_bm25_norm: "Độ khớp từ khóa của đoạn tốt nhất thấp hơn ngưỡng nên chatbot sẽ từ chối.",
  below_vector: "Độ tương đồng ngữ nghĩa của đoạn tốt nhất thấp hơn ngưỡng nên chatbot sẽ từ chối.",
  below_rerank: "Điểm xếp hạng lại của đoạn tốt nhất thấp hơn ngưỡng nên chatbot sẽ từ chối.",
};

/** Vì sao đồ thị không trả lời câu này; câu đi tiếp luồng truy xuất thường. */
const GRAPH_REASON: Record<string, string> = {
  disabled: "Đồ thị chương trình đào tạo đang tắt.",
  no_rule_match: "Câu hỏi không thuộc dạng tra cứu chương trình đào tạo.",
  no_known_name: "Câu hỏi không nhắc tới học phần, ngành hay chương trình nào có trong đồ thị.",
  no_template: "Câu hỏi không khớp mẫu câu nào của đồ thị.",
  invalid_route: "Mô hình ngôn ngữ không chọn được mẫu câu hợp lệ.",
  wrong_parameters: "Câu hỏi thiếu tên chương trình hoặc học phần mà mẫu câu cần.",
  unknown_course: "Không nhận ra tên học phần trong đồ thị.",
  ambiguous_course: "Tên học phần viết không dấu khớp nhiều học phần khác nhau.",
  unknown_programme: "Không nhận ra tên ngành hoặc chương trình trong đồ thị.",
  unknown_specialisation: "Chương trình này không có chuyên ngành được hỏi.",
  no_rows: "Đồ thị không có kết quả cho câu hỏi này.",
  no_valid_chunk: "Có kết quả nhưng đoạn gốc không còn dùng được (tài liệu đã xóa, bị thay, hết hạn hoặc nhóm đang tắt).",
  stale_rows: "Một phần đoạn gốc đã đổi hoặc không còn dùng được nên không trả lời thiếu.",
  llm_not_configured: "Chưa cấu hình mô hình xử lý truy vấn.",
  skipped_budget: "Lượt hỏi không còn đủ thời gian để tra đồ thị.",
};

/** Lỗi thật sự của đồ thị, khác với việc câu hỏi không khớp. */
const REGULATION_REASON: Record<string, string> = {
  disabled: "Đồ thị quy chế đang tắt.",
  weak_context: "Các đoạn đã chọn chưa đủ căn cứ nên không thêm đoạn; đồ thị không cứu câu thiếu căn cứ.",
  no_entity: "Các đoạn đã chọn không có quan hệ nào trong đồ thị quy chế.",
  no_related_chunk: "Không có đoạn liên quan nào dùng được.",
  no_known_name: "Câu tổng hợp không nhắc tới thực thể nào có trong đồ thị quy chế.",
  not_aggregate: "Câu hỏi không phải dạng tổng hợp.",
  no_room: "Đã đủ số đoạn tối đa.",
};
const GRAPH_ERROR: Record<string, string> = {
  timeout: "Đồ thị trả lời quá thời gian cho phép.",
  graph_error: "Neo4j không chạy hoặc trả lỗi.",
  graph_cooldown: "Neo4j vừa lỗi nên tạm bỏ qua trong 30 giây.",
  not_configured: "Chưa cấu hình địa chỉ hoặc mật khẩu Neo4j.",
  llm_error: "Mô hình ngôn ngữ lỗi khi chọn mẫu câu.",
  internal_error: "Lỗi khi tra đồ thị; xem nhật ký backend.",
  no_session: "Không mở được cơ sở dữ liệu để kiểm tra đoạn gốc.",
};

const GRAPH_TEMPLATE: Record<string, string> = {
  hoc_phan_cua_chuong_trinh: "Học phần của một chương trình",
  chuong_trinh_co_hoc_phan: "Chương trình nào có học phần",
  hoc_phan_chung: "Học phần chung của hai chương trình",
  hoc_phan_khac_nhau: "Học phần khác nhau giữa hai chương trình",
  hoc_ky_tin_chi_cua_hoc_phan: "Học kỳ và tín chỉ của học phần",
  tong_theo_hoc_ky: "Tổng tín chỉ, số học phần",
};

const SIGNALS: Array<{ key: string; label: string; threshold: keyof RetrievalGateThresholds }> = [
  { key: "bm25_norm", label: "Độ khớp từ khóa", threshold: "min_bm25_norm_score" },
  { key: "bm25_folded_norm", label: "Độ khớp từ khóa (không dấu)", threshold: "min_bm25_folded_norm_score" },
  { key: "vector", label: "Độ tương đồng ngữ nghĩa", threshold: "min_vector_score" },
  { key: "rerank", label: "Điểm xếp hạng lại", threshold: "min_rerank_score" },
];

const ANSWER_STATUS: Record<string, { label: string; tone: "default" | "destructive" | "outline" }> = {
  answered: { label: "Đã trả lời, trích dẫn hợp lệ", tone: "default" },
  no_context: { label: "Từ chối: thiếu căn cứ", tone: "destructive" },
  out_of_scope: { label: "Chặn: ngoài phạm vi", tone: "destructive" },
  injection: { label: "Chặn: chèn lệnh", tone: "destructive" },
  unchecked: { label: "Trả lời, không kiểm trích dẫn", tone: "outline" },
};

const score = (value: number | null | undefined) => (value === null || value === undefined ? "—" : value.toFixed(3));
const ms = (value: number) => `${value.toLocaleString("vi-VN")} ms`;
const seconds = (value: number) => `${(value / 1000).toLocaleString("vi-VN", { maximumFractionDigits: 1 })} s`;
const chunkKey = (chunk: RetrievalTestChunk) => chunk.parent_id ?? chunk.chunk_id ?? `rank-${chunk.rank}`;

function SignalTable({ signals, thresholds }: { signals: Record<string, number | null>; thresholds: RetrievalGateThresholds }) {
  return (
    <Table>
      <TableHeader>
        <TableRow>
          <TableHead>Tín hiệu</TableHead>
          <TableHead className="text-right">Điểm cao nhất</TableHead>
          <TableHead className="text-right">Ngưỡng</TableHead>
          <TableHead>Kết quả</TableHead>
        </TableRow>
      </TableHeader>
      <TableBody>
        {SIGNALS.map(({ key, label, threshold }) => {
          const limit = thresholds[threshold];
          const value = signals[key];
          let verdict: string;
          if (limit === null || limit === undefined) verdict = "không áp dụng";
          else if (value === null || value === undefined) verdict = "thiếu tín hiệu";
          else verdict = value >= limit ? "đạt" : "không đạt";
          return (
            <TableRow key={key} data-signal={key}>
              <TableCell>{label}</TableCell>
              <TableCell className="text-right tabular-nums">{score(value)}</TableCell>
              <TableCell className="text-right tabular-nums">{score(limit)}</TableCell>
              <TableCell className={verdict === "không đạt" || verdict === "thiếu tín hiệu" ? "text-destructive" : undefined}>
                {verdict}
              </TableCell>
            </TableRow>
          );
        })}
      </TableBody>
    </Table>
  );
}

function MoveBadge({ before, after }: { before: number | undefined; after: number }) {
  if (before === undefined) return <Badge variant="outline">mới</Badge>;
  if (before === after) return <Badge variant="outline">giữ hạng</Badge>;
  const up = before > after;
  return (
    <Badge variant={up ? "default" : "outline"} data-move={up ? "up" : "down"}>
      {up ? <ArrowUp className="size-3" aria-hidden="true" /> : <ArrowDown className="size-3" aria-hidden="true" />}
      từ #{before}
    </Badge>
  );
}

function DocumentLink({ documentId, name }: { documentId?: string | null; name: string }) {
  if (!documentId) return <span className="font-medium">{name}</span>;
  return (
    <a
      href={paths.document(documentId)}
      className="font-medium text-primary hover:underline"
      onClick={(event) => {
        event.preventDefault();
        navigate(paths.document(documentId));
      }}
    >
      {name}
    </a>
  );
}

/** Đoạn được bấm để xem chi tiết, kèm danh sách nó nằm trong và hạng ở bước truy xuất (nếu có). */
interface ChunkDetail {
  chunk: RetrievalTestChunk;
  stage: string;
  before?: { rank: number | undefined };
}

const ChunkDetailContext = createContext<((detail: ChunkDetail) => void) | null>(null);

function ChunkRow({ chunk, stage, before }: { chunk: RetrievalTestChunk; stage: string; before?: { rank: number | undefined } }) {
  const openDetail = useContext(ChunkDetailContext);
  const excerpt = (chunk.evidence_text ?? chunk.text ?? "").replace(/\s+/g, " ").trim();
  return (
    <li data-chunk={chunkKey(chunk)}>
      <button
        type="button"
        aria-haspopup="dialog"
        onClick={() => openDetail?.({ chunk, stage, before })}
        className="block w-full space-y-1 rounded-lg border p-3 text-left text-sm transition-colors [overflow-wrap:anywhere] hover:border-primary/50 hover:bg-muted/40 focus-visible:ring-[3px] focus-visible:ring-ring/50 focus-visible:outline-none"
      >
        <span className="flex flex-wrap items-baseline gap-x-2 gap-y-1">
          <Badge variant="outline">#{chunk.rank}</Badge>
          {before ? <MoveBadge before={before.rank} after={chunk.rank} /> : null}
          <span className="font-medium text-primary">{chunk.source_name || "Văn bản"}</span>
          {chunk.section_path ? <span className="text-muted-foreground">{chunk.section_path}</span> : null}
        </span>
        <span className="flex flex-wrap gap-x-4 text-xs text-muted-foreground tabular-nums">
          <span>Từ khóa {score(chunk.bm25_norm_score)}</span>
          <span>Không dấu {score(chunk.bm25_folded_norm_score)}</span>
          <span>Ngữ nghĩa {score(chunk.vector_score)}</span>
          <span>Xếp hạng lại {score(chunk.rerank_score)}</span>
        </span>
        {excerpt ? (
          <span className="block text-[13px] leading-relaxed text-foreground/80">
            {excerpt.slice(0, 240)}
            {excerpt.length > 240 ? "…" : ""}
          </span>
        ) : null}
      </button>
    </li>
  );
}

const BM25_INDEX_LABEL: Record<string, string> = { accented: "có dấu", folded: "bỏ dấu" };
const AUDIENCE_LABEL: Record<string, string> = {
  match: "Đúng đối tượng",
  general: "Áp dụng chung",
  mismatch: "Khác đối tượng",
};

function DetailSection({ title, children }: { title: string; children: ReactNode }) {
  return (
    <section className="space-y-2">
      <h3 className="text-xs font-medium text-muted-foreground">{title}</h3>
      {children}
    </section>
  );
}

/** Khung bên phải: toàn văn, vị trí và mọi điểm số của một đoạn trong vết. */
function ChunkDetailSheet({ detail, onClose }: { detail: ChunkDetail | null; onClose: () => void }) {
  const chunk = detail?.chunk;
  const text = chunk?.text?.trim() ?? "";
  const evidence = chunk?.evidence_text?.trim() ?? "";
  const hasEvidence = evidence !== "" && evidence !== text;
  const position: Array<[string, ReactNode]> = chunk
    ? [
        ["Mục", chunk.section_path],
        ["Tiêu đề", chunk.heading],
        ["Thứ tự đoạn", chunk.chunk_index],
        ["Đoạn cha", chunk.parent_index],
        ["Đoạn con", chunk.child_index],
        ["Số đoạn con khớp", chunk.matched_child_count],
        ["Mã đoạn", chunk.chunk_id],
        ["Mã đoạn cha", chunk.parent_id],
      ]
    : [];
  const scores: Array<[string, ReactNode]> = chunk
    ? [
        ["Điểm xếp thứ hạng ở danh sách này", score(chunk.score)],
        ["Điểm RRF (trộn BM25 + vector)", score(chunk.rrf_score)],
        ["Ngữ nghĩa (cosine)", score(chunk.vector_score)],
        ["BM25 thô", score(chunk.bm25_score)],
        ["Từ khóa (BM25 chuẩn hóa)", score(chunk.bm25_norm_score)],
        ["Từ khóa không dấu", score(chunk.bm25_folded_norm_score)],
        ["Chỉ mục BM25 quyết định", chunk.bm25_index ? (BM25_INDEX_LABEL[chunk.bm25_index] ?? chunk.bm25_index) : "—"],
        ["Xếp hạng lại", score(chunk.rerank_score)],
        ["Số truy vấn tìm thấy đoạn", chunk.query_hits ?? "—"],
      ]
    : [];
  return (
    <Sheet open={detail !== null} onOpenChange={(open) => (open ? undefined : onClose())}>
      <SheetContent className="w-full overflow-y-auto sm:max-w-xl" data-chunk-detail={chunk ? chunkKey(chunk) : undefined}>
        {chunk && detail ? (
          <>
            <SheetHeader>
              <SheetTitle className="pr-6 [overflow-wrap:anywhere]">{chunk.source_name || "Văn bản"}</SheetTitle>
              <SheetDescription>{detail.stage}</SheetDescription>
            </SheetHeader>
            <div className="space-y-5 px-4 pb-6 text-sm [overflow-wrap:anywhere]">
              <div className="flex flex-wrap items-center gap-2">
                <Badge variant="outline">Hạng #{chunk.rank}</Badge>
                {detail.before ? <MoveBadge before={detail.before.rank} after={chunk.rank} /> : null}
                {chunk.is_official ? <Badge variant="secondary">Văn bản chính thức</Badge> : null}
                {chunk.audience_match ? (
                  <Badge variant="secondary">{AUDIENCE_LABEL[chunk.audience_match] ?? chunk.audience_match}</Badge>
                ) : null}
                {chunk.document_id ? (
                  <Button
                    type="button"
                    variant="outline"
                    size="sm"
                    className="ml-auto"
                    onClick={() => {
                      onClose();
                      navigate(paths.document(chunk.document_id!));
                    }}
                  >
                    Mở tài liệu
                  </Button>
                ) : null}
              </div>

              <DetailSection title="Điểm số">
                <Table>
                  <TableBody>
                    {scores.map(([label, value]) => (
                      <TableRow key={label}>
                        <TableCell className="whitespace-normal">{label}</TableCell>
                        <TableCell className="text-right tabular-nums">{value}</TableCell>
                      </TableRow>
                    ))}
                  </TableBody>
                </Table>
              </DetailSection>

              <DetailSection title="Vị trí trong tài liệu">
                <dl className="grid grid-cols-[auto_1fr] gap-x-4 gap-y-1">
                  {position
                    .filter(([, value]) => value !== undefined && value !== null && value !== "")
                    .map(([label, value]) => (
                      <div key={label} className="contents">
                        <dt className="text-muted-foreground">{label}</dt>
                        <dd className="tabular-nums">{value}</dd>
                      </div>
                    ))}
                </dl>
              </DetailSection>

              {hasEvidence ? (
                <DetailSection title="Đoạn con khớp với câu hỏi">
                  <p className="whitespace-pre-wrap rounded-lg border bg-muted/30 p-3 leading-relaxed" data-chunk-evidence="">
                    {evidence}
                  </p>
                </DetailSection>
              ) : null}

              <DetailSection title={hasEvidence ? "Toàn văn đoạn cha đưa cho LLM" : "Toàn văn đoạn đưa cho LLM"}>
                <p className="whitespace-pre-wrap rounded-lg border p-3 leading-relaxed" data-chunk-text="">
                  {text || evidence || "—"}
                </p>
              </DetailSection>
            </div>
          </>
        ) : null}
      </SheetContent>
    </Sheet>
  );
}

function SourceList({ sources }: { sources: RetrievalTestSource[] }) {
  return (
    <ol className="space-y-1 text-sm [overflow-wrap:anywhere]">
      {sources.map((source) => (
        <li key={source.citation_id} className="flex flex-wrap gap-x-2">
          <span className="tabular-nums text-muted-foreground">[{source.citation_id}]</span>
          <DocumentLink documentId={source.document_id} name={source.source_name} />
          {source.locator || source.section_path ? (
            <span className="text-muted-foreground">{source.locator || source.section_path}</span>
          ) : null}
        </li>
      ))}
    </ol>
  );
}

function AnswerBlock({ result }: { result: RetrievalTestResult }) {
  if (result.answer_error) {
    return <ErrorAlert message={`Mô hình ngôn ngữ lỗi khi sinh câu trả lời: ${result.answer_error}`} />;
  }
  if (result.answer === undefined || result.answer === null) return null;
  const status = result.answer_status ? ANSWER_STATUS[result.answer_status] : undefined;
  const sources = result.sources ?? [];
  return (
    <div className="space-y-2 rounded-lg border bg-muted/30 p-3" data-answer="">
      <div className="flex flex-wrap items-center gap-2">
        <span className="text-xs font-medium text-muted-foreground">Câu trả lời</span>
        {status ? (
          <Badge variant={status.tone} data-answer-status={result.answer_status}>
            {status.label}
          </Badge>
        ) : null}
      </div>
      <p className="whitespace-pre-wrap text-sm leading-relaxed">{result.answer}</p>
      <div className="space-y-1">
        <div className="text-xs font-medium text-muted-foreground">Nguồn trích dẫn ({sources.length})</div>
        {sources.length ? (
          <SourceList sources={sources} />
        ) : (
          <p className="text-sm text-muted-foreground">Không kèm nguồn.</p>
        )}
      </div>
    </div>
  );
}

/** Số quan hệ của đồ thị hiện sẵn; câu liệt kê cả chương trình có thể đi qua vài trăm quan hệ. */
const RELATION_PREVIEW = 8;

function RelationList({ relations, total }: { relations: GraphRelation[]; total: number }) {
  const [expanded, setExpanded] = useState(false);
  const shown = expanded ? relations : relations.slice(0, RELATION_PREVIEW);
  return (
    <div className="space-y-2">
      <ul className="space-y-1.5 text-sm [overflow-wrap:anywhere]" aria-label="Quan hệ đã đi qua">
        {shown.map((item, index) => (
          <li key={`${item.source}-${item.target}-${index}`} className="border-l-2 pl-2.5" data-relation="">
            <span className="font-medium">{item.target}</span>
            <span className="block text-xs text-muted-foreground">
              {item.source}, {item.relation}
            </span>
          </li>
        ))}
      </ul>
      {relations.length > RELATION_PREVIEW ? (
        <Button type="button" variant="ghost" size="sm" onClick={() => setExpanded((value) => !value)}>
          {expanded ? `Thu gọn về ${RELATION_PREVIEW} quan hệ đầu` : `Hiện ${relations.length} quan hệ`}
        </Button>
      ) : null}
      {expanded && total > relations.length ? muted(`Chỉ gửi ${relations.length} trên ${total} quan hệ.`) : null}
    </div>
  );
}

/** Nội dung bước đồ thị: khớp (mẫu, tham số, quan hệ, đoạn gốc), bỏ qua, hoặc lỗi. */
function GraphStepBody({ trace, chunks }: { trace: CurriculumGraphTrace; chunks: RetrievalTestChunk[] }) {
  if (!trace.matched) {
    const failure = GRAPH_ERROR[trace.reason];
    return (
      <p className={failure ? "text-sm text-destructive" : "text-sm text-muted-foreground"} data-graph={failure ? "error" : "skipped"}>
        {failure ?? GRAPH_REASON[trace.reason] ?? `Bỏ qua: ${trace.reason}`}
        {trace.reason === "disabled" ? null : " Câu hỏi đi tiếp luồng truy xuất thường."}
      </p>
    );
  }
  const route = trace.route;
  const rows: Array<[string, string | undefined]> = [
    ["Mẫu câu", route ? (GRAPH_TEMPLATE[route.template] ?? route.template) : undefined],
    ["Chương trình", trace.programmes?.join(", ")],
    ["Học phần", trace.courses?.join(", ")],
    ["Học kỳ", route?.semesters.join(", ")],
    ["Chuyên ngành", route?.specialisation ?? undefined],
    ["Số kết quả", trace.rows === undefined ? undefined : String(trace.rows - (trace.dropped_rows ?? 0))],
    ["Bị loại (đoạn gốc không dùng được)", trace.dropped_rows ? String(trace.dropped_rows) : undefined],
    ["Thời gian truy vấn Neo4j", trace.graph_ms === undefined ? undefined : ms(trace.graph_ms)],
  ];
  return (
    <div className="space-y-3" data-graph="matched">
      <dl className="grid grid-cols-[auto_1fr] gap-x-3 gap-y-1 text-sm [overflow-wrap:anywhere]">
        {rows
          .filter(([, value]) => value)
          .map(([label, value]) => (
            <div key={label} className="contents">
              <dt className="max-w-40 text-muted-foreground">{label}</dt>
              <dd className="min-w-0">{value}</dd>
            </div>
          ))}
      </dl>
      {trace.relations?.length ? <RelationList relations={trace.relations} total={trace.rows ?? 0} /> : null}
      {chunks.length ? (
        <div className="space-y-2" data-list="graph">
          {muted(`${chunks.length} đoạn gốc được trích dẫn.`)}
          <CollapsibleChunks chunks={chunks} stage="Đồ thị chương trình đào tạo, bước 3" unit="đoạn" />
        </div>
      ) : null}
    </div>
  );
}

/** Một quan hệ kèm câu trích nguyên văn ở đoạn chứa nó. */
function PathStep({ relation }: { relation: RegulationPath["to"] }) {
  return (
    <span className="block">
      {relation.source} <span className="text-muted-foreground">{relation.relation}</span> {relation.target}
      {relation.quote ? <span className="block text-xs text-muted-foreground">“{relation.quote}”</span> : null}
    </span>
  );
}

/** Nội dung bước đồ thị quy chế: mỗi đoạn thêm kèm đường đi đoạn cũ → thực thể chung → đoạn mới. */
function RegulationStepBody({ trace, chunks }: { trace: RegulationGraphTrace; chunks: RetrievalTestChunk[] }) {
  if (!trace.added) {
    const failure = GRAPH_ERROR[trace.reason];
    return (
      <p className={failure ? "text-sm text-destructive" : "text-sm text-muted-foreground"} data-graph={failure ? "error" : "skipped"}>
        {failure ?? REGULATION_REASON[trace.reason] ?? `Bỏ qua: ${trace.reason}`}
        {failure ? " Giữ nguyên các đoạn của bước 6." : null}
      </p>
    );
  }
  return (
    <div className="space-y-3" data-graph="matched">
      {muted(
        trace.mode === "gather"
          ? `Câu tổng hợp: gom thêm ${trace.added} đoạn nhắc tới thực thể trong câu hỏi.`
          : `Thêm ${trace.added} đoạn nối với các đoạn ở bước 6 qua thực thể chung.`
      )}
      <ul className="space-y-2 text-sm [overflow-wrap:anywhere]" aria-label="Đường đi trong đồ thị">
        {(trace.paths ?? []).map((path) => (
          <li key={path.chunk_id} className="space-y-1 border-l-2 pl-2.5" data-path={path.chunk_id}>
            <span className="block text-xs text-muted-foreground">
              {path.from ? "Thực thể chung" : "Thực thể trong câu hỏi"}: <span className="font-medium text-foreground">{path.entity}</span>
            </span>
            {path.from ? <PathStep relation={path.from} /> : null}
            <PathStep relation={path.to} />
          </li>
        ))}
      </ul>
      {chunks.length ? (
        <div data-list="regulation">
          <CollapsibleChunks chunks={chunks} stage="Đồ thị quy chế, bước 7" unit="đoạn" />
        </div>
      ) : null}
    </div>
  );
}

/** Số ứng viên trước xếp hạng lại hiện sẵn; phần còn lại mở bằng nút. */
const CANDIDATE_PREVIEW = 5;

function ChunkList({
  chunks,
  stage,
  beforeRank,
}: {
  chunks: RetrievalTestChunk[];
  stage: string;
  beforeRank?: Map<string, number>;
}) {
  return (
    <ul className="space-y-2">
      {chunks.map((chunk) => (
        <ChunkRow
          key={chunkKey(chunk)}
          chunk={chunk}
          stage={stage}
          before={beforeRank ? { rank: beforeRank.get(chunkKey(chunk)) } : undefined}
        />
      ))}
    </ul>
  );
}

function CollapsibleChunks({ chunks, stage, unit }: { chunks: RetrievalTestChunk[]; stage: string; unit: string }) {
  const [expanded, setExpanded] = useState(false);
  const shown = expanded ? chunks : chunks.slice(0, CANDIDATE_PREVIEW);
  return (
    <div className="space-y-2">
      <ChunkList chunks={shown} stage={stage} />
      {chunks.length > CANDIDATE_PREVIEW ? (
        <Button type="button" variant="ghost" size="sm" onClick={() => setExpanded((value) => !value)}>
          {expanded ? `Thu gọn về ${CANDIDATE_PREVIEW} ${unit} đầu` : `Hiện đủ ${chunks.length} ${unit}`}
        </Button>
      ) : null}
    </div>
  );
}

const muted = (text: string) => <p className="text-sm text-muted-foreground">{text}</p>;

/**
 * Tiến độ khi đang nhận stream: thứ tự bước sẽ chạy và các bước đã xong. Kết quả cuối tới thì bỏ
 * tiến độ; `failed` khi stream báo lỗi hoặc đứt giữa chừng.
 */
interface Progress {
  order: string[];
  done: ReadonlySet<string>;
  failed: boolean;
}

interface Run {
  result: RetrievalTestResult;
  progress?: Progress;
}

type StepPhase = "running" | "waiting" | "failed";

const IMPROVED_ORDER = ["guardrail", "query_rewrite", "graph_curriculum", "multi_query", "retrieve", "rerank", "graph_regulation", "gate"];
/** Các bước không chạy khi đồ thị đã trả lời. */
const SKIPPED_BY_GRAPH = ["multi_query", "retrieve", "rerank", "graph_regulation"];
const BASIC_ORDER = ["retrieve"];

function startRun(query: string, pipeline: RetrievalPipeline, generate: boolean): Run {
  const order = [...(pipeline === "basic" ? BASIC_ORDER : IMPROVED_ORDER), ...(generate ? ["generate"] : [])];
  return {
    result: { query, pipeline, strong_context: false, retrieval_debug: {}, timings: [] },
    progress: { order, done: new Set(), failed: false },
  };
}

/** Gộp một event của `/retrieval/test/stream` vào kết quả đang dựng dần. */
function applyTraceEvent(run: Run, event: RetrievalTraceEvent): Run {
  if (event.type === "result") {
    const { type: _type, ...result } = event;
    return { result: { ...result, pipeline: result.pipeline ?? run.result.pipeline } };
  }
  if (event.type !== "step" || !run.progress) return run;
  const detail = event.detail ?? {};
  const debug = { ...run.result.retrieval_debug };
  let result: RetrievalTestResult = { ...run.result, retrieval_debug: debug };
  if (event.elapsed_ms !== undefined && event.step !== "generate" && event.step !== "gate") {
    result.timings = [...(result.timings ?? []), { step: event.step, elapsed_ms: event.elapsed_ms }];
  }
  const finished = new Set([...run.progress.done, event.step]);
  switch (event.step) {
    case "guardrail":
      debug.guardrail = { allowed: detail.allowed !== false, reason: detail.reason as string | undefined };
      break;
    case "query_rewrite":
      debug.rewritten_query = detail.rewritten_query as string | undefined;
      debug.corrected_query = detail.corrected_query as string | undefined;
      debug.query_corrected = detail.query_corrected === true;
      break;
    case "graph_curriculum":
      debug.graph = { curriculum: detail as unknown as CurriculumGraphTrace };
      if (detail.matched === true) SKIPPED_BY_GRAPH.forEach((step) => finished.add(step));
      break;
    case "query_decomposition":
      debug.query_decomposed = detail.decomposed === true;
      debug.sub_queries = detail.sub_queries as string[] | undefined;
      break;
    case "multi_query":
      debug.retrieval_queries = detail.queries as string[] | undefined;
      break;
    case "retrieve":
      debug.retrieved_chunks = detail.retrieved_chunks as RetrievalTestChunk[] | undefined;
      if (detail.selected_chunks) debug.selected_chunks = detail.selected_chunks as RetrievalTestChunk[];
      break;
    case "rerank":
      debug.selected_chunks = detail.selected_chunks as RetrievalTestChunk[] | undefined;
      break;
    case "graph_regulation": {
      const { added_chunks: added, ...regulation } = detail;
      debug.graph = { ...debug.graph, regulation: regulation as unknown as RegulationGraphTrace };
      if (added) debug.selected_chunks = [...(debug.selected_chunks ?? []), ...(added as RetrievalTestChunk[])];
      break;
    }
    case "gate":
      result.strong_context = detail.strong_context === true;
      debug.confidence = detail.confidence as RetrievalTestResult["retrieval_debug"]["confidence"];
      break;
    case "generate":
      result = { ...result, ...(detail as Partial<RetrievalTestResult>), generate_ms: event.elapsed_ms };
      break;
  }
  return { result, progress: { ...run.progress, done: finished } };
}

/** Pha hiển thị của một bước khi đang stream; `undefined` = đã có dữ liệu, hiện bình thường. */
function stepPhase(progress: Progress | undefined, key: string): StepPhase | undefined {
  if (!progress || !progress.order.includes(key) || progress.done.has(key)) return undefined;
  if (progress.failed) return "failed";
  return progress.order.find((item) => !progress.done.has(item)) === key ? "running" : "waiting";
}

/** Một bước của pipeline: số thứ tự, tên, thời gian của chính bước đó và nội dung vết. */
function Step({
  index,
  stepKey,
  title,
  elapsed,
  skipped = false,
  phase,
  children,
}: {
  index: number;
  stepKey: string;
  title: string;
  elapsed?: number;
  skipped?: boolean;
  phase?: StepPhase;
  children?: ReactNode;
}) {
  const dim = skipped || phase !== undefined;
  let body: ReactNode = children;
  if (phase === "running") {
    body = (
      <p className="flex items-center gap-2 text-sm text-muted-foreground">
        <Loader2 className="size-4 animate-spin" aria-hidden="true" />
        Đang chạy…
      </p>
    );
  } else if (phase === "waiting") {
    body = null;
  } else if (phase === "failed") {
    body = muted("Không chạy do lỗi.");
  }
  return (
    <li className="group/step relative pb-5 pl-9 last:pb-0" data-step={stepKey} data-phase={phase ?? "done"}>
      <span
        aria-hidden="true"
        className="absolute top-6 bottom-0 left-[11px] w-px bg-border group-last/step:hidden"
      />
      <span
        className={`absolute top-0 left-0 flex size-6 items-center justify-center rounded-full border text-xs tabular-nums ${
          dim ? "text-muted-foreground" : "border-primary bg-primary text-primary-foreground"
        } ${phase === "running" ? "border-primary" : ""}`}
      >
        {index}
      </span>
      <div className="flex min-h-6 flex-wrap items-baseline gap-x-2">
        <h3 className={`text-sm font-medium ${dim && phase !== "running" ? "text-muted-foreground" : ""}`}>{title}</h3>
        {elapsed !== undefined && phase === undefined ? (
          <span className="ml-auto text-xs tabular-nums text-muted-foreground">{ms(elapsed)}</span>
        ) : null}
      </div>
      {body ? <div className="mt-2 space-y-3">{body}</div> : null}
    </li>
  );
}

function AnswerStep({ index, result, progress }: { index: number; result: RetrievalTestResult; progress?: Progress }) {
  const generated = result.answer !== undefined || result.answer_error !== undefined;
  const phase = stepPhase(progress, "generate");
  const title = phase || !generated || result.llm_called ? "Sinh câu trả lời (LLM)" : "Sinh câu trả lời (không gọi LLM)";
  return (
    <Step index={index} stepKey="generate" title={title} elapsed={result.generate_ms} skipped={!generated} phase={phase}>
      {generated ? <AnswerBlock result={result} /> : muted("Chưa bật Sinh câu trả lời.")}
    </Step>
  );
}

/** Vết của RAG cải tiến, đúng thứ tự pipeline trong ``RagChain.iter_retrieve_context`` rồi sinh câu trả lời. */
function ImprovedSteps({ result, progress }: { result: RetrievalTestResult; progress?: Progress }) {
  const debug = result.retrieval_debug;
  const timing = (...steps: string[]) => {
    const found = (result.timings ?? []).filter((item) => steps.includes(item.step));
    return found.length ? found.reduce((sum, item) => sum + item.elapsed_ms, 0) : undefined;
  };
  const phase = (key: string) => stepPhase(progress, key);
  const blocked = debug.guardrail?.allowed === false;
  const selected = (debug.selected_chunks ?? []).filter((chunk) => !chunk.from_graph);
  const fromGraph = (debug.selected_chunks ?? []).filter((chunk) => chunk.from_graph);
  const regulation = debug.graph?.regulation;
  const retrieved = debug.retrieved_chunks ?? [];
  const reranked = selected.some((chunk) => chunk.rerank_score !== undefined && chunk.rerank_score !== null);
  const queries = debug.sub_queries?.length ? debug.sub_queries : (debug.retrieval_queries ?? []);
  const confidence = debug.confidence;
  const graph = debug.graph?.curriculum;
  const answeredByGraph = graph?.matched === true;
  const notRun = muted("Không chạy vì câu hỏi bị chặn ở bước 1.");
  const notNeeded = muted("Không chạy vì đồ thị đã trả lời ở bước 3.");

  return (
    <ol className="list-none">
      <Step index={1} stepKey="guardrail" title="Kiểm tra phạm vi" elapsed={timing("guardrail")} phase={phase("guardrail")}>
        {blocked ? (
          <p className="text-sm text-destructive">
            Bị chặn ở bước kiểm tra phạm vi/chèn lệnh{debug.guardrail?.reason ? `: ${debug.guardrail.reason}` : ""}.
          </p>
        ) : (
          muted(debug.guardrail?.reason === "disabled" ? "Đang tắt kiểm tra phạm vi." : "Trong phạm vi, cho đi tiếp.")
        )}
      </Step>
      <Step
        index={2}
        stepKey="query_rewrite"
        title="Sửa và viết lại câu"
        elapsed={timing("query_rewrite")}
        skipped={blocked}
        phase={phase("query_rewrite")}
      >
        {blocked ? (
          notRun
        ) : (
          <dl className="grid grid-cols-[auto_1fr] gap-x-3 gap-y-1 text-sm">
            <dt className="text-muted-foreground">Câu gốc</dt>
            <dd>{debug.original_query ?? result.query}</dd>
            {debug.query_corrected && debug.corrected_query ? (
              <>
                <dt className="text-muted-foreground">Sau khi sửa</dt>
                <dd>{debug.corrected_query}</dd>
              </>
            ) : null}
            <dt className="text-muted-foreground">Đã viết lại</dt>
            <dd>{debug.rewritten_query || "—"}</dd>
          </dl>
        )}
      </Step>
      <Step
        index={3}
        stepKey="graph_curriculum"
        title="Tra đồ thị chương trình đào tạo"
        elapsed={timing("graph_curriculum")}
        skipped={blocked || !answeredByGraph}
        phase={phase("graph_curriculum")}
      >
        {blocked ? notRun : <GraphStepBody trace={graph ?? { matched: false, reason: "disabled" }} chunks={answeredByGraph ? selected : []} />}
      </Step>
      <Step
        index={4}
        stepKey="multi_query"
        title={debug.query_decomposed ? "Tách ý" : "Tạo truy vấn"}
        elapsed={timing("query_decomposition", "multi_query")}
        skipped={blocked || answeredByGraph}
        phase={phase("multi_query")}
      >
        {blocked ? (
          notRun
        ) : answeredByGraph ? (
          notNeeded
        ) : queries.length > 1 ? (
          <ul className="list-disc pl-5 text-sm">
            {queries.map((item) => (
              <li key={item}>{item}</li>
            ))}
          </ul>
        ) : (
          muted("Một truy vấn: câu đã viết lại.")
        )}
      </Step>
      <Step
        index={5}
        stepKey="retrieve"
        title="Truy xuất (BM25 + vector)"
        elapsed={timing("retrieve")}
        skipped={blocked || answeredByGraph}
        phase={phase("retrieve")}
      >
        {blocked ? (
          notRun
        ) : answeredByGraph ? (
          notNeeded
        ) : retrieved.length ? (
          <>
            {muted(`${retrieved.length} ứng viên, trộn thứ hạng BM25 và vector bằng RRF. Đây là danh sách trước xếp hạng lại.`)}
            <div data-list="before">
              <CollapsibleChunks chunks={retrieved} stage="RAG cải tiến · bước 5, trước xếp hạng lại" unit="ứng viên" />
            </div>
          </>
        ) : (
          muted("Không tìm thấy đoạn nào.")
        )}
      </Step>
      <Step
        index={6}
        stepKey="rerank"
        title="Xếp hạng lại"
        elapsed={timing("rerank")}
        skipped={blocked || answeredByGraph || !reranked}
        phase={phase("rerank")}
      >
        {blocked ? (
          notRun
        ) : answeredByGraph ? (
          notNeeded
        ) : selected.length ? (
          <div className="space-y-2" data-list="after">
            {muted(
              reranked
                ? `Chấm lại từng cặp câu hỏi và đoạn, giữ ${selected.length} đoạn đưa cho LLM. Nhãn cho biết hạng ở bước 5.`
                : `Đang tắt xếp hạng lại; giữ ${selected.length} đoạn đầu đưa cho LLM.`
            )}
            <ChunkList
              chunks={selected}
              stage="RAG cải tiến · bước 6, sau xếp hạng lại"
              beforeRank={new Map(retrieved.map((chunk) => [chunkKey(chunk), chunk.rank]))}
            />
          </div>
        ) : (
          muted("Không có đoạn nào để xếp hạng.")
        )}
      </Step>
      <Step
        index={7}
        stepKey="graph_regulation"
        title="Thêm đoạn qua đồ thị quy chế"
        elapsed={timing("graph_regulation")}
        skipped={blocked || !regulation?.added}
        phase={phase("graph_regulation")}
      >
        {blocked ? (
          notRun
        ) : answeredByGraph ? (
          notNeeded
        ) : (
          <RegulationStepBody trace={regulation ?? { added: 0, reason: "disabled" }} chunks={fromGraph} />
        )}
      </Step>
      <Step index={8} stepKey="gate" title="Cổng đủ căn cứ" skipped={blocked} phase={phase("gate")}>
        {blocked ? (
          notRun
        ) : confidence ? (
          <>
            <p className="text-sm">{REASON_COPY[confidence.reason] ?? `Lý do: ${confidence.reason}`}</p>
            {fromGraph.length ? muted("Chỉ xét các đoạn ở bước 6, không tính đoạn thêm qua đồ thị.") : null}
            {answeredByGraph ? null : <SignalTable signals={confidence.signals} thresholds={confidence.thresholds} />}
          </>
        ) : null}
      </Step>
      <AnswerStep index={9} result={result} progress={progress} />
    </ol>
  );
}

/** RAG cơ bản theo cùng khung 9 bước để đặt cạnh RAG cải tiến; bước nó không có hiện mờ. */
function BasicSteps({ result, progress }: { result: RetrievalTestResult; progress?: Progress }) {
  const selected = result.retrieval_debug.selected_chunks ?? [];
  const retrieve = (result.timings ?? []).find((item) => item.step === "retrieve");
  const absent = muted("Không có ở RAG cơ bản.");
  return (
    <ol className="list-none">
      <Step index={1} stepKey="guardrail" title="Kiểm tra phạm vi" skipped>
        {absent}
      </Step>
      <Step index={2} stepKey="query_rewrite" title="Sửa và viết lại câu" skipped>
        {muted(`Giữ nguyên câu gốc: ${result.query}`)}
      </Step>
      <Step index={3} stepKey="graph_curriculum" title="Tra đồ thị chương trình đào tạo" skipped>
        {absent}
      </Step>
      <Step index={4} stepKey="multi_query" title="Tạo truy vấn" skipped>
        {absent}
      </Step>
      <Step
        index={5}
        stepKey="retrieve"
        title="Truy xuất (vector)"
        elapsed={retrieve?.elapsed_ms}
        phase={stepPhase(progress, "retrieve")}
      >
        {selected.length ? (
          <div className="space-y-2" data-list="basic">
            {muted(`Nhúng câu gốc, lấy ${selected.length} đoạn gần nhất theo cosine và đưa thẳng cho LLM.`)}
            <ChunkList chunks={selected} stage="RAG cơ bản · bước 5, truy xuất vector" />
          </div>
        ) : (
          muted("Không tìm thấy đoạn nào.")
        )}
      </Step>
      <Step index={6} stepKey="rerank" title="Xếp hạng lại" skipped>
        {absent}
      </Step>
      <Step index={7} stepKey="graph_regulation" title="Thêm đoạn qua đồ thị quy chế" skipped>
        {absent}
      </Step>
      <Step index={8} stepKey="gate" title="Cổng đủ căn cứ" skipped>
        {muted("Không có ở RAG cơ bản: luôn gọi LLM.")}
      </Step>
      <AnswerStep index={9} result={result} progress={progress} />
    </ol>
  );
}

function VerdictBadge({ pipeline, run }: { pipeline: RetrievalPipeline; run: Run }) {
  if (pipeline === "basic") {
    return (
      <Badge variant="outline" data-verdict="always">
        Không có cổng, luôn gọi LLM
      </Badge>
    );
  }
  const { result, progress } = run;
  // Chưa qua cổng thì chưa biết sẽ trả lời hay từ chối.
  if (progress && !progress.done.has("gate")) {
    return progress.failed ? null : (
      <Badge variant="outline" data-verdict="running">
        <Loader2 className="size-3 animate-spin" aria-hidden="true" />
        Đang chạy
      </Badge>
    );
  }
  return (
    <Badge variant={result.strong_context ? "default" : "destructive"} data-verdict={result.strong_context ? "answer" : "refuse"}>
      {result.strong_context ? "Sẽ trả lời" : "Sẽ từ chối"}
    </Badge>
  );
}

function ResultCard({ pipeline, run }: { pipeline: RetrievalPipeline; run?: Run }) {
  const title = PIPELINE_TITLE[pipeline];
  if (!run) {
    return (
      <Card className="py-4" data-pipeline={pipeline}>
        <CardHeader className="pb-1">
          <CardTitle className="text-sm font-medium">{title}</CardTitle>
        </CardHeader>
        <CardContent>{muted("Chờ lượt trước chạy xong.")}</CardContent>
      </Card>
    );
  }
  const { result, progress } = run;
  return (
    <Card className="min-w-0 py-4" data-pipeline={pipeline} aria-busy={progress && !progress.failed ? true : undefined}>
      <CardHeader className="pb-1">
        <div className="flex flex-wrap items-center gap-3">
          <CardTitle className="text-sm font-medium">{title}</CardTitle>
          <VerdictBadge pipeline={pipeline} run={run} />
          {result.total_ms !== undefined ? (
            <span className="ml-auto text-sm tabular-nums text-muted-foreground">{seconds(result.total_ms)}</span>
          ) : null}
        </div>
      </CardHeader>
      <CardContent className="space-y-4">
        {pipeline === "basic" ? (
          <BasicSteps result={result} progress={progress} />
        ) : (
          <ImprovedSteps result={result} progress={progress} />
        )}
        {result.total_ms !== undefined ? (
          <Table>
            <TableBody>
              {result.retrieval_ms !== undefined ? (
                <TableRow>
                  <TableCell className="text-muted-foreground">Tổng truy xuất (bước 1–7)</TableCell>
                  <TableCell className="text-right tabular-nums text-muted-foreground">{ms(result.retrieval_ms)}</TableCell>
                </TableRow>
              ) : null}
              <TableRow data-step="total">
                <TableCell className="font-medium">Tổng thời gian phản hồi</TableCell>
                <TableCell className="text-right font-medium tabular-nums">{ms(result.total_ms)}</TableCell>
              </TableRow>
            </TableBody>
          </Table>
        ) : null}
      </CardContent>
    </Card>
  );
}

/**
 * Tab "Thử câu hỏi": chạy truy xuất với cấu hình đã lưu và cho biết chatbot sẽ trả lời hay từ chối.
 * Có thể chạy RAG cơ bản trên cùng chỉ mục để so sánh, và sinh câu trả lời để xem nguồn trích dẫn
 * cùng thời gian phản hồi trọn lượt. Kết quả hiện dần theo từng bước nhận được qua stream.
 */
export function RetrievalTestTab() {
  const { groups } = useGroups();
  const questionId = useId();
  const groupId = useId();
  const modeId = useId();
  const generateId = useId();
  const [question, setQuestion] = useState("");
  const [group, setGroup] = useState(ALL_GROUPS);
  const [mode, setMode] = useState<RunMode>("improved");
  const [generate, setGenerate] = useState(false);
  const [running, setRunning] = useState(false);
  const [error, setError] = useState("");
  const [pipelines, setPipelines] = useState<RetrievalPipeline[]>([]);
  const [runs, setRuns] = useState<Partial<Record<RetrievalPipeline, Run>>>({});
  const [detail, setDetail] = useState<ChunkDetail | null>(null);
  const controllerRef = useRef<AbortController | null>(null);

  useEffect(() => () => controllerRef.current?.abort(), []);

  const run = async () => {
    const text = question.trim();
    if (!text || running) return;
    controllerRef.current?.abort();
    const controller = new AbortController();
    controllerRef.current = controller;
    // So sánh chạy lần lượt (cơ bản trước) để hai lượt không tranh tài nguyên và làm lệch thời gian đo.
    const order: RetrievalPipeline[] = mode === "compare" ? ["basic", "improved"] : [mode];
    setRunning(true);
    setError("");
    setRuns({});
    setPipelines(order);
    // Lượt đang chạy: closure của publish/fail đọc giá trị mới nhất, không qua state của React.
    const live: { pipeline: RetrievalPipeline; run: Run | null } = { pipeline: order[0], run: null };
    const publish = (next: Run) => {
      const { pipeline } = live;
      live.run = next;
      setRuns((runsNow) => ({ ...runsNow, [pipeline]: next }));
    };
    const fail = (message: string) => {
      if (live.run?.progress) publish({ ...live.run, progress: { ...live.run.progress, failed: true } });
      setError(message);
    };
    try {
      for (const pipeline of order) {
        live.pipeline = pipeline;
        publish(startRun(text, pipeline, generate));
        const events = retrievalApi.testStream(
          text,
          {
            datasetIds: group && group !== ALL_GROUPS ? [group] : undefined,
            pipeline,
            generateAnswer: generate,
          },
          controller.signal
        );
        for await (const event of events) {
          if (controller.signal.aborted) return;
          if (event.type === "error") {
            fail(event.detail);
            return;
          }
          if (live.run) publish(applyTraceEvent(live.run, event));
        }
        if (controller.signal.aborted) return;
        if (live.run?.progress) {
          fail("Kết nối bị ngắt trước khi chạy xong.");
          return;
        }
      }
    } catch (err) {
      if (controller.signal.aborted || isAbortError(err)) return;
      fail(errorMessage(err));
    } finally {
      if (controllerRef.current === controller) {
        controllerRef.current = null;
        setRunning(false);
      }
    }
  };

  const onKeyDown = (event: KeyboardEvent<HTMLTextAreaElement>) => {
    if (event.key === "Enter" && (event.ctrlKey || event.metaKey)) {
      event.preventDefault();
      void run();
    }
  };

  const shown = pipelines.filter((pipeline) => runs[pipeline] || running);

  return (
    <div className="space-y-5">
      <Card className="py-4">
        <CardHeader className="pb-1">
          <CardTitle className="text-sm font-medium">Thử với câu hỏi</CardTitle>
          <p className="text-xs text-muted-foreground">
            RAG cải tiến chạy với cấu hình đã lưu. Đổi ngưỡng ở tab Tham số, lưu rồi chạy lại. Không ghi hội thoại và không dùng bộ nhớ đệm.
          </p>
        </CardHeader>
        <CardContent className="space-y-3">
          <div className="space-y-1.5">
            <Label htmlFor={questionId}>Câu hỏi</Label>
            <Textarea
              id={questionId}
              rows={2}
              value={question}
              onChange={(event) => setQuestion(event.target.value)}
              onKeyDown={onKeyDown}
              placeholder="Ví dụ: học phí một tín chỉ là bao nhiêu"
            />
          </div>
          <div className="flex flex-wrap items-end gap-3">
            <div className="min-w-[200px] flex-1 space-y-1.5 sm:max-w-xs">
              <Label htmlFor={groupId}>Nhóm tri thức</Label>
              <Select value={group} onValueChange={setGroup}>
                <SelectTrigger id={groupId} aria-label="Nhóm tri thức" className="w-full">
                  <SelectValue />
                </SelectTrigger>
                <SelectContent>
                  <SelectItem value={ALL_GROUPS}>Tất cả nhóm đang bật</SelectItem>
                  {groups.map((item) => (
                    <SelectItem key={item.id} value={item.id}>
                      {item.name}
                    </SelectItem>
                  ))}
                </SelectContent>
              </Select>
            </div>
            <div className="min-w-[200px] flex-1 space-y-1.5 sm:max-w-xs">
              <Label htmlFor={modeId}>Cách chạy</Label>
              <Select value={mode} onValueChange={(value) => setMode(value as RunMode)}>
                <SelectTrigger id={modeId} aria-label="Cách chạy" className="w-full">
                  <SelectValue />
                </SelectTrigger>
                <SelectContent>
                  {RUN_MODES.map((item) => (
                    <SelectItem key={item.value} value={item.value}>
                      {item.label}
                    </SelectItem>
                  ))}
                </SelectContent>
              </Select>
            </div>
            <div className="flex h-9 items-center gap-2">
              <Switch id={generateId} checked={generate} onCheckedChange={setGenerate} />
              <Label htmlFor={generateId} className="font-normal">
                Sinh câu trả lời
              </Label>
            </div>
            <Button type="button" onClick={() => void run()} disabled={running || !question.trim()}>
              {running ? <Loader2 className="size-4 animate-spin" aria-hidden="true" /> : <Play className="size-4" aria-hidden="true" />}
              Chạy thử
            </Button>
          </div>
          {error ? <ErrorAlert message={error} /> : null}
        </CardContent>
      </Card>

      {shown.length ? (
        <ChunkDetailContext.Provider value={setDetail}>
          <div className={shown.length > 1 ? "grid items-start gap-5 xl:grid-cols-2" : undefined}>
            {shown.map((pipeline) => (
              <ResultCard key={pipeline} pipeline={pipeline} run={runs[pipeline]} />
            ))}
          </div>
        </ChunkDetailContext.Provider>
      ) : null}
      <ChunkDetailSheet detail={detail} onClose={() => setDetail(null)} />
    </div>
  );
}
