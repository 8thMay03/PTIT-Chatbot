import { useEffect, useId, useMemo, useRef, useState } from "react";
import { Calendar as CalendarIcon, Check, Loader2, Plus, X } from "lucide-react";
import { motion } from "motion/react";
import { cn } from "cn";
import { useMotionPresets } from "@/components/app";
import { Button, buttonVariants } from "@/components/ui/button";
import { Calendar } from "@/components/ui/calendar";
import {
  Command,
  CommandEmpty,
  CommandGroup,
  CommandInput,
  CommandItem,
  CommandList,
} from "@/components/ui/command";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Popover, PopoverContent, PopoverTrigger } from "@/components/ui/popover";
import { ToggleGroup, ToggleGroupItem } from "@/components/ui/toggle-group";
import { documents as documentsApi } from "../api/adminApi";
import { errorMessage } from "../api/http";
import type { AudienceItem, DocumentMetadataUpdate, KnowledgeGroup, ParseJob } from "../api/types";
import { MAJORS, majorName } from "./majors";

// Định dạng backend nhận (parsers: PDF, DOCX qua Docling/LlamaParse); UC07 2a.
export const ACCEPT = ".pdf,.docx";
export const ACCEPTED_EXT = [".pdf", ".docx"];

export function isAccepted(file: File): boolean {
  const name = file.name.toLowerCase();
  return ACCEPTED_EXT.some((ext) => name.endsWith(ext));
}

export type StepState = "todo" | "running" | "done" | "failed";

export interface IngestResult {
  documentId: string;
  needsReview: boolean;
}

const sleep = (ms: number) => new Promise((resolve) => setTimeout(resolve, ms));

async function waitForJob(job: ParseJob): Promise<ParseJob> {
  let current = job;
  while (current.status === "queued" || current.status === "running") {
    await sleep(1500);
    current = await documentsApi.job(current.id);
  }
  return current;
}

/**
 * UC07 b2–b6: tải lên → trích xuất (job nền) → lưu metadata → chia đoạn, lập chỉ mục, kích hoạt.
 * Bản scan (is_scanned) dừng ở "chờ kiểm tra" để quản trị viên xác nhận (3a).
 */
export async function ingestDocument(
  file: File,
  groupId: string,
  metadata: DocumentMetadataUpdate,
  onStep: (index: number, state: StepState) => void
): Promise<IngestResult> {
  onStep(0, "running");
  let job: ParseJob;
  try {
    job = await documentsApi.upload(file, groupId);
  } catch (err) {
    onStep(0, "failed");
    throw err;
  }
  onStep(0, "done");
  onStep(1, "running");
  let finished: ParseJob;
  try {
    finished = await waitForJob(job);
  } catch (err) {
    onStep(1, "failed");
    throw err;
  }
  const documentId = finished.document_id ?? finished.result?.id ?? null;
  if (finished.status !== "succeeded" || !documentId) {
    onStep(1, "failed");
    throw Object.assign(new Error(finished.error || "Không trích xuất được nội dung."), { documentId, stage: "extract" });
  }
  onStep(1, "done");
  let docMeta: { is_scanned?: boolean } | null = null;
  try {
    await documentsApi.updateMetadata(documentId, metadata);
    docMeta = await documentsApi.metadata(documentId);
  } catch (err) {
    const cause = err instanceof Error ? err : new Error(errorMessage(err));
    throw Object.assign(cause, { documentId, stage: "metadata" });
  }
  // Bản scan được backend gắn is_scanned sau trích xuất; không dùng giá trị từ form.
  if (docMeta?.is_scanned) return { documentId, needsReview: true };
  // Chia đoạn và lập chỉ mục chạy trong một lời gọi API nên hai bước cùng chạy và cùng lỗi.
  onStep(2, "running");
  onStep(3, "running");
  try {
    await documentsApi.chunk(documentId);
  } catch (err) {
    onStep(2, "failed");
    onStep(3, "failed");
    const cause = err instanceof Error ? err : new Error(errorMessage(err));
    throw Object.assign(cause, { documentId, stage: "index" });
  }
  onStep(2, "done");
  onStep(3, "done");
  onStep(4, "done");
  return { documentId, needsReview: false };
}

export function StepRow({ state, title, sub }: { state: StepState; title: string; sub?: string }) {
  const presets = useMotionPresets();
  return (
    <div className={cn("flex items-start gap-3 transition-opacity", state === "todo" && "opacity-60")} data-step-state={state}>
      {state === "done" ? (
        <motion.span
          {...presets.pop}
          data-step-badge="done"
          className="mt-0.5 flex size-5 shrink-0 items-center justify-center rounded-full bg-emerald-500/15 text-emerald-700"
        >
          <Check size={12} aria-hidden="true" />
        </motion.span>
      ) : state === "running" ? (
        <span
          data-step-badge="running"
          className="mt-0.5 flex size-5 shrink-0 items-center justify-center rounded-full bg-primary/10 text-primary"
        >
          <Loader2 size={12} className="animate-spin" aria-hidden="true" />
        </span>
      ) : state === "failed" ? (
        <span
          data-step-badge="failed"
          className="mt-0.5 flex size-5 shrink-0 items-center justify-center rounded-full bg-destructive/15 text-destructive"
        >
          <X size={12} aria-hidden="true" />
        </span>
      ) : (
        <span
          data-step-badge="todo"
          className="mt-0.5 flex size-5 shrink-0 items-center justify-center rounded-full border border-border bg-muted/40"
        >
          <span className="size-1.5 rounded-full bg-muted-foreground/50" />
        </span>
      )}
      <div className="min-w-0 flex-1">
        <div className="text-[13px] font-medium leading-snug text-foreground">{title}</div>
        {sub ? <div className="mt-0.5 text-xs text-muted-foreground">{sub}</div> : null}
      </div>
    </div>
  );
}

/** Các khóa hiện hành: năm nay và năm khóa trước (mã khóa theo năm tuyển sinh, Dyy). */
export function recentCohorts(now = new Date()): string[] {
  const fullYear = now.getFullYear();
  return Array.from({ length: 6 }, (_, i) => `D${String((fullYear - 5 + i) % 100).padStart(2, "0")}`);
}

export interface AudienceValue {
  cohorts: string[];
  majors: string[];
}

/** Khóa × ngành → bản ghi audiences; danh sách rỗng nghĩa là áp dụng cho tất cả. */
export function toAudienceItems(value: AudienceValue): AudienceItem[] {
  const cohorts = value.cohorts.length ? value.cohorts : [null];
  const majors = value.majors.length ? value.majors : [null];
  return cohorts.flatMap((cohort) => majors.map((major) => ({ cohort, major }))).filter((item) => item.cohort || item.major);
}

export function fromAudienceItems(items: AudienceItem[]): AudienceValue {
  const docLevel = items.filter((item) => !item.chunk_id);
  return {
    cohorts: [...new Set(docLevel.map((a) => a.cohort).filter((c): c is string => !!c))].sort(),
    majors: [...new Set(docLevel.map((a) => a.major).filter((m): m is string => !!m))].sort(),
  };
}

export function sameAudience(a: AudienceValue, b: AudienceValue): boolean {
  const key = (v: AudienceValue) => `${[...v.cohorts].sort().join(",")}|${[...v.majors].sort().join(",")}`;
  return key(a) === key(b);
}

function toggle(list: string[], item: string): string[] {
  return list.includes(item) ? list.filter((x) => x !== item) : [...list, item];
}

/** Chọn đối tượng áp dụng (UC07 b1): khóa (ToggleGroup) và ngành (Command multi-select), gửi mã lên CSDL. */
export function AudiencePicker({ value, onChange, compact }: { value: AudienceValue; onChange: (v: AudienceValue) => void; compact?: boolean }) {
  const cohorts = [...new Set([...recentCohorts(), ...value.cohorts])].sort();
  return (
    <div className="space-y-3">
      <div className="space-y-1.5">
        <Label className="text-xs text-muted-foreground">{compact ? "Đối tượng áp dụng" : "Khóa tuyển sinh"}</Label>
        <div className="flex flex-wrap items-center gap-1.5">
          <Button
            type="button"
            size="sm"
            variant={value.cohorts.length === 0 ? "default" : "outline"}
            className="h-7 rounded-full px-3 text-xs font-normal"
            aria-pressed={value.cohorts.length === 0}
            onClick={() => onChange({ ...value, cohorts: [] })}
          >
            Tất cả khóa
          </Button>
          <ToggleGroup
            type="multiple"
            spacing={1}
            value={value.cohorts}
            onValueChange={(next) => onChange({ ...value, cohorts: next })}
            className="flex flex-wrap items-center gap-1.5"
          >
            {cohorts.map((cohort) => {
              const active = value.cohorts.includes(cohort);
              return (
                <ToggleGroupItem
                  key={cohort}
                  value={cohort}
                  variant="outline"
                  size="sm"
                  aria-pressed={active}
                  className={cn(
                    "h-7 rounded-full px-3 text-xs font-normal",
                    active && "border-primary bg-primary text-primary-foreground hover:bg-primary/90 hover:text-primary-foreground"
                  )}
                >
                  {cohort}
                </ToggleGroupItem>
              );
            })}
          </ToggleGroup>
          {compact ? <MajorPicker value={value} onChange={onChange} /> : null}
        </div>
      </div>
      {compact ? null : (
        <div className="space-y-1.5">
          <Label className="text-xs text-muted-foreground">Ngành học</Label>
          <div className="flex flex-wrap items-center gap-1.5">
            <MajorPicker value={value} onChange={onChange} />
          </div>
        </div>
      )}
    </div>
  );
}

function MajorPicker({ value, onChange }: { value: AudienceValue; onChange: (v: AudienceValue) => void }) {
  const [open, setOpen] = useState(false);
  const selected = new Set(value.majors);
  const available = MAJORS.filter((item) => !selected.has(item.code));
  return (
    <>
      <Button
        type="button"
        size="sm"
        variant={value.majors.length === 0 ? "default" : "outline"}
        className="h-7 rounded-full px-3 text-xs font-normal"
        aria-pressed={value.majors.length === 0}
        onClick={() => onChange({ ...value, majors: [] })}
      >
        Tất cả ngành
      </Button>
      {value.majors.map((major) => (
        <Button
          key={major}
          type="button"
          size="sm"
          variant="default"
          className="h-7 rounded-full px-3 text-xs font-normal"
          aria-pressed="true"
          onClick={() => onChange({ ...value, majors: toggle(value.majors, major) })}
        >
          {majorName(major)} ×
        </Button>
      ))}
      <Popover open={open} onOpenChange={setOpen}>
        <PopoverTrigger
          type="button"
          aria-label="Thêm ngành"
          disabled={available.length === 0}
          className={cn(buttonVariants({ variant: "outline", size: "sm" }), "h-7 rounded-full px-3 text-xs font-normal")}
        >
          <Plus className="size-3" aria-hidden="true" />
          Thêm ngành…
        </PopoverTrigger>
        <PopoverContent className="w-72 p-0" align="start">
          <Command>
            <CommandInput placeholder="Tìm ngành theo tên hoặc mã..." />
            <CommandList>
              <CommandEmpty>Không tìm thấy ngành.</CommandEmpty>
              <CommandGroup>
                {MAJORS.map((item) => {
                  const isPicked = selected.has(item.code);
                  return (
                    <CommandItem
                      key={item.code}
                      value={`${item.name} ${item.code}`}
                      onSelect={() => {
                        onChange({ ...value, majors: toggle(value.majors, item.code) });
                      }}
                    >
                      <Check className={cn("size-3.5 text-primary", isPicked ? "opacity-100" : "opacity-0")} aria-hidden="true" />
                      <span className="truncate">{item.name} ({item.code})</span>
                    </CommandItem>
                  );
                })}
              </CommandGroup>
            </CommandList>
          </Command>
        </PopoverContent>
      </Popover>
    </>
  );
}

const SELECT_CLS =
  "flex h-9 w-full rounded-md border border-input bg-transparent px-3 py-1 text-sm shadow-xs transition-[color,box-shadow] outline-none focus-visible:border-ring focus-visible:ring-[3px] focus-visible:ring-ring/50 disabled:cursor-not-allowed disabled:opacity-50";

function parseIsoDate(iso: string): Date | undefined {
  const match = /^(\d{4})-(\d{2})-(\d{2})$/.exec(iso);
  if (!match) return undefined;
  return new Date(Number(match[1]), Number(match[2]) - 1, Number(match[3]));
}

function toIsoDate(date: Date): string {
  const y = date.getFullYear();
  const m = String(date.getMonth() + 1).padStart(2, "0");
  const d = String(date.getDate()).padStart(2, "0");
  return `${y}-${m}-${d}`;
}

function formatDisplayDate(iso: string): string {
  const match = /^(\d{4})-(\d{2})-(\d{2})$/.exec(iso);
  return match ? `${match[3]}/${match[2]}/${match[1]}` : iso;
}

/** Trường chọn ngày dạng Calendar popover, trả ISO YYYY-MM-DD. */
export function DatePickerField({
  label,
  hint,
  value,
  onChange,
  placeholder = "Chọn ngày",
  clearable = false,
}: {
  label: string;
  hint?: string;
  value: string;
  onChange: (iso: string) => void;
  placeholder?: string;
  clearable?: boolean;
}) {
  const id = useId();
  const [open, setOpen] = useState(false);
  const selected = parseIsoDate(value);

  return (
    <div className="space-y-1.5">
      <Label htmlFor={id}>
        {label}
        {hint ? <span className="font-normal text-muted-foreground"> {hint}</span> : null}
      </Label>
      <Popover open={open} onOpenChange={setOpen}>
        <PopoverTrigger
          id={id}
          type="button"
          aria-label={label}
          className={cn(
            buttonVariants({ variant: "outline" }),
            "h-9 w-full justify-between px-3 font-normal",
            !value && "text-muted-foreground"
          )}
        >
          <span>{value ? formatDisplayDate(value) : placeholder}</span>
          <CalendarIcon className="size-4 opacity-60" aria-hidden="true" />
        </PopoverTrigger>
        <PopoverContent className="w-auto p-0" align="start">
          <Calendar
            mode="single"
            selected={selected}
            defaultMonth={selected}
            captionLayout="dropdown"
            onSelect={(date) => {
              onChange(date ? toIsoDate(date) : "");
              setOpen(false);
            }}
          />
          {clearable && value ? (
            <div className="border-t p-2 text-right">
              <Button
                type="button"
                variant="ghost"
                size="sm"
                className="h-7 text-xs"
                onClick={() => {
                  onChange("");
                  setOpen(false);
                }}
              >
                Xóa ngày
              </Button>
            </div>
          ) : null}
        </PopoverContent>
      </Popover>
    </div>
  );
}

const OTHER_SOURCE = "__other__";

/** Chọn đơn vị ban hành theo phòng ban của nhóm tri thức, hoặc nhập tay khi chọn Khác. */
export function SourceField({
  value,
  onChange,
  groups,
  groupId,
}: {
  value: string;
  onChange: (value: string) => void;
  groups: KnowledgeGroup[];
  groupId: string;
}) {
  const selectId = useId();
  const [manualOther, setManualOther] = useState(false);
  // Chỉ tự điền phòng ban mặc định khi quản trị viên chưa sửa ô nguồn.
  const autoRef = useRef(value === "");
  const departments = useMemo(() => [...new Set(groups.map((g) => g.department.trim()).filter(Boolean))], [groups]);
  const selectedDept = groups.find((g) => g.id === groupId)?.department.trim() ?? "";

  useEffect(() => {
    if (!autoRef.current || manualOther) return;
    if (selectedDept && value !== selectedDept) {
      onChange(selectedDept);
    } else if (!selectedDept && value !== "" && departments.includes(value)) {
      onChange("");
    }
  }, [groupId, selectedDept, manualOther, value, onChange, departments]);

  const trimmed = value.trim();
  const isCustom = manualOther || (trimmed !== "" && groups.length > 0 && !departments.includes(trimmed));
  const selectValue = isCustom ? OTHER_SOURCE : departments.includes(trimmed) ? trimmed : "";

  return (
    <div className="space-y-1.5">
      <Label htmlFor={selectId}>Nguồn ban hành</Label>
      <select
        id={selectId}
        className={SELECT_CLS}
        value={selectValue}
        onChange={(e) => {
          const picked = e.target.value;
          autoRef.current = false;
          if (picked === OTHER_SOURCE) {
            setManualOther(true);
            if (departments.includes(value.trim())) onChange("");
          } else {
            setManualOther(false);
            onChange(picked);
          }
        }}
      >
        <option value="">— Chọn đơn vị —</option>
        {departments.map((dept) => (
          <option key={dept} value={dept}>
            {dept}
          </option>
        ))}
        <option value={OTHER_SOURCE}>Khác…</option>
      </select>
      {isCustom ? (
        <Input
          aria-label="Nguồn ban hành khác"
          placeholder="Nhập tên đơn vị ban hành"
          value={value}
          maxLength={255}
          onChange={(e) => {
            autoRef.current = false;
            onChange(e.target.value);
          }}
        />
      ) : null}
      <p className="text-xs text-muted-foreground">Đơn vị ban hành hoặc nơi lấy văn bản</p>
    </div>
  );
}

export const INDEX_SAVED_NOTE = "Tài liệu đã được lưu ở trạng thái Chờ kiểm tra. Có thể thử lại sau khi khắc phục.";

export function formatIndexFailure(message: string): string {
  return `${message} ${INDEX_SAVED_NOTE}`;
}

export function ingestError(err: unknown): {
  message: string;
  documentId: string | null;
  extract: boolean;
  stage: "extract" | "metadata" | "index" | null;
} {
  const info = err as { documentId?: string | null; stage?: string };
  const stage =
    info?.stage === "extract" || info?.stage === "metadata" || info?.stage === "index" ? info.stage : null;
  return {
    message: errorMessage(err),
    documentId: info?.documentId ?? null,
    extract: stage === "extract",
    stage,
  };
}
