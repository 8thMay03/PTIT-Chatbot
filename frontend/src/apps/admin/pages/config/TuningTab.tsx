import { useEffect, useState } from "react";
import { AlertTriangle, Info } from "lucide-react";
import { ErrorAlert } from "@/components/common";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Switch } from "@/components/ui/switch";
import { notify } from "@/lib/notify";
import { tuning as tuningApi } from "@/api/admin";
import { errorMessage } from "@/api/errors";
import type { TuningConfig, TuningPayload } from "@/api/types";
import { UnsavedChangesBar } from "@/apps/admin/components/UnsavedChangesBar";
import {
  CHUNK_ROWS,
  rowId,
  rowMax,
  rowValue,
  TUNING_ROWS,
  TUNING_SECTIONS,
  validateNumber,
  type NumberRow,
  type TuningRow,
} from "@/apps/admin/lib/tuningRows";

/** Giá trị trong form: ô số giữ chuỗi đang gõ ("" = trống), công tắc giữ boolean. */
type FormValues = Record<string, string | boolean>;

interface TabState {
  config: TuningConfig;
  baseline: FormValues;
  form: FormValues;
}

const SOURCE_LABELS: Record<string, string> = {
  calibrated: "Bảng hiệu chỉnh",
  override: "Ghi đè",
  uncalibrated: "Chưa hiệu chỉnh",
  not_applicable: "Không áp dụng",
};

function toForm(config: TuningConfig): FormValues {
  const values: FormValues = {};
  for (const row of TUNING_ROWS) {
    const value = rowValue(config, row);
    values[rowId(row)] = row.kind === "flag" ? Boolean(value) : value === null ? "" : String(value);
  }
  return values;
}

function isVisible(row: TuningRow, config: TuningConfig): boolean {
  return !(row.kind === "number" && row.heuristicOnly && config.reranker.provider !== "heuristic");
}

/**
 * Áp cấu hình mới từ server; ô đang sửa (khác baseline cũ) giữ nguyên giá trị đang nhập, trừ ô bị
 * ẩn theo cấu hình mới (vd. trọng số heuristic sau khi đổi reranker): bỏ sửa dở, không gửi ngầm.
 */
function mergeServer(prev: TabState | null, config: TuningConfig): TabState {
  const baseline = toForm(config);
  if (!prev) return { config, baseline, form: baseline };
  const form = { ...baseline };
  for (const row of TUNING_ROWS) {
    const id = rowId(row);
    if (prev.form[id] !== prev.baseline[id] && isVisible(row, config)) form[id] = prev.form[id];
  }
  return { config, baseline, form };
}

/** Ô đang hiện và khác giá trị đã lưu; ô ẩn không bao giờ được đếm hay gửi. */
function dirtyRowsOf(state: TabState): TuningRow[] {
  return TUNING_ROWS.filter((row) => isVisible(row, state.config) && state.form[rowId(row)] !== state.baseline[rowId(row)]);
}

function fieldError(state: TabState, row: TuningRow): string | null {
  const id = rowId(row);
  if (row.kind !== "number" || state.form[id] === state.baseline[id]) return null;
  return validateNumber(String(state.form[id]), row, rowMax(state.config, row));
}

/** Giá trị lấy từ `.env` nằm ngoài miền giao diện: cảnh báo, không gửi lại nếu không sửa. */
function rangeWarning(state: TabState, row: NumberRow): string | null {
  const id = rowId(row);
  const raw = String(state.baseline[id]);
  if (state.form[id] !== state.baseline[id] || raw === "") return null;
  const max = rowMax(state.config, row);
  const value = Number(raw);
  if (value >= row.min && value <= max) return null;
  return `Giá trị hiện tại nằm ngoài khoảng ${row.min}–${max} của giao diện; chỉ bị gửi lại nếu bạn sửa ô này.`;
}

function buildPayload(state: TabState): TuningPayload {
  const payload: TuningPayload = {};
  for (const row of dirtyRowsOf(state)) {
    const id = rowId(row);
    const value = state.form[id];
    const block = (payload[row.block] ??= {});
    if (row.kind === "flag") block[row.key] = Boolean(value);
    else block[row.key] = String(value).trim() === "" ? null : Number(value);
  }
  return payload;
}

/**
 * Tab "Tham số": tham số số của pipeline RAG (truy xuất, xếp hạng lại, confidence gate, sinh câu
 * trả lời, hội thoại); tham số chia đoạn chỉ hiển thị. Mounted từ lần mở đầu tiên rồi chỉ ẩn để ô
 * đang sửa không mất; mỗi lần hiện lại thì tải lại GET /config vì tab Mô hình và tab Chatbot có
 * thể đã đổi provider reranker, mô hình nhúng (nguồn ngưỡng) hay các tham số khác.
 */
export function TuningTab({ active = true }: { active?: boolean }) {
  const [state, setState] = useState<TabState | null>(null);
  const [loadError, setLoadError] = useState("");
  const [saveError, setSaveError] = useState("");
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    if (!active) return;
    const controller = new AbortController();
    tuningApi
      .get(controller.signal)
      .then((data) => {
        setState((prev) => mergeServer(prev, data));
        setLoadError("");
      })
      .catch((err) => !controller.signal.aborted && setLoadError(errorMessage(err)));
    return () => controller.abort();
  }, [active]);

  const visibleRows = state ? TUNING_ROWS.filter((row) => isVisible(row, state.config)) : [];
  const dirtyRows = state ? dirtyRowsOf(state) : [];
  const hasErrors = state ? visibleRows.some((row) => fieldError(state, row) !== null) : false;

  const setValue = (id: string, value: string | boolean) =>
    setState((prev) => (prev ? { ...prev, form: { ...prev.form, [id]: value } } : prev));

  const revert = () => {
    setState((prev) => (prev ? { ...prev, form: prev.baseline } : prev));
    setSaveError("");
  };

  const save = async () => {
    if (!state || hasErrors) return;
    setBusy(true);
    setSaveError("");
    try {
      const saved = await tuningApi.save(buildPayload(state));
      setState(mergeServer(null, saved));
      notify.success("Đã lưu tham số", "Bộ nhớ đệm câu trả lời đã được xóa để áp dụng cấu hình mới.");
    } catch (err) {
      const msg = errorMessage(err);
      setSaveError(msg);
      notify.error("Không lưu được tham số", msg);
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="space-y-6 pb-20">
      <div
        className="flex items-start gap-2.5 rounded-xl border border-amber-300/70 bg-amber-50 px-4 py-3 text-sm text-amber-950"
        role="note"
      >
        <AlertTriangle className="mt-0.5 size-4 shrink-0 text-amber-700" aria-hidden="true" />
        <span>
          Giá trị lưu ở đây được ưu tiên hơn tệp .env và còn sau khi khởi động lại. Mỗi lần lưu, toàn bộ bộ nhớ đệm câu trả lời bị xóa.
        </span>
      </div>

      {loadError ? <ErrorAlert message={loadError} /> : null}
      {saveError ? <ErrorAlert message={saveError} /> : null}

      {state ? (
        <div className="grid grid-cols-1 gap-6 lg:grid-cols-2 lg:items-start">
          {TUNING_SECTIONS.map((section) => (
            <Card key={section.id} className="py-5" aria-labelledby={`tuning-${section.id}`}>
              <CardHeader className="pb-3">
                <CardTitle id={`tuning-${section.id}`} className="text-sm font-medium">
                  {section.title}
                </CardTitle>
                <CardDescription className="text-xs">{section.description}</CardDescription>
              </CardHeader>
              <CardContent className="divide-y">
                {section.rows
                  .filter((row) => isVisible(row, state.config))
                  .map((row) => (
                    <TuningField key={rowId(row)} row={row} state={state} onChange={setValue} />
                  ))}
                {section.id === "reranker" && state.config.reranker.provider !== "heuristic" ? (
                  <p className="py-3 text-xs text-muted-foreground">
                    Trọng số điểm chỉ dùng cho bộ xếp hạng heuristic; mô hình đang dùng là {state.config.reranker.provider}.
                  </p>
                ) : null}
              </CardContent>
            </Card>
          ))}
          <ChunkingCard config={state.config} />
        </div>
      ) : null}

      <UnsavedChangesBar
        count={dirtyRows.length}
        busy={busy}
        canSave={Boolean(state) && !hasErrors}
        onRevert={revert}
        onSave={save}
      />
    </div>
  );
}

function TuningField({
  row,
  state,
  onChange,
}: {
  row: TuningRow;
  state: TabState;
  onChange: (id: string, value: string | boolean) => void;
}) {
  const id = rowId(row);
  const inputId = `tuning-${id.replace(".", "-")}`;
  const value = state.form[id];

  return (
    <div className="space-y-1.5 py-3 first:pt-0 last:pb-0">
      {/* Màn hẹp: ô nhập xuống dưới nhãn thay vì ép nhãn thành cột chữ. */}
      <div className="flex flex-wrap items-start justify-between gap-x-3 gap-y-2">
        <div className="min-w-0 flex-1 basis-36">
          <label htmlFor={inputId} className="text-[14px] font-medium leading-snug text-foreground">
            {row.label}
          </label>
          <div className="mt-0.5 font-mono text-[11.5px] text-muted-foreground [overflow-wrap:anywhere]">{row.name}</div>
        </div>
        {row.kind === "flag" ? (
          <Switch id={inputId} checked={Boolean(value)} aria-label={row.label} onCheckedChange={(checked) => onChange(id, checked)} />
        ) : (
          <NumberInput row={row} inputId={inputId} state={state} onChange={onChange} />
        )}
      </div>
      {row.kind === "number" ? <NumberDetails row={row} state={state} onChange={onChange} /> : null}
      {row.note ? <p className="text-xs text-muted-foreground">{row.note}</p> : null}
    </div>
  );
}

function NumberInput({
  row,
  inputId,
  state,
  onChange,
}: {
  row: NumberRow;
  inputId: string;
  state: TabState;
  onChange: (id: string, value: string | boolean) => void;
}) {
  const id = rowId(row);
  const error = fieldError(state, row);
  return (
    <Input
      id={inputId}
      type="number"
      inputMode="decimal"
      min={row.min}
      max={rowMax(state.config, row)}
      step={row.step}
      value={String(state.form[id])}
      placeholder={row.optional ? "Tắt" : row.threshold ? "—" : undefined}
      aria-invalid={error ? true : undefined}
      aria-describedby={error ? `${inputId}-error` : undefined}
      onChange={(event) => onChange(id, event.target.value)}
      className="h-8 w-28 shrink-0 text-right tabular-nums"
    />
  );
}

function NumberDetails({
  row,
  state,
  onChange,
}: {
  row: NumberRow;
  state: TabState;
  onChange: (id: string, value: string | boolean) => void;
}) {
  const id = rowId(row);
  const inputId = `tuning-${id.replace(".", "-")}`;
  const error = fieldError(state, row);
  const warning = error ? null : rangeWarning(state, row);
  const defaultValue = state.config.tuning_defaults[id];
  const defaultText = defaultValue === null || defaultValue === undefined ? "" : String(defaultValue);
  const { guardrails, reranker } = state.config;
  const source = row.threshold === "vector" ? guardrails.vector_threshold_source : row.threshold === "rerank" ? guardrails.rerank_threshold_source : null;
  const calibrated =
    row.threshold === "vector"
      ? guardrails.calibrated_min_vector_score
      : row.threshold === "rerank"
        ? guardrails.calibrated_min_rerank_score
        : null;

  return (
    <>
      {error ? (
        <p id={`${inputId}-error`} className="text-xs font-medium text-destructive">
          {error}
        </p>
      ) : null}
      {warning ? <p className="text-xs text-amber-800">{warning}</p> : null}
      {row.optional && state.form[id] !== defaultText ? (
        <div className="flex justify-end">
          <Button type="button" variant="ghost" size="sm" className="h-7 px-2 text-xs" onClick={() => onChange(id, defaultText)}>
            Mặc định ({defaultText || "tắt"})
          </Button>
        </div>
      ) : null}
      {source ? (
        <div className="flex flex-wrap items-center justify-between gap-2 text-xs text-muted-foreground">
          <span>
            Nguồn: <span className="font-medium text-foreground">{SOURCE_LABELS[source] ?? source}</span>
            {calibrated !== null ? <> · hiệu chỉnh {calibrated}</> : null}
          </span>
          {calibrated !== null && source === "override" && state.form[id] !== "" ? (
            // Gửi null: bỏ ghi đè, ngưỡng về bảng hiệu chỉnh theo mô hình.
            <Button type="button" variant="ghost" size="sm" className="h-7 px-2 text-xs" onClick={() => onChange(id, "")}>
              Dùng giá trị hiệu chỉnh
            </Button>
          ) : null}
        </div>
      ) : null}
      {row.threshold === "rerank" && source === "uncalibrated" && reranker.provider !== "cross-encoder" ? (
        <p className="flex items-start gap-1.5 text-xs text-muted-foreground">
          <Info className="mt-0.5 size-3.5 shrink-0" aria-hidden="true" />
          <span>
            Điểm của {reranker.provider} chưa có bảng hiệu chỉnh. Đo bằng <code className="font-mono">python -m evaluation.confidence --sweep</code> rồi nhập ngưỡng.
          </span>
        </p>
      ) : null}
      {row.threshold && state.form[id] === "" && state.baseline[id] !== "" ? (
        <p className="text-xs text-muted-foreground">
          {calibrated !== null
            ? "Để trống: bỏ ghi đè, dùng bảng hiệu chỉnh theo mô hình."
            : "Để trống: bỏ ghi đè; mô hình này chưa có bảng hiệu chỉnh nên tín hiệu này bị tắt."}
        </p>
      ) : null}
    </>
  );
}

function ChunkingCard({ config }: { config: TuningConfig }) {
  return (
    <Card className="py-5" aria-labelledby="tuning-chunking">
      <CardHeader className="pb-3">
        <CardTitle id="tuning-chunking" className="text-sm font-medium">
          Chia đoạn
        </CardTitle>
        <CardDescription className="text-xs">Chỉ đọc. Áp dụng ở lần chia đoạn sau, chỉnh trong tệp .env.</CardDescription>
      </CardHeader>
      <CardContent>
        <dl className="divide-y">
          {CHUNK_ROWS.map((row) => {
            const value = config.chunking[row.key];
            return (
              <div key={row.key} className="flex items-start justify-between gap-3 py-2.5 first:pt-0 last:pb-0">
                <dt className="min-w-0">
                  <div className="text-[14px] leading-snug text-foreground">{row.label}</div>
                  <div className="mt-0.5 font-mono text-[11.5px] text-muted-foreground [overflow-wrap:anywhere]">{row.name}</div>
                </dt>
                <dd className="shrink-0 text-sm font-medium tabular-nums">{typeof value === "boolean" ? (value ? "Bật" : "Tắt") : value}</dd>
              </div>
            );
          })}
        </dl>
      </CardContent>
    </Card>
  );
}
