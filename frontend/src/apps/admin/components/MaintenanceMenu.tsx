import { useEffect, useRef, useState } from "react";
import { Loader2, Wrench } from "lucide-react";
import { ErrorAlert } from "@/components/common";
import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { DropdownMenu, DropdownMenuContent, DropdownMenuItem, DropdownMenuTrigger } from "@/components/ui/dropdown-menu";
import { notify } from "@/lib/notify";
import { documents as documentsApi, maintenance } from "@/api/admin";
import { errorMessage } from "@/api/errors";
import type { ParseJob } from "@/api/types";

type Dialogs = "chunk" | "embed" | null;

const POLL_MS = 1500;

/**
 * Bảo trì toàn kho: chia lại đoạn mọi tài liệu và nhúng lại vector.
 * Không có mục nạp lại toàn kho từ đĩa vì thao tác đó xóa metadata, phiên bản và nguồn trích dẫn.
 */
export function MaintenanceMenu({ onChanged }: { onChanged?: () => void }) {
  const [dialog, setDialog] = useState<Dialogs>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [embedAll, setEmbedAll] = useState(false);
  const [job, setJob] = useState<ParseJob | null>(null);

  const changedRef = useRef(onChanged);
  changedRef.current = onChanged;
  const jobId = job?.id;
  const jobActive = job?.status === "queued" || job?.status === "running";

  useEffect(() => {
    if (!jobId || !jobActive) return;
    let alive = true;
    const timer = window.setInterval(() => {
      documentsApi
        .job(jobId)
        .then((next) => {
          if (!alive) return;
          setJob(next);
          if (next.status === "succeeded") {
            notify.success("Đã nhúng lại toàn kho");
            changedRef.current?.();
          } else if (next.status === "failed") {
            notify.error("Nhúng lại toàn kho thất bại", next.error ?? undefined);
          }
        })
        .catch(() => undefined);
    }, POLL_MS);
    return () => {
      alive = false;
      window.clearInterval(timer);
    };
  }, [jobId, jobActive]);

  const close = () => {
    if (busy) return;
    setDialog(null);
    setError("");
  };

  const runChunk = async () => {
    setBusy(true);
    setError("");
    try {
      const result = await maintenance.chunkAll();
      notify.success(
        "Đã chia lại đoạn toàn kho",
        `${result.documents} tài liệu, ${result.chunks} đoạn, bỏ qua ${result.skipped}.`
      );
      setDialog(null);
      onChanged?.();
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setBusy(false);
    }
  };

  const runEmbed = async () => {
    setBusy(true);
    setError("");
    try {
      setJob(await maintenance.reembed(embedAll));
      setDialog(null);
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setBusy(false);
    }
  };

  return (
    <>
      <DropdownMenu>
        <DropdownMenuTrigger asChild>
          <Button type="button" variant="outline" className="h-9 rounded-[var(--v2-radius)] px-3.5 text-sm font-medium">
            <Wrench className="size-4" aria-hidden="true" />
            Bảo trì kho
          </Button>
        </DropdownMenuTrigger>
        <DropdownMenuContent align="end">
          <DropdownMenuItem onSelect={() => setDialog("chunk")}>Chia lại đoạn toàn kho</DropdownMenuItem>
          <DropdownMenuItem onSelect={() => setDialog("embed")}>Nhúng lại toàn kho</DropdownMenuItem>
        </DropdownMenuContent>
      </DropdownMenu>

      {job ? (
        <div role="status" className="basis-full text-[13px] text-[var(--muted-foreground)]">
          <div className="flex items-center gap-2">
            {jobActive ? <Loader2 className="size-3.5 animate-spin" aria-hidden="true" /> : null}
            <span>
              Nhúng lại toàn kho:{" "}
              {job.status === "succeeded"
                ? "hoàn tất"
                : job.status === "failed"
                  ? `thất bại. ${job.error ?? ""}`
                  : `${job.progress_message ?? "đang chạy"} (${Math.round(job.progress)}%)`}
            </span>
          </div>
        </div>
      ) : null}

      <Dialog open={dialog === "chunk"} onOpenChange={(next) => !next && close()}>
        <DialogContent>
          <DialogHeader>
            <DialogTitle>Chia lại đoạn toàn kho?</DialogTitle>
            <DialogDescription>
              Chạy lại chia đoạn và nhúng cho mọi tài liệu chưa bị thay thế. Có thể mất nhiều phút và toàn bộ bộ nhớ đệm bị
              hủy. Trong lúc chạy không đóng trang. Không chạy khi đang đo thực nghiệm: kết quả đo trước và sau sẽ không so
              được.
            </DialogDescription>
          </DialogHeader>
          {error ? <ErrorAlert message={error} /> : null}
          <DialogFooter>
            <Button type="button" variant="outline" disabled={busy} onClick={close}>
              Hủy
            </Button>
            <Button type="button" disabled={busy} onClick={() => void runChunk()}>
              {busy ? <Loader2 className="size-4 animate-spin" aria-hidden="true" /> : null}
              Chia lại đoạn
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>

      <Dialog open={dialog === "embed"} onOpenChange={(next) => !next && close()}>
        <DialogContent>
          <DialogHeader>
            <DialogTitle>Nhúng lại toàn kho</DialogTitle>
            <DialogDescription>
              Chạy nền, theo dõi tiến trình ngay trên trang. Nhúng lại thay vector của các đoạn đã chọn, nên không chạy khi
              đang đo thực nghiệm.
            </DialogDescription>
          </DialogHeader>
          <div className="space-y-2 text-sm">
            <label className="flex items-center gap-2">
              <input type="radio" name="embed-scope" checked={!embedAll} onChange={() => setEmbedAll(false)} />
              Chỉ đoạn cần nhúng
            </label>
            <label className="flex items-center gap-2">
              <input type="radio" name="embed-scope" checked={embedAll} onChange={() => setEmbedAll(true)} />
              Mọi đoạn
            </label>
          </div>
          {error ? <ErrorAlert message={error} /> : null}
          <DialogFooter>
            <Button type="button" variant="outline" disabled={busy} onClick={close}>
              Hủy
            </Button>
            <Button type="button" disabled={busy} onClick={() => void runEmbed()}>
              {busy ? <Loader2 className="size-4 animate-spin" aria-hidden="true" /> : null}
              Nhúng lại
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </>
  );
}
