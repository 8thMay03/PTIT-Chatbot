import { useState } from "react";
import { AlertTriangle, Loader2, Trash2 } from "lucide-react";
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
import { errorMessage } from "@/api/errors";
import type { ModelProfile } from "@/api/types";
import { KIND_LABELS, providerLabel } from "@/apps/admin/lib/modelCatalog";

function Consequences({ items }: { items: string[] }) {
  return (
    <ul className="space-y-1.5 rounded-lg border bg-muted/40 p-3 text-[13px] leading-relaxed text-muted-foreground">
      {items.map((item) => (
        <li key={item} className="flex gap-2">
          <span aria-hidden="true">•</span>
          <span>{item}</span>
        </li>
      ))}
    </ul>
  );
}

/** Xác nhận rồi gọi `action`; lỗi (ví dụ 409 hồ sơ đang dùng) hiện ngay trong hộp thoại. */
function useConfirmAction(action: () => Promise<void>) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const run = async () => {
    setBusy(true);
    setError("");
    try {
      await action();
    } catch (err) {
      setError(errorMessage(err));
      setBusy(false);
    }
  };
  return { busy, error, run };
}

export function DeleteProfileDialog({
  profile,
  onOpenChange,
  onConfirm,
}: {
  profile: ModelProfile;
  onOpenChange: (open: boolean) => void;
  onConfirm: () => Promise<void>;
}) {
  const { busy, error, run } = useConfirmAction(onConfirm);
  return (
    <Dialog open onOpenChange={(next) => !busy && onOpenChange(next)}>
      <DialogContent role="alertdialog">
        <DialogHeader>
          <div className="flex items-center gap-3">
            <span className="flex size-9 shrink-0 items-center justify-center rounded-lg bg-destructive/10 text-destructive">
              <Trash2 size={18} aria-hidden="true" />
            </span>
            <DialogTitle>Xóa hồ sơ “{profile.name}”?</DialogTitle>
          </div>
          <DialogDescription>
            Hồ sơ {KIND_LABELS[profile.kind]} · {providerLabel(profile.kind, profile.provider)}
            {profile.model ? ` · ${profile.model}` : ""}
          </DialogDescription>
        </DialogHeader>
        <Consequences
          items={[
            ...(profile.has_api_key ? ["Xóa luôn API key đã lưu của hồ sơ."] : []),
            "Không hoàn tác được; muốn dùng lại phải tạo hồ sơ mới.",
          ]}
        />
        {error ? <ErrorAlert message={error} guidance="" /> : null}
        <DialogFooter>
          <Button variant="outline" type="button" onClick={() => onOpenChange(false)} disabled={busy}>
            Hủy
          </Button>
          <Button variant="destructive" type="button" onClick={run} disabled={busy}>
            {busy ? <Loader2 className="animate-spin" aria-hidden="true" /> : <Trash2 aria-hidden="true" />}
            Xóa hồ sơ
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}

export function DimensionWarningDialog({
  profile,
  runningDim,
  onOpenChange,
  onConfirm,
}: {
  profile: ModelProfile;
  /** Số chiều mô hình đang nạp (hồ sơ `embedding_runtime.profile_id`), không phải cỡ cột kho. */
  runningDim: number;
  onOpenChange: (open: boolean) => void;
  onConfirm: () => Promise<void>;
}) {
  const { busy, error, run } = useConfirmAction(onConfirm);
  return (
    <Dialog open onOpenChange={(next) => !busy && onOpenChange(next)}>
      <DialogContent role="alertdialog">
        <DialogHeader>
          <div className="flex items-center gap-3">
            <span className="flex size-9 shrink-0 items-center justify-center rounded-lg bg-amber-100 text-amber-800">
              <AlertTriangle size={18} aria-hidden="true" />
            </span>
            <DialogTitle>Dùng “{profile.name}”?</DialogTitle>
          </div>
          <DialogDescription>
            Hồ sơ này tạo vector {profile.dimension} chiều, khác {runningDim} chiều của mô hình đang chạy.
          </DialogDescription>
        </DialogHeader>
        <Consequences
          items={[
            "Có hiệu lực sau khi khởi động lại backend.",
            "Sau khi khởi động lại, các đoạn đã nhúng bằng mô hình cũ không truy xuất được cho tới khi nhúng lại toàn kho.",
            "Áp dụng cho toàn hệ thống, kể cả sinh viên đang hỏi.",
          ]}
        />
        {error ? <ErrorAlert message={error} guidance="" /> : null}
        <DialogFooter>
          <Button variant="outline" type="button" onClick={() => onOpenChange(false)} disabled={busy}>
            Hủy
          </Button>
          <Button type="button" onClick={run} disabled={busy}>
            {busy ? <Loader2 className="animate-spin" aria-hidden="true" /> : null}
            Vẫn dùng hồ sơ này
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
