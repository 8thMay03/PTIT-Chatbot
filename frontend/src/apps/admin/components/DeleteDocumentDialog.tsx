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
import type { DocumentMetadata } from "@/api/types";

/** A5b: xóa là xóa mềm (mục 2.2.3). */
export function DeleteDocumentDialog({
  open,
  meta,
  groupName,
  onOpenChange,
  onDone,
}: {
  open: boolean;
  meta: DocumentMetadata;
  groupName: string;
  onOpenChange: (open: boolean) => void;
  onDone: () => void;
}) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const confirm = async () => {
    setBusy(true);
    setError("");
    try {
      await documentsApi.softDelete(meta.id);
      notify.success("Đã chuyển tài liệu sang trạng thái đã xóa");
      onDone();
    } catch (err) {
      const msg = errorMessage(err);
      setError(msg);
      notify.error("Không xóa được tài liệu", msg);
      setBusy(false);
    }
  };
  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent role="alertdialog">
        <DialogHeader>
          <div className="flex items-center gap-3">
            <span className="flex size-9 shrink-0 items-center justify-center rounded-lg bg-destructive/10 text-destructive">
              <Trash2 size={18} aria-hidden="true" />
            </span>
            <DialogTitle>Xóa tài liệu này?</DialogTitle>
          </div>
          <DialogDescription>
            “{meta.title || meta.file_name}” sẽ chuyển sang trạng thái đã xóa và không còn được dùng để trả lời.
          </DialogDescription>
        </DialogHeader>
        <p className="rounded-lg border bg-muted/40 p-3 text-xs leading-relaxed text-muted-foreground">
          Các đoạn vẫn được giữ để sinh viên mở lại hội thoại cũ vẫn xem được nguồn trích dẫn. Câu trả lời đệm cùng nhóm tri thức {groupName} bị hủy
          ngay.
        </p>
        {error ? <ErrorAlert message={error} /> : null}
        <DialogFooter>
          <Button variant="outline" type="button" onClick={() => onOpenChange(false)} disabled={busy}>
            Hủy
          </Button>
          <Button variant="destructive" type="button" onClick={confirm} disabled={busy}>
            {busy ? <Loader2 className="size-4 animate-spin" aria-hidden="true" /> : null}
            Xóa tài liệu
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
