import { useEffect, useId, useRef, useState, type KeyboardEvent } from "react";
import { Loader2, Play } from "lucide-react";
import { ErrorAlert } from "@/components/common";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Label } from "@/components/ui/label";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { Textarea } from "@/components/ui/textarea";
import { retrieval as retrievalApi } from "@/api/admin";
import { errorMessage, isAbortError } from "@/api/errors";
import type { RetrievalGateThresholds, RetrievalTestChunk, RetrievalTestResult } from "@/api/types";
import { useGroups } from "@/apps/admin/hooks/useGroups";
import { navigate, paths } from "@/apps/admin/lib/nav";

const ALL_GROUPS = "__all__";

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

const score = (value: number | null | undefined) => (value === null || value === undefined ? "—" : value.toFixed(2));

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

function ChunkRow({ chunk }: { chunk: RetrievalTestChunk }) {
  const excerpt = (chunk.evidence_text ?? chunk.text ?? "").replace(/\s+/g, " ").trim();
  const name = chunk.source_name || "Văn bản";
  return (
    <li className="space-y-1 rounded-lg border p-3 text-sm">
      <div className="flex flex-wrap items-baseline gap-x-2 gap-y-1">
        <Badge variant="outline">#{chunk.rank}</Badge>
        {chunk.document_id ? (
          <a
            href={paths.document(chunk.document_id)}
            className="font-medium text-primary hover:underline"
            onClick={(event) => {
              event.preventDefault();
              navigate(paths.document(chunk.document_id!));
            }}
          >
            {name}
          </a>
        ) : (
          <span className="font-medium">{name}</span>
        )}
        {chunk.section_path ? <span className="text-muted-foreground">{chunk.section_path}</span> : null}
      </div>
      <div className="flex flex-wrap gap-x-4 text-xs text-muted-foreground tabular-nums">
        <span>Từ khóa {score(chunk.bm25_norm_score)}</span>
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

/** Tab "Thử câu hỏi": chạy truy xuất với cấu hình đã lưu và cho biết chatbot sẽ trả lời hay từ chối. */
export function RetrievalTestTab() {
  const { groups } = useGroups();
  const questionId = useId();
  const groupId = useId();
  const [question, setQuestion] = useState("");
  const [group, setGroup] = useState(ALL_GROUPS);
  const [running, setRunning] = useState(false);
  const [error, setError] = useState("");
  const [result, setResult] = useState<RetrievalTestResult | null>(null);
  const controllerRef = useRef<AbortController | null>(null);

  useEffect(() => () => controllerRef.current?.abort(), []);

  const run = async () => {
    const text = question.trim();
    if (!text || running) return;
    controllerRef.current?.abort();
    const controller = new AbortController();
    controllerRef.current = controller;
    setRunning(true);
    setError("");
    try {
      const data = await retrievalApi.test(text, group && group !== ALL_GROUPS ? [group] : undefined, controller.signal);
      if (controller.signal.aborted) return;
      setResult(data);
    } catch (err) {
      if (controller.signal.aborted || isAbortError(err)) return;
      setResult(null);
      setError(errorMessage(err));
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

  const debug = result?.retrieval_debug;
  const blocked = debug?.guardrail && debug.guardrail.allowed === false;
  const confidence = debug?.confidence;
  const chunks = debug?.selected_chunks ?? [];

  return (
    <div className="space-y-5">
      <Card className="py-4">
        <CardHeader className="pb-1">
          <CardTitle className="text-sm font-medium">Thử với câu hỏi</CardTitle>
          <p className="text-xs text-muted-foreground">
            Chạy với cấu hình đã lưu. Đổi ngưỡng ở tab Tham số, lưu rồi chạy lại.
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
            <div className="min-w-[220px] flex-1 space-y-1.5 sm:max-w-xs">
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
            <Button type="button" onClick={() => void run()} disabled={running || !question.trim()}>
              {running ? <Loader2 className="size-4 animate-spin" aria-hidden="true" /> : <Play className="size-4" aria-hidden="true" />}
              Chạy thử
            </Button>
          </div>
          {error ? <ErrorAlert message={error} /> : null}
        </CardContent>
      </Card>

      {result ? (
        <Card className="py-4">
          <CardHeader className="pb-1">
            <div className="flex flex-wrap items-center gap-3">
              <CardTitle className="text-sm font-medium">Kết quả</CardTitle>
              <Badge variant={result.strong_context ? "default" : "destructive"} data-verdict={result.strong_context ? "answer" : "refuse"}>
                {result.strong_context ? "Sẽ trả lời" : "Sẽ từ chối"}
              </Badge>
            </div>
          </CardHeader>
          <CardContent className="space-y-4">
            {blocked ? (
              <p className="text-sm">
                Bị chặn ở bước kiểm tra phạm vi/chèn lệnh{debug?.guardrail?.reason ? `: ${debug.guardrail.reason}` : ""}.
              </p>
            ) : confidence ? (
              <>
                <p className="text-sm">{REASON_COPY[confidence.reason] ?? `Lý do: ${confidence.reason}`}</p>
                <SignalTable signals={confidence.signals} thresholds={confidence.thresholds} />
              </>
            ) : null}

            {debug?.rewritten_query ? (
              <div className="space-y-1 text-sm">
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

            {chunks.length ? (
              <div className="space-y-2">
                <div className="text-xs font-medium text-muted-foreground">Đoạn được chọn ({chunks.length})</div>
                <ul className="space-y-2">
                  {chunks.map((chunk) => (
                    <ChunkRow key={chunk.rank} chunk={chunk} />
                  ))}
                </ul>
              </div>
            ) : null}
          </CardContent>
        </Card>
      ) : null}
    </div>
  );
}
