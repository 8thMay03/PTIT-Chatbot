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
import type { DocumentStatus } from "@/api/types";

/** Phần tối thiểu của một tài liệu để xác nhận xóa; `DocumentMetadata` và `DocumentItem` đều khớp. */
export interface DeletableDocument {
  id: string;
  title: string | null;
  file_name: string | null;
  status: DocumentStatus;
}

/**
 * A5b: xóa mềm (mục 2.2.3) — giữ đoạn cho lịch sử trích dẫn.
 * Tài liệu đã xóa hoặc kẹt ở "đang xử lý" chỉ còn cách xóa hẳn khỏi kho (kèm đoạn và tệp nguồn).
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
  // Xóa hẳn chỉ dành cho bản ghi không còn dùng để trả lời: đã xóa mềm hoặc chưa nạp xong.
  const purgeOnly = meta.status === "deleted" || meta.status === "processing";

  const run = async (purge: boolean) => {
    setBusy(true);
    setError("");
    try {
      if (purge) {
        await documentsApi.remove(meta.id);
        notify.success("Đã xóa vĩnh viễn tài liệu");
      } else {
        await documentsApi.softDelete(meta.id);
        notify.success("Đã chuyển tài liệu sang trạng thái đã xóa");
      }
      onDone();
    } catch (err) {
      const msg = errorMessage(err);
      setError(msg);
      notify.error(purge ? "Không xóa được tài liệu" : "Không xóa được tài liệu", msg);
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
            <DialogTitle>{purgeOnly ? "Xóa vĩnh viễn tài liệu này?" : "Xóa tài liệu này?"}</DialogTitle>
          </div>
          <DialogDescription>
            {purgeOnly
              ? `“${meta.title || meta.file_name}” sẽ bị xóa khỏi kho cùng toàn bộ đoạn đã chia và tệp nguồn. Không hoàn tác được.`
              : `“${meta.title || meta.file_name}” sẽ chuyển sang trạng thái đã xóa và không còn được dùng để trả lời.`}
          </DialogDescription>
        </DialogHeader>
        <p className="rounded-lg border bg-muted/40 p-3 text-xs leading-relaxed text-muted-foreground">
          {purgeOnly
            ? "Hội thoại cũ đã dẫn tới tài liệu này sẽ mất liên kết trích dẫn."
            : `Các đoạn vẫn được giữ để sinh viên mở lại hội thoại cũ vẫn xem được nguồn trích dẫn. Câu trả lời đệm cùng nhóm tri thức ${groupName} bị hủy ngay.`}
        </p>
        {error ? <ErrorAlert message={error} /> : null}
        <DialogFooter>
          <Button variant="outline" type="button" onClick={() => onOpenChange(false)} disabled={busy}>
            Hủy
          </Button>
          <Button variant="destructive" type="button" onClick={() => run(purgeOnly)} disabled={busy}>
            {busy ? <Loader2 className="size-4 animate-spin" aria-hidden="true" /> : null}
            {purgeOnly ? "Xóa vĩnh viễn" : "Xóa tài liệu"}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
