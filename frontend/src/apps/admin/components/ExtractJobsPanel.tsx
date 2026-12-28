import { useEffect, useRef, useState } from "react";
import { CircleAlert, CircleCheck, Loader2 } from "lucide-react";
import { cn } from "@/lib/utils";
import { documents as documentsApi } from "@/api/admin";
import { errorMessage } from "@/api/errors";
import type { ParseJob } from "@/api/types";

const POLL_MS = 1500;
/** Khi nhóm không có job nào đang chạy thì hỏi thưa hơn để không spam API. */
const IDLE_POLL_MS = 8000;
/** Giữ dòng "Hoàn tất"/"Thất bại" một lúc để admin kịp đọc trước khi biến mất. */
const NOTE_MS = 6000;
const ACTIVE = new Set(["queued", "running"]);

const isActive = (job: ParseJob) => ACTIVE.has(job.status);

/** Nhãn việc đang chạy theo loại job. */
function jobLabel(job: ParseJob): string {
  if (job.kind === "embed") return "Nhúng lại vector";
  if (job.kind === "graph") return "Cập nhật đồ thị tri thức";
  if (job.kind === "upload") return "Tải lên và trích xuất";
  return "Trích xuất tài liệu";
}

function ProgressBar({ value, className }: { value: number; className?: string }) {
  const percent = Math.max(0, Math.min(100, value));
  return (
    <div
      role="progressbar"
      aria-valuemin={0}
      aria-valuemax={100}
      aria-valuenow={percent}
      className={cn("h-1.5 w-full overflow-hidden rounded-full bg-[var(--muted)]", className)}
    >
      <div
        className="h-full rounded-full bg-[var(--primary)] transition-[width] duration-500 ease-out"
        style={{ width: `${percent}%` }}
      />
    </div>
  );
}

interface Note {
  id: string;
  ok: boolean;
  text: string;
}

/**
 * Theo dõi job trích xuất đang chạy của một nhóm bằng thanh tiến trình.
 * Job chạy ở backend nên admin có thể rời hộp thoại hoặc tải lại trang.
 */
export function ExtractJobsPanel({
  groupId,
  onFinished,
}: {
  groupId: string;
  /** Gọi khi một job xong để danh sách tài liệu tải lại trạng thái mới. */
  onFinished: () => void;
}) {
  const [jobs, setJobs] = useState<ParseJob[] | null>(null);
  const [note, setNote] = useState<Note | null>(null);
  const [error, setError] = useState("");
  const finishedRef = useRef(onFinished);
  finishedRef.current = onFinished;

  useEffect(() => {
    let alive = true;
    let timer: number | undefined;
    // id → trạng thái lần trước, để biết job nào vừa xong.
    let previous = new Map<string, string>();

    const poll = async () => {
      try {
        const data = await documentsApi.jobs({ dataset_id: groupId, limit: 20 });
        if (!alive) return;
        setError("");
        setJobs(data.jobs);
        let justFinished: ParseJob | null = null;
        for (const job of data.jobs) {
          const before = previous.get(job.id);
          if (before !== undefined && ACTIVE.has(before) && !isActive(job)) justFinished = job;
        }
        previous = new Map(data.jobs.map((job) => [job.id, job.status]));
        const running = data.jobs.some(isActive);
        if (justFinished) {
          finishedRef.current();
          setNote({
            id: justFinished.id,
            ok: justFinished.status === "succeeded",
            text:
              justFinished.status === "succeeded"
                ? `Đã xong ${justFinished.file_name ?? "tài liệu"}`
                : justFinished.kind === "graph"
                  ? `Cập nhật đồ thị thất bại: ${justFinished.error || "lỗi không rõ"}. Tài liệu vẫn được nạp; chia đoạn lại để thử lại.`
                  : justFinished.error || "Trích xuất thất bại",
          });
          window.setTimeout(() => alive && setNote((current) => (current?.id === justFinished?.id ? null : current)), NOTE_MS);
        }
        if (alive) timer = window.setTimeout(poll, running || justFinished ? POLL_MS : IDLE_POLL_MS);
      } catch (err) {
        if (alive) {
          setError(errorMessage(err));
          timer = window.setTimeout(poll, IDLE_POLL_MS);
        }
      }
    };

    void poll();
    return () => {
      alive = false;
      if (timer) window.clearTimeout(timer);
    };
  }, [groupId]);

  const active = (jobs ?? []).filter(isActive);
  const hasUpload = active.some((job) => job.kind === "upload");
  if (!error && active.length === 0 && !note) return null;

  return (
    <section
      aria-label="Tiến trình trích xuất"
      className="space-y-3 rounded-[var(--v2-radius)] border border-[var(--border-subtle)] bg-[var(--card)] px-4 py-3.5"
    >
      {error ? <p className="text-[13px] text-destructive">{error}</p> : null}
      {active.map((job) => (
        <div key={job.id} className="space-y-1.5">
          <div className="flex flex-wrap items-center gap-2 text-[13px]">
            <Loader2 className="size-3.5 shrink-0 animate-spin text-[var(--primary)]" aria-hidden="true" />
            <span className="font-medium text-[var(--foreground)]">{jobLabel(job)}</span>
            <span className="truncate text-[var(--muted-foreground)]">{job.file_name}</span>
            <span className="ml-auto tabular-nums text-[var(--muted-foreground)]">{job.progress}%</span>
          </div>
          <ProgressBar value={job.progress} />
          <p className="text-xs text-[var(--muted-foreground)]">{job.progress_message || "Đang chờ trong hàng đợi"}</p>
        </div>
      ))}
      {note ? (
        <div className="flex items-start gap-2 text-[13px]" role="status">
          {note.ok ? (
            <CircleCheck className="mt-0.5 size-4 shrink-0 text-[var(--ui-success)]" aria-hidden="true" />
          ) : (
            <CircleAlert className="mt-0.5 size-4 shrink-0 text-destructive" aria-hidden="true" />
          )}
          <span className={cn(note.ok ? "text-[var(--foreground)]" : "text-destructive")}>{note.text}</span>
        </div>
      ) : null}
      {hasUpload ? (
        <p className="text-xs text-[var(--muted-foreground)]">
          Có thể tải lại trang hoặc chuyển màn khác; tài liệu vẫn được trích xuất ở máy chủ.
        </p>
      ) : null}
    </section>
  );
}
