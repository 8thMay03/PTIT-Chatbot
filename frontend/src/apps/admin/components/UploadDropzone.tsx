import { useRef, type DragEvent } from "react";
import { AlertCircle, Check, FileText, Loader2, Upload, X } from "lucide-react";
import { cn } from "@/lib/utils";
import { ErrorAlert } from "@/components/common";
import { ACCEPT, isAccepted } from "@/apps/admin/lib/ingest";

function formatFileSize(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
}

export type UploadPhase = "idle" | "storing" | "extracting" | "done" | "review" | "failed";

export interface UploadRowState {
  phase: UploadPhase;
  message?: string;
}

const PHASE_LABEL: Record<UploadPhase, string> = {
  idle: "",
  storing: "Đang tải lên…",
  extracting: "Đang trích xuất…",
  done: "Đã xong",
  review: "Cần kiểm tra nội dung",
  failed: "Lỗi",
};

export function UploadDropzone({
  files,
  rows,
  dragOver,
  busy,
  onPick,
  onDragOver,
  onDragLeave,
  onDrop,
  onRemoveFile,
}: {
  files: File[];
  rows: UploadRowState[];
  dragOver: boolean;
  busy: boolean;
  onPick: (picked: File[]) => void;
  onDragOver: (event: DragEvent) => void;
  onDragLeave: () => void;
  onDrop: (event: DragEvent) => void;
  onRemoveFile: (index: number) => void;
}) {
  const inputRef = useRef<HTMLInputElement>(null);
  const hasInvalid = files.some((file) => !isAccepted(file));

  return (
    <section className="space-y-3 p-6">
      <h2 className="text-sm font-medium text-foreground">1. Tệp tài liệu</h2>
      <div
        className={cn(
          "flex cursor-pointer flex-col items-center justify-center gap-2 rounded-xl border-2 border-dashed p-6 text-center transition-colors outline-none focus-visible:border-ring focus-visible:ring-[3px] focus-visible:ring-ring/50",
          hasInvalid
            ? "border-destructive bg-destructive/5"
            : dragOver
              ? "border-primary bg-primary/5"
              : "border-border bg-muted/20 hover:border-primary/50 hover:bg-muted/35"
        )}
        onDragOver={onDragOver}
        onDragLeave={onDragLeave}
        onDrop={onDrop}
        onClick={() => inputRef.current?.click()}
        role="button"
        tabIndex={0}
        onKeyDown={(e) => {
          if (e.key === "Enter" || e.key === " ") {
            e.preventDefault();
            inputRef.current?.click();
          }
        }}
      >
        <span className="flex size-10 items-center justify-center rounded-xl bg-primary/10 text-primary">
          <Upload size={18} aria-hidden="true" />
        </span>
        <div className="text-sm font-medium text-foreground">Chọn hoặc kéo thả tệp vào đây</div>
        <div className="text-xs text-muted-foreground">Hỗ trợ tệp PDF, DOCX, Markdown (.md), văn bản (.txt) hoặc bản scan; chọn được nhiều tệp</div>
        <input
          ref={inputRef}
          type="file"
          accept={ACCEPT}
          multiple
          hidden
          onChange={(e) => {
            onPick(Array.from(e.target.files ?? []));
            e.target.value = "";
          }}
        />
      </div>
      {files.length ? (
        <ul className="space-y-1.5">
          {files.map((file, index) => {
            const invalid = !isAccepted(file);
            const row = rows[index] ?? { phase: "idle" };
            return (
              <li
                key={`${file.name}-${file.size}-${index}`}
                className={cn(
                  "flex items-center gap-2 rounded-lg border bg-background px-3 py-1.5 text-xs shadow-xs",
                  (invalid || row.phase === "failed") && "border-destructive/50 text-destructive"
                )}
              >
                <FileText size={14} className={cn("shrink-0", invalid ? "text-destructive" : "text-primary")} aria-hidden="true" />
                <span className="truncate font-medium">{file.name}</span>
                <span className="shrink-0 text-muted-foreground">({formatFileSize(file.size)})</span>
                <span className="ml-auto flex shrink-0 items-center gap-1.5">
                  {row.phase === "storing" || row.phase === "extracting" ? (
                    <Loader2 size={12} className="animate-spin text-muted-foreground" aria-hidden="true" />
                  ) : row.phase === "done" || row.phase === "review" ? (
                    <Check size={12} className="text-primary" aria-hidden="true" />
                  ) : row.phase === "failed" || invalid ? (
                    <AlertCircle size={12} aria-hidden="true" />
                  ) : null}
                  <span className={row.phase === "failed" || invalid ? "" : "text-muted-foreground"}>
                    {invalid ? "Không hỗ trợ" : PHASE_LABEL[row.phase]}
                  </span>
                  {!busy ? (
                    <button
                      type="button"
                      aria-label={`Bỏ tệp ${file.name}`}
                      className="rounded p-0.5 text-muted-foreground hover:bg-muted hover:text-foreground"
                      onClick={() => onRemoveFile(index)}
                    >
                      <X size={12} aria-hidden="true" />
                    </button>
                  ) : null}
                </span>
              </li>
            );
          })}
        </ul>
      ) : null}
      {files.some((file) => !isAccepted(file)) ? (
        <ErrorAlert message="Định dạng không được hỗ trợ. Chỉ nhận PDF, DOCX, Markdown (.md), văn bản (.txt) hoặc bản scan. Tệp chưa được lưu." />
      ) : null}
      {rows.some((row) => row.phase === "failed" && row.message) ? (
        <ul className="space-y-1">
          {rows.map((row, index) =>
            row.phase === "failed" && row.message ? (
              <li key={index}>
                <ErrorAlert message={`${files[index]?.name ?? "Tệp"}: ${row.message}`} />
              </li>
            ) : null
          )}
        </ul>
      ) : null}
    </section>
  );
}
