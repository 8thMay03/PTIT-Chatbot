import { useEffect, useId, useState } from "react";
import { Loader2 } from "lucide-react";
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
import { Label } from "@/components/ui/label";
import { documents as documentsApi } from "@/api/admin";
import { errorMessage } from "@/api/errors";
import type { DocumentItem, KnowledgeGroup } from "@/api/types";

/** Chuyển tài liệu sang nhóm tri thức khác (giữ id, đoạn và vector đã nhúng). */
export function MoveDocumentDialog({
  doc,
  groups,
  onOpenChange,
  onMoved,
}: {
  doc: DocumentItem | null;
  groups: KnowledgeGroup[];
  onOpenChange: (open: boolean) => void;
  onMoved: (target: KnowledgeGroup) => void;
}) {
  const selectId = useId();
  const [target, setTarget] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    if (doc) {
      setTarget("");
      setError("");
    }
  }, [doc]);

  if (!doc) return null;
  const options = groups.filter((group) => group.id !== doc.dataset_id);

  const confirm = async () => {
    const destination = options.find((group) => group.id === target);
    if (!destination) return;
    setBusy(true);
    setError("");
    try {
      await documentsApi.move(doc.id, destination.id);
      onMoved(destination);
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setBusy(false);
    }
  };

  return (
    <Dialog open onOpenChange={(open) => !busy && onOpenChange(open)}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>Chuyển sang nhóm khác</DialogTitle>
          <DialogDescription>
            “{doc.title || doc.file_name}” giữ nguyên các đoạn đã chia và vector đã nhúng. Câu trả lời đệm của cả hai
            nhóm bị hủy để không trả lời bằng nội dung cũ.
          </DialogDescription>
        </DialogHeader>
        <div className="space-y-1.5">
          <Label htmlFor={selectId}>Nhóm đích</Label>
          <select
            id={selectId}
            value={target}
            onChange={(event) => setTarget(event.target.value)}
            disabled={busy}
            className="h-9 w-full rounded-md border border-input bg-transparent px-3 text-sm shadow-xs outline-none focus-visible:border-ring focus-visible:ring-[3px] focus-visible:ring-ring/50"
          >
            <option value="" disabled>
              Chọn nhóm đích
            </option>
            {options.map((group) => (
              <option key={group.id} value={group.id}>
                {group.name}
                {group.is_enabled ? "" : " (đang tắt)"}
              </option>
            ))}
          </select>
        </div>
        {error ? <ErrorAlert message={error} /> : null}
        <DialogFooter>
          <Button variant="outline" type="button" onClick={() => onOpenChange(false)} disabled={busy}>
            Hủy
          </Button>
          <Button type="button" onClick={confirm} disabled={busy || !target}>
            {busy ? <Loader2 className="size-4 animate-spin" aria-hidden="true" /> : null}
            Chuyển nhóm
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
