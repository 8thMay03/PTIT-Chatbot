import { useEffect, useId, useRef, useState, type KeyboardEvent } from "react";
import { ArrowDown, ArrowUp, Loader2, Play } from "lucide-react";
import { ErrorAlert } from "@/components/common";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Label } from "@/components/ui/label";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { Switch } from "@/components/ui/switch";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { Textarea } from "@/components/ui/textarea";
import { retrieval as retrievalApi } from "@/api/admin";
import { errorMessage, isAbortError } from "@/api/errors";
import type {
  RetrievalGateThresholds,
  RetrievalPipeline,
  RetrievalTestChunk,
  RetrievalTestResult,
  RetrievalTestSource,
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
  no_context: "Không tìm thấy đoạn tài liệu nào phù hợp nên chatbot sẽ từ chối.",
  below_bm25_norm: "Độ khớp từ khóa của đoạn tốt nhất thấp hơn ngưỡng nên chatbot sẽ từ chối.",
  below_vector: "Độ tương đồng ngữ nghĩa của đoạn tốt nhất thấp hơn ngưỡng nên chatbot sẽ từ chối.",
  below_rerank: "Điểm xếp hạng lại của đoạn tốt nhất thấp hơn ngưỡng nên chatbot sẽ từ chối.",
};

const SIGNALS: Array<{ key: string; label: string; threshold: keyof RetrievalGateThresholds }> = [
  { key: "bm25_norm", label: "Độ khớp từ khóa", threshold: "min_bm25_norm_score" },
  { key: "bm25_folded_norm", label: "Độ khớp từ khóa (không dấu)", threshold: "min_bm25_folded_norm_score" },
  { key: "vector", label: "Độ tương đồng ngữ nghĩa", threshold: "min_vector_score" },
  { key: "rerank", label: "Điểm xếp hạng lại", threshold: "min_rerank_score" },
];

const STEP_LABELS: Record<string, string> = {
  guardrail: "Kiểm tra phạm vi",
  query_rewrite: "Sửa và viết lại câu",
  query_decomposition: "Tách ý",
  multi_query: "Tạo truy vấn",
  retrieve: "Truy xuất",
  rerank: "Xếp hạng lại",
};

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

function TimingTable({ result }: { result: RetrievalTestResult }) {
  const timings = result.timings ?? [];
  const retrieveLabel = result.pipeline === "basic" ? "Truy xuất (vector)" : "Truy xuất (BM25 + vector)";
  return (
    <Table data-timings="">
      <TableHeader>
        <TableRow>
          <TableHead>Bước</TableHead>
          <TableHead className="text-right">Thời gian</TableHead>
        </TableRow>
      </TableHeader>
      <TableBody>
        {timings.map((item, index) => (
          <TableRow key={`${item.step}-${index}`} data-step={item.step}>
            <TableCell>{item.step === "retrieve" ? retrieveLabel : (STEP_LABELS[item.step] ?? item.step)}</TableCell>
            <TableCell className="text-right tabular-nums">{ms(item.elapsed_ms)}</TableCell>
          </TableRow>
        ))}
        {result.retrieval_ms !== undefined ? (
          <TableRow>
            <TableCell className="text-muted-foreground">Tổng truy xuất</TableCell>
            <TableCell className="text-right tabular-nums text-muted-foreground">{ms(result.retrieval_ms)}</TableCell>
          </TableRow>
        ) : null}
        {result.generate_ms !== undefined ? (
          <TableRow data-step="generate">
            <TableCell>{result.llm_called ? "Sinh câu trả lời (LLM)" : "Sinh câu trả lời (không gọi LLM)"}</TableCell>
            <TableCell className="text-right tabular-nums">{ms(result.generate_ms)}</TableCell>
          </TableRow>
        ) : null}
        {result.total_ms !== undefined ? (
          <TableRow data-step="total">
            <TableCell className="font-medium">Tổng thời gian phản hồi</TableCell>
            <TableCell className="text-right font-medium tabular-nums">{ms(result.total_ms)}</TableCell>
          </TableRow>
        ) : null}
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

function ChunkRow({ chunk, before }: { chunk: RetrievalTestChunk; before?: { rank: number | undefined } }) {
  const excerpt = (chunk.evidence_text ?? chunk.text ?? "").replace(/\s+/g, " ").trim();
  return (
    <li className="space-y-1 rounded-lg border p-3 text-sm" data-chunk={chunkKey(chunk)}>
      <div className="flex flex-wrap items-baseline gap-x-2 gap-y-1">
        <Badge variant="outline">#{chunk.rank}</Badge>
        {before ? <MoveBadge before={before.rank} after={chunk.rank} /> : null}
        <DocumentLink documentId={chunk.document_id} name={chunk.source_name || "Văn bản"} />
        {chunk.section_path ? <span className="text-muted-foreground">{chunk.section_path}</span> : null}
      </div>
      <div className="flex flex-wrap gap-x-4 text-xs text-muted-foreground tabular-nums">
        <span>Từ khóa {score(chunk.bm25_norm_score)}</span>
        <span>Không dấu {score(chunk.bm25_folded_norm_score)}</span>
        <span>Ngữ nghĩa {score(chunk.vector_score)}</span>
        <span>Xếp hạng lại {score(chunk.rerank_score)}</span>
      </div>
      {excerpt ? (
        <p className="text-[13px] leading-relaxed text-foreground/80">
          {excerpt.slice(0, 240)}
          {excerpt.length > 240 ? "…" : ""}
        </p>
      ) : null}
    </li>
  );
}

function SourceList({ sources }: { sources: RetrievalTestSource[] }) {
  return (
    <ol className="space-y-1 text-sm">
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

function ChunkSection({ result }: { result: RetrievalTestResult }) {
  const debug = result.retrieval_debug;
  const selected = debug.selected_chunks ?? [];
  const retrieved = debug.retrieved_chunks ?? [];
  if (result.pipeline === "basic") {
    if (!selected.length) return null;
    return (
      <div className="space-y-2">
        <div className="text-xs font-medium text-muted-foreground">
          Đoạn truy xuất bằng cosine, đưa thẳng cho LLM ({selected.length})
        </div>
        <ul className="space-y-2">
          {selected.map((chunk) => (
            <ChunkRow key={chunkKey(chunk)} chunk={chunk} />
          ))}
        </ul>
      </div>
    );
  }
  const reranked = selected.some((chunk) => chunk.rerank_score !== undefined && chunk.rerank_score !== null);
  const beforeRank = new Map(retrieved.map((chunk) => [chunkKey(chunk), chunk.rank]));
  return (
    <>
      {selected.length ? (
        <div className="space-y-2" data-list="after">
          <div className="text-xs font-medium text-muted-foreground">
            {reranked ? "Sau xếp hạng lại, đưa cho LLM" : "Đoạn được chọn"} ({selected.length})
          </div>
          <ul className="space-y-2">
            {selected.map((chunk) => (
              <ChunkRow
                key={chunkKey(chunk)}
                chunk={chunk}
                before={retrieved.length ? { rank: beforeRank.get(chunkKey(chunk)) } : undefined}
              />
            ))}
          </ul>
        </div>
      ) : null}
      {retrieved.length ? (
        <details className="group space-y-2" data-list="before">
          <summary className="cursor-pointer text-xs font-medium text-muted-foreground hover:text-foreground">
            Trước xếp hạng lại: {retrieved.length} ứng viên (trộn BM25 + vector bằng RRF)
          </summary>
          <ul className="mt-2 space-y-2">
            {retrieved.map((chunk) => (
              <ChunkRow key={chunkKey(chunk)} chunk={chunk} />
            ))}
          </ul>
        </details>
      ) : null}
    </>
  );
}

function ResultCard({ pipeline, result, pending }: { pipeline: RetrievalPipeline; result?: RetrievalTestResult; pending: boolean }) {
  const title = PIPELINE_TITLE[pipeline];
  if (!result) {
    return (
      <Card className="py-4" data-pipeline={pipeline}>
        <CardHeader className="pb-1">
          <CardTitle className="text-sm font-medium">{title}</CardTitle>
        </CardHeader>
        <CardContent>
          <p className="flex items-center gap-2 text-sm text-muted-foreground">
            {pending ? <Loader2 className="size-4 animate-spin" aria-hidden="true" /> : null}
            {pending ? "Đang chạy…" : "Chờ lượt trước chạy xong."}
          </p>
        </CardContent>
      </Card>
    );
  }
  const basic = pipeline === "basic";
  const debug = result.retrieval_debug;
  const blocked = debug.guardrail && debug.guardrail.allowed === false;
  const confidence = debug.confidence;
  return (
    <Card className="min-w-0 py-4" data-pipeline={pipeline}>
      <CardHeader className="pb-1">
        <div className="flex flex-wrap items-center gap-3">
          <CardTitle className="text-sm font-medium">{title}</CardTitle>
          {basic ? (
            <Badge variant="outline" data-verdict="always">
              Không có cổng, luôn gọi LLM
            </Badge>
          ) : (
            <Badge variant={result.strong_context ? "default" : "destructive"} data-verdict={result.strong_context ? "answer" : "refuse"}>
              {result.strong_context ? "Sẽ trả lời" : "Sẽ từ chối"}
            </Badge>
          )}
          {result.total_ms !== undefined ? (
            <span className="ml-auto text-sm tabular-nums text-muted-foreground">{seconds(result.total_ms)}</span>
          ) : null}
        </div>
        {basic ? (
          <p className="text-xs text-muted-foreground">
            Câu giữ nguyên, nhúng rồi lấy top-k theo cosine. Không sửa câu, không BM25, không xếp hạng lại, không kiểm căn cứ.
          </p>
        ) : null}
      </CardHeader>
      <CardContent className="space-y-4">
        {blocked ? (
          <p className="text-sm">
            Bị chặn ở bước kiểm tra phạm vi/chèn lệnh{debug.guardrail?.reason ? `: ${debug.guardrail.reason}` : ""}.
          </p>
        ) : confidence ? (
          <>
            <p className="text-sm">{REASON_COPY[confidence.reason] ?? `Lý do: ${confidence.reason}`}</p>
            <SignalTable signals={confidence.signals} thresholds={confidence.thresholds} />
          </>
        ) : null}

        {!basic && debug.rewritten_query ? (
          <div className="space-y-1 text-sm">
            {debug.query_corrected && debug.corrected_query ? (
              <>
                <div className="text-xs font-medium text-muted-foreground">Câu sau khi sửa</div>
                <div>{debug.corrected_query}</div>
              </>
            ) : null}
            <div className="text-xs font-medium text-muted-foreground">Câu đã viết lại</div>
            <div>{debug.rewritten_query}</div>
            {debug.retrieval_queries && debug.retrieval_queries.length > 1 ? (
              <ul className="list-disc pl-5 text-muted-foreground">
                {debug.retrieval_queries.map((item) => (
                  <li key={item}>{item}</li>
                ))}
              </ul>
            ) : null}
          </div>
        ) : null}

        <AnswerBlock result={result} />

        {result.timings?.length ? <TimingTable result={result} /> : null}

        <ChunkSection result={result} />
      </CardContent>
    </Card>
  );
}

/**
 * Tab "Thử câu hỏi": chạy truy xuất với cấu hình đã lưu và cho biết chatbot sẽ trả lời hay từ chối.
 * Có thể chạy RAG cơ bản trên cùng chỉ mục để so sánh, và sinh câu trả lời để xem nguồn trích dẫn
 * cùng thời gian phản hồi trọn lượt.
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
  const [pending, setPending] = useState<RetrievalPipeline | null>(null);
  const [results, setResults] = useState<Partial<Record<RetrievalPipeline, RetrievalTestResult>>>({});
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
    setResults({});
    setPipelines(order);
    try {
      for (const pipeline of order) {
        setPending(pipeline);
        const data = await retrievalApi.test(
          text,
          {
            datasetIds: group && group !== ALL_GROUPS ? [group] : undefined,
            pipeline,
            generateAnswer: generate,
          },
          controller.signal
        );
        if (controller.signal.aborted) return;
        setResults((current) => ({ ...current, [pipeline]: { ...data, pipeline: data.pipeline ?? pipeline } }));
      }
    } catch (err) {
      if (controller.signal.aborted || isAbortError(err)) return;
      setError(errorMessage(err));
    } finally {
      if (controllerRef.current === controller) {
        controllerRef.current = null;
        setRunning(false);
        setPending(null);
      }
    }
  };

  const onKeyDown = (event: KeyboardEvent<HTMLTextAreaElement>) => {
    if (event.key === "Enter" && (event.ctrlKey || event.metaKey)) {
      event.preventDefault();
      void run();
    }
  };

  const shown = pipelines.filter((pipeline) => results[pipeline] || running);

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
        <div className={shown.length > 1 ? "grid items-start gap-5 xl:grid-cols-2" : undefined}>
          {shown.map((pipeline) => (
            <ResultCard key={pipeline} pipeline={pipeline} result={results[pipeline]} pending={pending === pipeline} />
          ))}
        </div>
      ) : null}
    </div>
  );
}
