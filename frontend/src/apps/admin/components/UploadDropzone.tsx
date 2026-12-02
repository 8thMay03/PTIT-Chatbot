import { useRef, type DragEvent, type ReactNode } from "react";
import { FileText, Upload, X } from "lucide-react";
import { cn } from "@/lib/utils";
import { ErrorAlert } from "@/components/common";
import { ACCEPT } from "@/apps/admin/lib/ingest";

function formatFileSize(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
}

export function UploadDropzone({
  file,
  dragOver,
  formatError,
  busy,
  onPick,
  onDragOver,
  onDragLeave,
  onDrop,
  onClearFile,
  footer,
}: {
  file: File | null;
  dragOver: boolean;
  formatError: boolean;
  busy: boolean;
  onPick: (picked: File | null | undefined) => void;
  onDragOver: (event: DragEvent) => void;
  onDragLeave: () => void;
  onDrop: (event: DragEvent) => void;
  onClearFile: () => void;
  /** Nội dung thêm dưới vùng thả tệp, ví dụ chọn bộ trích xuất. */
  footer?: ReactNode;
}) {
  const inputRef = useRef<HTMLInputElement>(null);

  return (
    <section className="space-y-3 p-6">
      <h2 className="text-sm font-medium text-foreground">1. Tệp tài liệu</h2>
      <div
        className={cn(
          "flex cursor-pointer flex-col items-center justify-center gap-2 rounded-xl border-2 border-dashed p-6 text-center transition-colors outline-none focus-visible:border-ring focus-visible:ring-[3px] focus-visible:ring-ring/50",
          formatError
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
        <div className="text-xs text-muted-foreground">Hỗ trợ tệp PDF, DOCX hoặc bản scan</div>
        <input ref={inputRef} type="file" accept={ACCEPT} hidden onChange={(e) => onPick(e.target.files?.[0])} />
        {file ? (
          <div
            className="mt-2 inline-flex max-w-full items-center gap-2 rounded-lg border bg-background px-3 py-1.5 text-xs shadow-xs"
            onClick={(e) => e.stopPropagation()}
          >
            <FileText size={14} className="shrink-0 text-primary" aria-hidden="true" />
            <span className="truncate font-medium text-foreground">{file.name}</span>
            <span className="shrink-0 text-muted-foreground">({formatFileSize(file.size)})</span>
            {!busy ? (
              <button
                type="button"
                aria-label="Bỏ chọn tệp"
                className="rounded p-0.5 text-muted-foreground hover:bg-muted hover:text-foreground"
                onClick={onClearFile}
              >
                <X size={12} aria-hidden="true" />
              </button>
            ) : null}
          </div>
        ) : null}
      </div>
      {formatError ? (
        <ErrorAlert message="Định dạng không được hỗ trợ. Chỉ nhận PDF, DOCX hoặc bản scan. Tệp chưa được lưu." />
      ) : null}
      {footer}
    </section>
  );
}
