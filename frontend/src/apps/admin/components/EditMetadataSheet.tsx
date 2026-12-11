import { useEffect, useId, useState, type FormEvent } from "react";
import { Loader2 } from "lucide-react";
import { ErrorAlert } from "@/components/common";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Sheet, SheetContent, SheetDescription, SheetFooter, SheetHeader, SheetTitle } from "@/components/ui/sheet";
import { Switch } from "@/components/ui/switch";
import { notify } from "@/lib/notify";
import { documents as documentsApi } from "@/api/admin";
import { errorMessage } from "@/api/errors";
import type { DocumentMetadata, KnowledgeGroup } from "@/api/types";
import { AudiencePicker } from "@/apps/admin/components/AudiencePicker";
import { DatePickerField } from "@/apps/admin/components/DatePickerField";
import { SourceField } from "@/apps/admin/components/SourceField";
import { fromAudienceItems, toAudienceItems, type AudienceValue } from "@/apps/admin/lib/ingest";

export function EditMetadataSheet({
  open,
  meta,
  groups,
  onOpenChange,
  onSaved,
}: {
  open: boolean;
  meta: DocumentMetadata;
  groups: KnowledgeGroup[];
  onOpenChange: (open: boolean) => void;
  onSaved: () => void;
}) {
  const titleId = useId();
  const [title, setTitle] = useState(meta.title ?? "");
  const [source, setSource] = useState(meta.source ?? "");
  const [official, setOfficial] = useState(meta.is_official);
  const [scanned, setScanned] = useState(meta.is_scanned);
  // Đã bấm "để hệ thống tự nhận diện": gửi is_scanned_source = "auto" để bộ dò quyết định lại.
  const [scannedAuto, setScannedAuto] = useState(meta.is_scanned_source === "auto");
  const [issued, setIssued] = useState(meta.issued_date ?? "");
  const [expiry, setExpiry] = useState(meta.expiry_date ?? "");
  const [audience, setAudience] = useState<AudienceValue>(() => fromAudienceItems(meta.audiences));
  const [error, setError] = useState("");
  const [sourceError, setSourceError] = useState("");
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    if (!open) return;
    setTitle(meta.title ?? "");
    setSource(meta.source ?? "");
    setOfficial(meta.is_official);
    setScanned(meta.is_scanned);
    setScannedAuto(meta.is_scanned_source === "auto");
    setIssued(meta.issued_date ?? "");
    setExpiry(meta.expiry_date ?? "");
    setAudience(fromAudienceItems(meta.audiences));
    setError("");
    setSourceError("");
  }, [open, meta]);

  const submit = async (event: FormEvent) => {
    event.preventDefault();
    // Nguồn là thông tin bắt buộc của văn bản (2.6): không cho xóa trống (trả lời F2, plan 13).
    setSourceError(source.trim() ? "" : "Nguồn không được để trống");
    if (!source.trim()) return;
    if (!title.trim() || !issued) {
      setError("Nhập tên văn bản và ngày ban hành.");
      return;
    }
    if (expiry && expiry < issued) {
      setError("Ngày hết hạn phải sau hoặc bằng ngày ban hành.");
      return;
    }
    setBusy(true);
    setError("");
    try {
      await documentsApi.updateMetadata(meta.id, {
        title: title.trim(),
        source: source.trim(),
        is_official: official,
        is_scanned: scanned,
        ...(scannedAuto ? { is_scanned_source: "auto" as const } : {}),
        issued_date: issued,
        expiry_date: expiry || undefined,
        ...(meta.expiry_date && !expiry ? { clear_expiry: true } : {}),
        audiences: toAudienceItems(audience),
      });
      notify.success("Đã cập nhật thông tin tài liệu");
      onSaved();
    } catch (err) {
      const msg = errorMessage(err);
      setError(msg);
      notify.error("Không cập nhật được thông tin", msg);
    } finally {
      setBusy(false);
    }
  };

  return (
    <Sheet open={open} onOpenChange={onOpenChange}>
      <SheetContent className="w-full overflow-y-auto sm:max-w-lg">
        <SheetHeader>
          <SheetTitle>Sửa thông tin tài liệu</SheetTitle>
          <SheetDescription>Cập nhật siêu dữ liệu hiển thị và đối tượng áp dụng của văn bản.</SheetDescription>
        </SheetHeader>
        <form className="flex flex-1 flex-col gap-4 px-4 pb-4" onSubmit={submit}>
          <div className="space-y-1.5">
            <Label htmlFor={titleId}>Tên văn bản</Label>
            <Input id={titleId} value={title} onChange={(e) => setTitle(e.target.value)} maxLength={500} />
          </div>
          <div className="space-y-1.5">
            <SourceField value={source} onChange={setSource} groups={groups} groupId={meta.group_id} />
            {sourceError ? (
              <p className="text-xs text-destructive" role="alert">
                {sourceError}
              </p>
            ) : null}
          </div>
          <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
            <DatePickerField label="Ngày ban hành" value={issued} onChange={setIssued} />
            <DatePickerField label="Ngày hết hạn" hint="(nếu có)" value={expiry} onChange={setExpiry} clearable />
          </div>
          <div className="flex items-center justify-between gap-3 rounded-lg border px-3.5 py-2.5">
            <Label className="text-sm font-normal">Văn bản chính thức</Label>
            <Switch checked={official} onCheckedChange={setOfficial} aria-label="Văn bản chính thức" />
          </div>
          <div className="flex items-center justify-between gap-3 rounded-lg border px-3.5 py-2.5">
            <div className="space-y-0.5">
              <Label className="text-sm font-normal">Bản scan (cần OCR)</Label>
              <p className="text-xs text-muted-foreground">
                {scannedAuto
                  ? "Đang để hệ thống tự nhận diện ở lần trích xuất sau."
                  : "Đặt tay thì thắng kết quả tự nhận diện ở lần trích xuất sau."}
              </p>
              {scannedAuto ? null : (
                <Button
                  type="button"
                  variant="link"
                  size="sm"
                  className="h-auto px-0 text-xs"
                  onClick={() => setScannedAuto(true)}
                >
                  Để hệ thống tự nhận diện
                </Button>
              )}
            </div>
            <Switch
              checked={scanned}
              onCheckedChange={(value) => {
                setScanned(value);
                // Đổi tay thì hết "tự nhận diện": gửi is_scanned_source = "auto" cùng lúc với
                // giá trị mới sẽ bị backend hiểu là bỏ cờ đặt tay và bỏ qua lựa chọn vừa rồi.
                setScannedAuto(false);
              }}
              aria-label="Bản scan (cần OCR)"
            />
          </div>
          <AudiencePicker value={audience} onChange={setAudience} compact />
          {error ? <ErrorAlert message={error} /> : null}
          <SheetFooter className="mt-auto px-0">
            <Button type="button" variant="outline" onClick={() => onOpenChange(false)} disabled={busy}>
              Hủy
            </Button>
            <Button type="submit" disabled={busy}>
              {busy ? <Loader2 className="size-4 animate-spin" aria-hidden="true" /> : null}
              Lưu thay đổi
            </Button>
          </SheetFooter>
        </form>
      </SheetContent>
    </Sheet>
  );
}
