import { useState } from "react";
import { Loader2, Trash2 } from "lucide-react";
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
import { notify } from "@/lib/notify";
import { documents as documentsApi } from "@/api/admin";
import { errorMessage } from "@/api/errors";

/** Phần tối thiểu của một tài liệu để xác nhận xóa; `DocumentMetadata` và `DocumentItem` đều khớp. */
export interface DeletableDocument {
  id: string;
  title: string | null;
  file_name: string | null;
}

/**
 * A5b: xóa hẳn tài liệu khỏi kho (CN07).
 * Bản ghi, toàn bộ đoạn đã chia, vector và tệp nguồn bị xóa nên không hoàn tác được;
 * hội thoại cũ đã dẫn tới tài liệu này mất liên kết trích dẫn.
 */
export function DeleteDocumentDialog({
  open,
  meta,
  groupName,
  onOpenChange,
  onDone,
}: {
  open: boolean;
  meta: DeletableDocument;
  groupName: string;
  onOpenChange: (open: boolean) => void;
  onDone: () => void;
}) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  const run = async () => {
    setBusy(true);
    setError("");
    try {
      await documentsApi.remove(meta.id);
      notify.success("Đã xóa tài liệu");
      onDone();
    } catch (err) {
      const msg = errorMessage(err);
      setError(msg);
      notify.error("Không xóa được tài liệu", msg);
      setBusy(false);
    }
  };

  return (
    <Dialog open={open} onOpenChange={(next) => !busy && onOpenChange(next)}>
      <DialogContent role="alertdialog">
        <DialogHeader>
          <div className="flex items-center gap-3">
            <span className="flex size-9 shrink-0 items-center justify-center rounded-lg bg-destructive/10 text-destructive">
              <Trash2 size={18} aria-hidden="true" />
            </span>
            <DialogTitle>Xóa tài liệu này?</DialogTitle>
          </div>
          <DialogDescription>
            “{meta.title || meta.file_name}” sẽ bị xóa khỏi kho cùng toàn bộ đoạn đã chia và tệp nguồn.
            Không hoàn tác được.
          </DialogDescription>
        </DialogHeader>
        <p className="rounded-lg border bg-muted/40 p-3 text-xs leading-relaxed text-muted-foreground">
          Hội thoại cũ đã dẫn tới tài liệu này sẽ mất liên kết trích dẫn. Câu trả lời đệm cùng nhóm tri thức{" "}
          {groupName} bị hủy ngay.
        </p>
        {error ? <ErrorAlert message={error} /> : null}
        <DialogFooter>
          <Button variant="outline" type="button" onClick={() => onOpenChange(false)} disabled={busy}>
            Hủy
          </Button>
          <Button variant="destructive" type="button" onClick={() => void run()} disabled={busy}>
            {busy ? <Loader2 className="size-4 animate-spin" aria-hidden="true" /> : null}
            Xóa tài liệu
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
