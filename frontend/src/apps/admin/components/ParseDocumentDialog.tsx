import { useEffect, useState } from "react";
import { FileScan, Loader2 } from "lucide-react";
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
import type { ParserOption } from "@/api/types";
import { ParserPicker } from "@/apps/admin/components/ParserPicker";
import { firstSelection, isParserSelection } from "@/apps/admin/lib/parsers";

export interface ParseTarget {
  id: string;
  title: string | null;
  file_name: string | null;
}

/**
 * Chọn bộ trích xuất rồi xếp job trích xuất chạy nền.
 * Hộp thoại đóng ngay khi job được nhận; tiến trình theo dõi ở `ExtractJobsPanel`.
 */
export function ParseDocumentDialog({
  doc,
  onOpenChange,
  onStarted,
}: {
  doc: ParseTarget | null;
  onOpenChange: (open: boolean) => void;
  /** Gọi sau khi backend nhận job để danh sách bắt đầu theo dõi tiến trình. */
  onStarted: () => void;
}) {
  const [options, setOptions] = useState<ParserOption[]>([]);
  const [picked, setPicked] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  // `picked` gồm cả chế độ (vd. "llamaparse:agentic"); backend đọc đúng chuỗi này.
  const parserName = isParserSelection(picked, options) ? picked : firstSelection(options);

  useEffect(() => {
    if (!doc) return;
    setOptions([]);
    setPicked("");
    setError("");
    setBusy(false);
    const controller = new AbortController();
    documentsApi
      .documentParsers(doc.id, controller.signal)
      .then((data) => setOptions(data.parsers))
      .catch(() => !controller.signal.aborted && setOptions([]));
    return () => controller.abort();
  }, [doc]);

  const run = async () => {
    if (!doc || busy) return;
    setBusy(true);
    setError("");
    try {
      await documentsApi.parse(doc.id, parserName || undefined);
      notify.info("Đã bắt đầu trích xuất", "Theo dõi tiến trình ở đầu danh sách tài liệu.");
      onOpenChange(false);
      onStarted();
    } catch (err) {
      const message = errorMessage(err);
      setError(message);
      notify.error("Không bắt đầu được trích xuất", message);
      setBusy(false);
    }
  };

  return (
    <Dialog open={doc !== null} onOpenChange={(next) => (next ? undefined : !busy && onOpenChange(false))}>
      <DialogContent showCloseButton={!busy}>
        <DialogHeader>
          <div className="flex items-center gap-3">
            <span className="flex size-9 shrink-0 items-center justify-center rounded-lg bg-primary/10 text-primary">
              <FileScan size={18} aria-hidden="true" />
            </span>
            <DialogTitle>Trích xuất tài liệu</DialogTitle>
          </div>
          <DialogDescription>
            Trích xuất nội dung của “{doc?.title || doc?.file_name}” chạy ở máy chủ. Bạn có thể rời màn này
            trong khi hệ thống xử lý.
          </DialogDescription>
        </DialogHeader>
        <ParserPicker options={options} value={parserName} disabled={busy} onChange={setPicked} />
        {error ? <ErrorAlert message={error} /> : null}
        <DialogFooter>
          <Button type="button" variant="outline" onClick={() => onOpenChange(false)} disabled={busy}>
            Hủy
          </Button>
          <Button type="button" onClick={() => void run()} disabled={busy || !doc}>
            {busy ? <Loader2 className="size-4 animate-spin" aria-hidden="true" /> : null}
            Bắt đầu trích xuất
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
