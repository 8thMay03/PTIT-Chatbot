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
import { documents as documentsApi } from "@/api/admin";
import { errorMessage } from "@/api/errors";
import type { BulkDeleteResult, DocumentItem, ParserOption } from "@/api/types";
import { ParserPicker } from "@/apps/admin/components/ParserPicker";
import { deletePlan } from "@/apps/admin/lib/bulkDocuments";
import { firstSelection, isParserSelection } from "@/apps/admin/lib/parsers";

/**
 * Xác nhận xóa hàng loạt. Xóa là xóa hẳn khỏi kho (đoạn, vector, tệp nguồn) nên
 * hộp thoại nêu rõ số tài liệu bị xóa và số giữ lại để xem lịch sử phiên bản.
 */
export function BulkDeleteDialog({
  docs,
  onClose,
  onDone,
}: {
  docs: DocumentItem[] | null;
  onClose: () => void;
  onDone: (result: BulkDeleteResult) => void;
}) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    if (docs) setError("");
  }, [docs]);

  if (!docs) return null;
  const { removable, locked } = deletePlan(docs);
  if (removable.length === 0) return null;

  const run = async () => {
    setBusy(true);
    setError("");
    try {
      onDone(await documentsApi.bulkDelete(docs.map((doc) => doc.id)));
    } catch (err) {
      setError(errorMessage(err));
      setBusy(false);
    }
  };

  return (
    <Dialog open onOpenChange={(next) => !busy && !next && onClose()}>
      <DialogContent role="alertdialog">
        <DialogHeader>
          <div className="flex items-center gap-3">
            <span className="flex size-9 shrink-0 items-center justify-center rounded-lg bg-destructive/10 text-destructive">
              <Trash2 size={18} aria-hidden="true" />
            </span>
            <DialogTitle>Xóa {removable.length} tài liệu đã chọn?</DialogTitle>
          </div>
          <DialogDescription>
            {removable.length} tài liệu sẽ bị xóa khỏi kho cùng toàn bộ đoạn đã chia và tệp nguồn.
          </DialogDescription>
        </DialogHeader>
        <p className="rounded-lg border bg-muted/40 p-3 text-xs leading-relaxed text-muted-foreground">
          {locked.length > 0
            ? `${locked.length} tài liệu đã bị thay thế sẽ được giữ lại để xem lịch sử phiên bản. `
            : ""}
          Hội thoại cũ đã dẫn tới tài liệu này sẽ mất liên kết trích dẫn. Xóa không hoàn tác được.
        </p>
        {error ? <ErrorAlert message={error} /> : null}
        <DialogFooter>
          <Button variant="outline" type="button" onClick={onClose} disabled={busy}>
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

/**
 * Chọn bộ trích xuất cho cả lô. Danh sách bộ trích xuất hợp lệ phụ thuộc định dạng tệp,
 * nên lấy theo tệp đầu tiên được chọn; tài liệu khác dùng lựa chọn này cho tới khi lỗi.
 */
export function BulkParseDialog({
  docs,
  onClose,
  onDone,
}: {
  docs: DocumentItem[] | null;
  onClose: () => void;
  onDone: (started: number, skipped: number) => void;
}) {
  const [options, setOptions] = useState<ParserOption[]>([]);
  const [picked, setPicked] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const parserName = isParserSelection(picked, options) ? picked : firstSelection(options);
  const sampleFile = docs?.[0]?.file_name ?? "";

  useEffect(() => {
    if (!docs) return;
    setOptions([]);
    setPicked("");
    setError("");
    setBusy(false);
    const controller = new AbortController();
    documentsApi
      .parsers(sampleFile, controller.signal)
      .then((data) => setOptions(data.parsers))
      .catch(() => !controller.signal.aborted && setOptions([]));
    return () => controller.abort();
  }, [docs, sampleFile]);

  if (!docs) return null;

  const run = async () => {
    setBusy(true);
    setError("");
    try {
      const result = await documentsApi.bulkParse(
        docs.map((doc) => doc.id),
        parserName || undefined
      );
      onDone(result.jobs.length, result.skipped.length);
    } catch (err) {
      setError(errorMessage(err));
      setBusy(false);
    }
  };

  return (
    <Dialog open onOpenChange={(next) => !busy && !next && onClose()}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>Trích xuất {docs.length} tài liệu đã chọn</DialogTitle>
          <DialogDescription>
            Mỗi tài liệu chạy thành một job nền; theo dõi tiến trình ở đầu danh sách. Tài liệu đang trích xuất,
            đã bị thay thế hoặc có Markdown sửa tay sẽ bị bỏ qua.
          </DialogDescription>
        </DialogHeader>
        <ParserPicker options={options} value={parserName} disabled={busy} onChange={setPicked} />
        {error ? <ErrorAlert message={error} /> : null}
        <DialogFooter>
          <Button variant="outline" type="button" onClick={onClose} disabled={busy}>
            Hủy
          </Button>
          <Button type="button" onClick={() => void run()} disabled={busy}>
            {busy ? <Loader2 className="size-4 animate-spin" aria-hidden="true" /> : null}
            Bắt đầu trích xuất
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
