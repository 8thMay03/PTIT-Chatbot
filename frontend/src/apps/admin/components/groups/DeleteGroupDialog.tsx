import { useEffect, useState } from "react";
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
import { groups as groupsApi } from "@/api/admin";
import { errorMessage } from "@/api/errors";
import type { DatasetDeleteResult, DatasetItem } from "@/api/types";

/**
 * Xóa hẳn nhóm cùng mọi tài liệu, đoạn, vector và tệp gốc (D-01). Số tài liệu/đoạn nạp từ
 * `GET /datasets/{id}` lúc mở; nút xóa chỉ bật khi đã nạp xong để admin thấy con số trước khi xóa.
 */
export function DeleteGroupDialog({
  groupId,
  onOpenChange,
  onDeleted,
}: {
  groupId: string | null;
  onOpenChange: (open: boolean) => void;
  onDeleted: (result: DatasetDeleteResult, group: DatasetItem) => void;
}) {
  const [group, setGroup] = useState<DatasetItem | null>(null);
  const [loadError, setLoadError] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [reloadKey, setReloadKey] = useState(0);

  useEffect(() => {
    setError("");
    setBusy(false);
    setGroup(null);
    setLoadError("");
    if (!groupId) return;
    const controller = new AbortController();
    groupsApi
      .get(groupId, controller.signal)
      .then(setGroup)
      .catch((err) => !controller.signal.aborted && setLoadError(errorMessage(err)));
    return () => controller.abort();
  }, [groupId, reloadKey]);

  if (!groupId) return null;

  const confirm = async () => {
    if (!group || busy) return;
    setBusy(true);
    setError("");
    try {
      onDeleted(await groupsApi.remove(group.id), group);
    } catch (err) {
      setError(errorMessage(err));
      setBusy(false);
    }
  };

  return (
    <Dialog open onOpenChange={(next) => !busy && onOpenChange(next)}>
      <DialogContent role="alertdialog" className="max-h-[90dvh] overflow-y-auto">
        <DialogHeader>
          <div className="flex items-center gap-3">
            <span className="flex size-9 shrink-0 items-center justify-center rounded-lg bg-destructive/10 text-destructive">
              <Trash2 size={18} aria-hidden="true" />
            </span>
            <DialogTitle className="min-w-0 break-words">
              {group ? `Xóa nhóm “${group.name}”?` : "Xóa nhóm tri thức?"}
            </DialogTitle>
          </div>
          <DialogDescription>
            {group
              ? `Nhóm bị xóa cùng ${group.document_count} tài liệu và ${group.chunk_count} đoạn. Không hoàn tác được.`
              : "Đang kiểm tra số tài liệu và đoạn sẽ bị xóa…"}
          </DialogDescription>
        </DialogHeader>

        {loadError ? (
          <ErrorAlert
            message={`Không tải được thông tin nhóm. ${loadError}`}
            guidance=""
            action={
              <Button type="button" variant="outline" size="sm" onClick={() => setReloadKey((key) => key + 1)}>
                Thử lại
              </Button>
            }
          />
        ) : !group ? (
          <p className="flex items-center gap-2 text-[13px] text-[var(--muted-foreground)]" role="status">
            <Loader2 className="size-4 animate-spin" aria-hidden="true" />
            Đang tải thông tin nhóm…
          </p>
        ) : (
          <ul className="list-disc space-y-1 rounded-lg border bg-muted/40 py-3 pr-3 pl-7 text-xs leading-relaxed text-muted-foreground">
            <li>Tài liệu ở mọi trạng thái, tệp gốc và vector đã nhúng của nhóm bị xóa vĩnh viễn.</li>
            <li>Hội thoại cũ vẫn còn nhưng mất liên kết tới các đoạn trích dẫn từ nhóm này.</li>
            <li>Câu hỏi gợi ý của nhóm được giữ lại nhưng không còn gắn với nhóm nào.</li>
            {group.is_default ? (
              <li className="font-medium text-[var(--foreground)]">
                Đây là nhóm mặc định. Sau khi xóa, hệ thống không còn phòng ban dự phòng để chỉ cho sinh viên cho tới khi
                bạn đặt nhóm mặc định khác.
              </li>
            ) : null}
          </ul>
        )}

        {error ? <ErrorAlert message={error} guidance="" /> : null}
        <DialogFooter>
          <Button variant="outline" type="button" onClick={() => onOpenChange(false)} disabled={busy}>
            Hủy
          </Button>
          <Button variant="destructive" type="button" onClick={() => void confirm()} disabled={busy || !group}>
            {busy ? <Loader2 className="size-4 animate-spin" aria-hidden="true" /> : null}
            Xóa nhóm
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
