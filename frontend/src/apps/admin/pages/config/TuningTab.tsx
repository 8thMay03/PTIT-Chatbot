import { useEffect, useMemo, useRef, useState } from "react";
import { Info } from "lucide-react";
import { ErrorAlert } from "@/components/common";
import { Badge } from "@/components/ui/badge";
import { Card, CardContent, CardHeader } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Popover, PopoverContent, PopoverTrigger } from "@/components/ui/popover";
import { Switch } from "@/components/ui/switch";
import { ToggleGroup, ToggleGroupItem } from "@/components/ui/toggle-group";
import { notify } from "@/lib/notify";
import { cn } from "@/lib/utils";
import { tuning as tuningApi } from "@/api/admin";
import { errorMessage } from "@/api/errors";
import type { TuningConfig, TuningPayload } from "@/api/types";
import { UnsavedChangesBar } from "@/apps/admin/components/UnsavedChangesBar";
import { navigate, paths } from "@/apps/admin/lib/nav";
import {
  CHUNK_ROWS,
  resetTuningChoicesMissingFlag,
  rowId,
  rowMax,
  rowValue,
  TUNING_ROWS,
  TUNING_SECTIONS,
  validateNumber,
  visibleChoiceOptions,
  type NumberRow,
  type TuningDependency,
  type TuningRow,
  type TuningSection,
} from "@/apps/admin/lib/tuningRows";

/** Giá trị trong form: ô số giữ chuỗi đang gõ ("" = trống), công tắc giữ boolean. */
type FormValues = Record<string, string | boolean>;

interface TabState {
  config: TuningConfig;
  baseline: FormValues;
  form: FormValues;
}

type OnChange = (id: string, value: string | boolean) => void;

/** Lỗi của các ô đang hiện, theo `rowId`, theo thứ tự hiển thị; ô hợp lệ không có khoá. */
type FieldErrors = Record<string, string>;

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

const inputIdOf = (row: TuningRow) => `tuning-${rowId(row).replace(".", "-")}`;
const sectionDomId = (sectionId: string) => `tuning-section-${sectionId}`;
const TOC_END_ID = "tuning-sections-end";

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

const isDirty = (state: TabState, row: TuningRow) => state.form[rowId(row)] !== state.baseline[rowId(row)];

/** Ô đang hiện và khác giá trị đã lưu; ô ẩn không bao giờ được đếm hay gửi. */
function dirtyRowsOf(state: TabState): TuningRow[] {
  return TUNING_ROWS.filter((row) => isVisible(row, state.config) && isDirty(state, row));
}

/** Kiểm tra mọi ô số đang hiện và đã sửa, một lần mỗi lần render. */
function fieldErrorsOf(state: TabState): FieldErrors {
  const errors: FieldErrors = {};
  for (const row of TUNING_ROWS) {
    if (row.kind !== "number" || !isVisible(row, state.config) || !isDirty(state, row)) continue;
    const error = validateNumber(String(state.form[rowId(row)]), row, rowMax(state.config, row));
    if (error) errors[rowId(row)] = error;
  }
  return errors;
}

/** Giá trị lấy từ `.env` nằm ngoài miền giao diện: cảnh báo, không gửi lại nếu không sửa. */
function rangeWarning(state: TabState, row: NumberRow): string | null {
  const id = rowId(row);
  const raw = String(state.baseline[id]);
  if (isDirty(state, row) || raw === "") return null;
  const max = rowMax(state.config, row);
  const value = Number(raw);
  if (value >= row.min && value <= max) return null;
  return `Giá trị hiện tại nằm ngoài khoảng ${row.min}–${max} của giao diện; chỉ bị gửi lại nếu bạn sửa ô này.`;
}

function calibratedValue(state: TabState, row: TuningRow): number | null {
  if (row.kind !== "number" || !row.threshold) return null;
  const { guardrails } = state.config;
  return row.threshold === "vector" ? guardrails.calibrated_min_vector_score : guardrails.calibrated_min_rerank_score;
}

function thresholdSource(state: TabState, row: NumberRow): string | null {
  const { guardrails } = state.config;
  return row.threshold === "vector" ? guardrails.vector_threshold_source : row.threshold === "rerank" ? guardrails.rerank_threshold_source : null;
}

/**
 * Chip "Mặc định: X" khi giá trị đang nhập khác mặc định code (`tuning_defaults`); bấm thì điền
 * `value`. Ngưỡng có bảng hiệu chỉnh (mặc định `null`) về mặc định bằng ô trống (gửi `null`).
 */
function defaultChip(state: TabState, row: TuningRow): { label: string; value: string | boolean } | null {
  const id = rowId(row);
  const defaults = state.config.tuning_defaults;
  if (!(id in defaults)) return null;
  const def = defaults[id];
  const current = state.form[id];
  if (row.kind === "flag") {
    if (typeof def !== "boolean" || current === def) return null;
    return { label: `Mặc định: ${def ? "Bật" : "Tắt"}`, value: def };
  }
  if (row.kind === "choice") {
    if (typeof def !== "string" || current === def) return null;
    const option = visibleChoiceOptions(row, state.form).find((item) => item.value === def);
    return option ? { label: `Mặc định: ${option.label}`, value: def } : null;
  }
  const text = String(current).trim();
  if (def === null) {
    if (text === "") return null;
    if (!row.threshold) return { label: "Mặc định: tắt", value: "" };
    // Ô hiện ngưỡng hiệu lực: chưa ghi đè và chưa sửa nghĩa là đang theo bảng hiệu chỉnh.
    if (thresholdSource(state, row) !== "override" && !isDirty(state, row)) return null;
    const calibrated = calibratedValue(state, row);
    return { label: `Mặc định: hiệu chỉnh (${calibrated ?? "chưa có"})`, value: "" };
  }
  if (typeof def !== "number" || (text !== "" && Number(text) === def)) return null;
  return { label: `Mặc định: ${def}`, value: String(def) };
}

/** Số trong ô, hoặc null nếu ô trống hay chưa phải số. */
function formNumber(state: TabState, id: string): number | null {
  const text = String(state.form[id]).trim();
  const value = Number(text);
  return text === "" || !Number.isFinite(value) ? null : value;
}

/**
 * Ô có `belowRow` (ngưỡng chọn nhóm) ≥ ngưỡng có hiệu lực của ô được tham chiếu (ô cosine, trống thì
 * giá trị hiệu chỉnh) thì nhánh chọn nhóm không bao giờ chạy. Chỉ cảnh báo, không chặn lưu; tín hiệu
 * được tham chiếu không dùng (không áp dụng, hay không có ngưỡng nào) thì bỏ qua.
 */
function belowRowWarning(state: TabState, row: NumberRow): string | null {
  const ref = row.belowRow ? TUNING_ROWS.find((other) => rowId(other) === row.belowRow) : undefined;
  if (!ref || ref.kind !== "number" || thresholdSource(state, ref) === "not_applicable") return null;
  const value = formNumber(state, rowId(row));
  const limit = formNumber(state, rowId(ref)) ?? calibratedValue(state, ref);
  if (value === null || limit === null || value < limit) return null;
  return `Không thấp hơn ngưỡng căn cứ cosine (${limit}) nên nhánh chọn nhóm sẽ không bao giờ chạy.`;
}

/**
 * Cờ điều khiển đang tắt: trả lý do để làm mờ ô (vẫn sửa và lưu được). Lịch sử hội thoại tính theo
 * giá trị đang nhập; cờ tab Chatbot đọc theo GET /config (tải lại mỗi lần tab hiện).
 */
function inactiveReason(state: TabState, dependency: TuningDependency | undefined): { lead: string; chatbotLink: boolean } | null {
  const { experiment, reranker } = state.config;
  switch (dependency) {
    case "memory":
      return state.form["conversation.memory_enabled"] === false ? { lead: "Không dùng khi tắt “Dùng lịch sử hội thoại”.", chatbotLink: false } : null;
    case "multi_query":
      return experiment.multi_query_enabled ? null : { lead: "Đang tắt ở", chatbotLink: true };
    case "decomposition":
      return experiment.query_decomposition_enabled ? null : { lead: "Đang tắt ở", chatbotLink: true };
    case "reranker":
      return reranker.enabled ? null : { lead: "Xếp hạng lại đang tắt ở", chatbotLink: true };
    default:
      return null;
  }
}

function buildPayload(state: TabState): TuningPayload {
  const payload: TuningPayload = {};
  for (const row of dirtyRowsOf(state)) {
    const id = rowId(row);
    const value = state.form[id];
    const block = (payload[row.block] ??= {});
    if (row.kind === "flag") block[row.key] = Boolean(value);
    else if (row.kind === "choice") block[row.key] = String(value);
    else block[row.key] = String(value).trim() === "" ? null : Number(value);
  }
  return payload;
}

/**
 * Tab "Tham số": tham số của pipeline RAG, xếp theo luồng một lượt chat; tham số chia đoạn chỉ hiển
 * thị. Mounted từ lần mở đầu tiên rồi chỉ ẩn để ô đang sửa không mất; mỗi lần hiện lại thì tải lại
 * GET /config vì tab Mô hình và tab Chatbot có thể đã đổi provider reranker, cờ hay tham số khác.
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

  const dirtyRows = state ? dirtyRowsOf(state) : [];
  const errors = useMemo(() => (state ? fieldErrorsOf(state) : {}), [state]);
  // TUNING_ROWS theo đúng thứ tự hiển thị nên ô lỗi đầu danh sách là ô lỗi đầu tiên trên màn.
  const errorRows = TUNING_ROWS.filter((row) => rowId(row) in errors);
  const hasErrors = errorRows.length > 0;

  const showFirstError = () => {
    const input = errorRows[0] ? document.getElementById(inputIdOf(errorRows[0])) : null;
    if (!input) return;
    input.scrollIntoView({ block: "center", behavior: "smooth" });
    input.focus({ preventScroll: true });
  };

  const setValue: OnChange = (id, value) =>
    setState((prev) => (prev ? { ...prev, form: resetTuningChoicesMissingFlag({ ...prev.form, [id]: value }) } : prev));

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
    <div className="space-y-5 pb-20">
      <p className="text-xs text-muted-foreground">Giá trị lưu ở đây được ưu tiên hơn tệp .env và còn sau khi khởi động lại.</p>

      {loadError ? <ErrorAlert message={loadError} /> : null}
      {saveError ? <ErrorAlert message={saveError} /> : null}

      {state ? (
        <div className="flex items-start gap-10">
          <div className="min-w-0 max-w-[760px] flex-1 space-y-6">
            {TUNING_SECTIONS.map((section) => (
              <SectionCard key={section.id} section={section} state={state} errors={errors} onChange={setValue} />
            ))}
            {/* Mốc cuối nội dung: mục lục thấy mốc này (khi đã cuộn) thì đánh dấu nhóm cuối. */}
            <div id={TOC_END_ID} aria-hidden="true" className="h-px" />
          </div>
          <TuningToc state={state} errors={errors} tabActive={active} />
        </div>
      ) : null}

      <UnsavedChangesBar
        count={dirtyRows.length}
        busy={busy}
        canSave={Boolean(state) && !hasErrors}
        onRevert={revert}
        onSave={save}
        note="Lưu sẽ xóa bộ nhớ đệm câu trả lời"
        errorCount={errorRows.length}
        onShowErrors={showFirstError}
      />
    </div>
  );
}

function SectionCard({
  section,
  state,
  errors,
  onChange,
}: {
  section: TuningSection;
  state: TabState;
  errors: FieldErrors;
  onChange: OnChange;
}) {
  const { reranker } = state.config;
  const titleId = `tuning-${section.id}`;
  const inactive = inactiveReason(state, section.requires);
  return (
    <section
      id={sectionDomId(section.id)}
      aria-labelledby={titleId}
      data-inactive={inactive ? "" : undefined}
      className="scroll-mt-6"
    >
      <Card className="gap-4 py-5">
        <CardHeader className="gap-1">
          <div className="flex flex-wrap items-center gap-2">
            <h2 id={titleId} className="text-sm font-semibold text-foreground">
              {section.title}
            </h2>
            {section.providerChip && reranker.provider !== "heuristic" ? <Badge variant="outline">Mô hình: {reranker.provider}</Badge> : null}
          </div>
          <p className="text-xs text-muted-foreground">{section.description}</p>
          {inactive ? <InactiveNote reason={inactive} /> : null}
        </CardHeader>
        <CardContent className={cn("divide-y", inactive && "opacity-55")}>
          {section.rows
            .filter((row) => isVisible(row, state.config))
            .map((row) => (
              <TuningField key={rowId(row)} row={row} state={state} error={errors[rowId(row)] ?? null} onChange={onChange} />
            ))}
        </CardContent>
        {section.readOnlyChunking ? <ChunkingList config={state.config} /> : null}
      </Card>
    </section>
  );
}

function TuningField({ row, state, error, onChange }: { row: TuningRow; state: TabState; error: string | null; onChange: OnChange }) {
  const id = rowId(row);
  const inputId = inputIdOf(row);
  const value = state.form[id];
  const meta = row.kind === "number" ? `${row.name} · ${row.min}–${rowMax(state.config, row)}` : row.name;
  const chip = defaultChip(state, row);
  const inactive = inactiveReason(state, row.requires);
  const dirty = isDirty(state, row);

  return (
    <div data-field={id} data-dirty={dirty ? "" : undefined} data-inactive={inactive ? "" : undefined} className="relative py-3">
      {/* Vạch ở mép trái thẻ: ô đã sửa mà chưa lưu. */}
      {dirty ? <span aria-hidden="true" className="absolute inset-y-2 -left-6 w-[3px] rounded-r-full bg-primary" /> : null}
      <div className={cn("space-y-1.5", inactive && "opacity-55")}>
        {/* Màn hẹp: ô nhập xuống dưới nhãn thay vì ép nhãn thành cột chữ. */}
        <div className="flex flex-wrap items-start justify-between gap-x-4 gap-y-2">
          <div className="min-w-0 flex-1 basis-48">
            <div className="flex flex-wrap items-center gap-x-1.5 gap-y-1">
              <label htmlFor={inputId} className="text-[14px] font-medium leading-snug text-foreground">
                {row.label}
              </label>
              {row.detail ? <DetailPopover label={row.label} detail={row.detail} /> : null}
              {row.chip ? <Badge variant="secondary">{row.chip}</Badge> : null}
            </div>
            <div className="mt-0.5 font-mono text-[11px] text-muted-foreground/80 [overflow-wrap:anywhere]">{meta}</div>
          </div>
          <div className="flex shrink-0 flex-col items-end gap-1">
            {row.kind === "flag" ? (
              <Switch id={inputId} checked={Boolean(value)} aria-label={row.label} onCheckedChange={(checked) => onChange(id, checked)} />
            ) : row.kind === "choice" ? (
              <ToggleGroup
                type="single"
                variant="outline"
                spacing={0}
                value={String(value)}
                aria-label={row.label}
                onValueChange={(next) => {
                  if (next) onChange(id, next);
                }}
              >
                {visibleChoiceOptions(row, state.form).map((option) => {
                  const selected = String(value) === option.value;
                  return (
                    <ToggleGroupItem
                      key={option.value}
                      value={option.value}
                      size="sm"
                      className={cn(
                        "h-7 px-2.5 text-xs font-normal",
                        selected && "border-primary bg-primary text-primary-foreground hover:bg-primary/90 hover:text-primary-foreground"
                      )}
                    >
                      {option.label}
                    </ToggleGroupItem>
                  );
                })}
              </ToggleGroup>
            ) : (
              <NumberInput row={row} inputId={inputId} state={state} error={error} onChange={onChange} />
            )}
            {chip ? (
              <button
                type="button"
                onClick={() => onChange(id, chip.value)}
                title="Đặt lại về mặc định"
                className="rounded-full border border-dashed px-2 py-0.5 text-[11px] text-muted-foreground transition-colors hover:border-solid hover:bg-accent hover:text-foreground focus-visible:outline-none focus-visible:ring-[3px] focus-visible:ring-ring/50"
              >
                {chip.label}
              </button>
            ) : null}
          </div>
        </div>
        {row.kind === "number" ? <NumberDetails row={row} state={state} error={error} /> : null}
        {row.note ? <p className="text-xs text-muted-foreground">{row.note}</p> : null}
      </div>
      {inactive ? <InactiveNote reason={inactive} className="mt-1.5" /> : null}
    </div>
  );
}

/** Dòng lý do một ô hoặc nhóm đang mờ; cờ của tab Chatbot thì kèm liên kết sang tab đó. */
function InactiveNote({ reason, className }: { reason: { lead: string; chatbotLink: boolean }; className?: string }) {
  const href = paths.configTab("experiment");
  return (
    <p className={cn("text-xs text-muted-foreground", className)}>
      {reason.lead}
      {reason.chatbotLink ? (
        <>
          {" "}
          <a
            href={href}
            onClick={(event) => {
              event.preventDefault();
              navigate(href);
            }}
            className="font-medium text-primary underline-offset-2 hover:underline"
          >
            tab Chatbot
          </a>
          .
        </>
      ) : null}
    </p>
  );
}

function NumberInput({
  row,
  inputId,
  state,
  error,
  onChange,
}: {
  row: NumberRow;
  inputId: string;
  state: TabState;
  error: string | null;
  onChange: OnChange;
}) {
  const id = rowId(row);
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
      className="h-8 w-28 text-right tabular-nums"
    />
  );
}

function NumberDetails({ row, state, error }: { row: NumberRow; state: TabState; error: string | null }) {
  const id = rowId(row);
  const warning = error ? null : (rangeWarning(state, row) ?? belowRowWarning(state, row));
  const { reranker } = state.config;
  const source = thresholdSource(state, row);
  const calibrated = calibratedValue(state, row);

  return (
    <>
      {error ? (
        <p id={`${inputIdOf(row)}-error`} className="text-xs font-medium text-destructive">
          {error}
        </p>
      ) : null}
      {warning ? <p className="text-xs text-amber-800">{warning}</p> : null}
      {source ? (
        <p className="text-xs text-muted-foreground">
          Nguồn: <span className="font-medium text-foreground">{SOURCE_LABELS[source] ?? source}</span>
          {calibrated !== null ? <> · hiệu chỉnh {calibrated}</> : null}
        </p>
      ) : null}
      {row.threshold === "rerank" && source === "uncalibrated" && reranker.provider !== "cross-encoder" ? (
        <p className="flex items-start gap-1.5 text-xs text-muted-foreground">
          <Info className="mt-0.5 size-3.5 shrink-0" aria-hidden="true" />
          <span>Điểm của {reranker.provider} chưa có bảng hiệu chỉnh.</span>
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

/** Phần tử cuộn gần nhất (vùng `main` của AdminLayout), hoặc null nếu cả trang cuộn. */
function scrollParentOf(element: HTMLElement | null): HTMLElement | null {
  for (let node = element?.parentElement ?? null; node; node = node.parentElement) {
    const { overflowY } = getComputedStyle(node);
    if (overflowY === "auto" || overflowY === "scroll") return node;
  }
  return null;
}

/** Mục lục chỉ hiện từ `lg` (khớp lớp `lg:block`). */
const LG_QUERY = "(min-width: 1024px)";

/** Dải theo dõi: từ 15% tới 25% chiều cao vùng cuộn; nhóm giao với dải là nhóm đang xem. */
const TRACK_BAND = "-15% 0px -75% 0px";

/** Màn hình có đạt `query` không, cập nhật khi đổi kích thước. */
function useMediaQuery(query: string): boolean {
  const read = () => typeof window.matchMedia === "function" && window.matchMedia(query).matches;
  const [matches, setMatches] = useState(read);
  useEffect(() => {
    if (typeof window.matchMedia !== "function") return undefined;
    const media = window.matchMedia(query);
    const update = () => setMatches(media.matches);
    update();
    media.addEventListener("change", update);
    return () => media.removeEventListener("change", update);
  }, [query]);
  return matches;
}

/**
 * Mục lục dính bên phải (từ `lg`): mỗi nhóm một mục kèm số ô đã sửa và chấm đỏ nếu có ô lỗi; bấm
 * thì cuộn tới nhóm. Nhóm đang xem là nhóm đầu tiên giao với dải TRACK_BAND; ở đầu vùng cuộn là
 * nhóm đầu, cuộn tới cuối (thấy mốc TOC_END_ID) là nhóm cuối. Chỉ theo dõi khi mục lục hiện và tab
 * đang mở; dùng IntersectionObserver nên không đọc bố cục theo từng khung hình.
 */
function TuningToc({ state, errors, tabActive }: { state: TabState; errors: FieldErrors; tabActive: boolean }) {
  const [activeId, setActiveId] = useState(TUNING_SECTIONS[0].id);
  const navRef = useRef<HTMLElement>(null);
  // Sau khi bấm một mục, bỏ qua các báo cáo của chính lần cuộn đó để mục vừa bấm giữ đánh dấu.
  const clickedAt = useRef(0);
  const tracking = useMediaQuery(LG_QUERY) && tabActive;

  useEffect(() => {
    if (!tracking || typeof IntersectionObserver === "undefined") return undefined;
    const scroller = scrollParentOf(navRef.current);
    const sectionOf = new Map<Element, string>();
    const inBand = new Set<string>();
    let endVisible = false;

    const update = () => {
      if (Date.now() - clickedAt.current < 1000) return;
      const scrollTop = scroller ? scroller.scrollTop : window.scrollY;
      if (scrollTop <= 0) setActiveId(TUNING_SECTIONS[0].id);
      else if (endVisible) setActiveId(TUNING_SECTIONS[TUNING_SECTIONS.length - 1].id);
      else {
        const current = TUNING_SECTIONS.find((section) => inBand.has(section.id));
        if (current) setActiveId(current.id);
      }
    };

    const band = new IntersectionObserver(
      (entries) => {
        for (const entry of entries) {
          const id = sectionOf.get(entry.target);
          if (!id) continue;
          if (entry.isIntersecting) inBand.add(id);
          else inBand.delete(id);
        }
        update();
      },
      { root: scroller, rootMargin: TRACK_BAND }
    );
    const end = new IntersectionObserver(
      (entries) => {
        endVisible = entries[entries.length - 1].isIntersecting;
        update();
      },
      { root: scroller }
    );

    for (const section of TUNING_SECTIONS) {
      const element = document.getElementById(sectionDomId(section.id));
      if (!element) continue;
      sectionOf.set(element, section.id);
      band.observe(element);
    }
    const endMarker = document.getElementById(TOC_END_ID);
    if (endMarker) end.observe(endMarker);

    return () => {
      band.disconnect();
      end.disconnect();
    };
  }, [tracking]);

  const goTo = (sectionId: string) => {
    clickedAt.current = Date.now();
    setActiveId(sectionId);
    document.getElementById(sectionDomId(sectionId))?.scrollIntoView({ behavior: "smooth", block: "start" });
  };

  return (
    <nav ref={navRef} aria-label="Mục lục tham số" className="sticky top-0 hidden w-52 shrink-0 lg:block">
      <p className="mb-2 px-3 text-[11px] font-medium uppercase tracking-wide text-muted-foreground">Mục lục</p>
      <ul className="space-y-0.5 border-l">
        {TUNING_SECTIONS.map((section) => {
          const rows = section.rows.filter((row) => isVisible(row, state.config));
          const dirtyCount = rows.filter((row) => isDirty(state, row)).length;
          const hasError = rows.some((row) => rowId(row) in errors);
          const active = section.id === activeId;
          return (
            <li key={section.id}>
              <button
                type="button"
                aria-current={active ? "true" : undefined}
                onClick={() => goTo(section.id)}
                className={cn(
                  "-ml-px flex w-full items-center gap-1.5 border-l-2 px-3 py-1.5 text-left text-[13px] transition-colors",
                  active
                    ? "border-[var(--primary)] font-medium text-foreground"
                    : "border-transparent text-muted-foreground hover:text-foreground"
                )}
              >
                <span>
                  {section.title}
                  {dirtyCount > 0 ? <span className="tabular-nums text-primary"> · {dirtyCount}</span> : null}
                </span>
                {hasError ? <span role="img" aria-label="Có ô lỗi" className="size-1.5 shrink-0 rounded-full bg-destructive" /> : null}
              </button>
            </li>
          );
        })}
      </ul>
    </nav>
  );
}

/** Nút ⓘ mở phần giải thích dài; đoạn trong dấu `…` hiện dạng mã. */
function DetailPopover({ label, detail }: { label: string; detail: string }) {
  return (
    <Popover>
      <PopoverTrigger
        type="button"
        aria-label={`Giải thích: ${label}`}
        className="inline-flex size-5 items-center justify-center rounded-full text-muted-foreground transition-colors hover:bg-accent hover:text-foreground focus-visible:outline-none focus-visible:ring-[3px] focus-visible:ring-ring/50"
      >
        <Info className="size-3.5" aria-hidden="true" />
      </PopoverTrigger>
      <PopoverContent align="start" className="w-80 text-xs leading-relaxed">
        {detail.split("`").map((part, index) =>
          index % 2 === 1 ? (
            <code key={index} className="rounded bg-muted px-1 py-0.5 font-mono text-[11px]">
              {part}
            </code>
          ) : (
            part
          )
        )}
      </PopoverContent>
    </Popover>
  );
}

function ChunkingList({ config }: { config: TuningConfig }) {
  return (
    <div className="border-t px-6 pt-4">
      <h3 className="text-xs font-medium text-muted-foreground">
        Chỉ đọc · chỉnh trong <span className="font-mono">.env</span>
      </h3>
      <dl className="mt-1 divide-y">
        {CHUNK_ROWS.map((row) => {
          const value = config.chunking[row.key];
          return (
            <div key={row.key} className="flex items-start justify-between gap-3 py-2.5">
              <dt className="min-w-0">
                <div className="text-[13px] leading-snug text-foreground">{row.label}</div>
                <div className="mt-0.5 font-mono text-[11px] text-muted-foreground/80 [overflow-wrap:anywhere]">{row.name}</div>
              </dt>
              <dd className="shrink-0 text-sm font-medium tabular-nums">{typeof value === "boolean" ? (value ? "Bật" : "Tắt") : value}</dd>
            </div>
          );
        })}
      </dl>
    </div>
  );
}
