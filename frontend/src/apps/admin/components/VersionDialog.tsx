import { useEffect, useRef, useState, type FormEvent } from "react";
import { AlertCircle, FileText, Loader2, Upload } from "lucide-react";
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
import { errorStatus } from "@/api/errors";
import type { DocumentMetadata, KnowledgeGroup } from "@/api/types";
import { AudiencePicker } from "@/apps/admin/components/AudiencePicker";
import { DatePickerField } from "@/apps/admin/components/DatePickerField";
import { SourceField } from "@/apps/admin/components/SourceField";
import {
  ACCEPT,
  fromAudienceItems,
  ingestDocument,
  ingestError,
  isAccepted,
  sameAudience,
  toAudienceItems,
  type AudienceValue,
  type StepState,
} from "@/apps/admin/lib/ingest";
import { navigate, paths } from "@/apps/admin/lib/nav";

/** A6: cập nhật phiên bản (UC08); 3a khác đối tượng áp dụng, 3b đã có bản thay đang xử lý. */
export function VersionDialog({
  open,
  meta,
  groups,
  onOpenChange,
}: {
  open: boolean;
  meta: DocumentMetadata;
  groups: KnowledgeGroup[];
  onOpenChange: (open: boolean) => void;
}) {
  const original = fromAudienceItems(meta.audiences);
  const [file, setFile] = useState<File | null>(null);
  const [source, setSource] = useState(meta.source ?? "");
  const [issued, setIssued] = useState("");
  const [expiry, setExpiry] = useState("");
  const [audience, setAudience] = useState<AudienceValue>(original);
  const [error, setError] = useState<"" | "3a" | "3b" | "format" | string>(meta.superseded_by_id ? "3b" : "");
  const [busy, setBusy] = useState(false);
  const [pendingDoc, setPendingDoc] = useState<{ id: string; stage: "metadata" | "index" | "supersede" } | null>(null);
  const inputRef = useRef<HTMLInputElement>(null);

  useEffect(() => {
    if (!open) return;
    setFile(null);
    setSource(meta.source ?? "");
    setIssued("");
    setExpiry("");
    setAudience(fromAudienceItems(meta.audiences));
    setError(meta.superseded_by_id ? "3b" : "");
    setPendingDoc(null);
  }, [open, meta]);

  const buildPayload = () => ({
    title: meta.title ?? undefined,
    source: source.trim() || undefined,
    is_official: meta.is_official,
    issued_date: issued,
    expiry_date: expiry || undefined,
    audiences: toAudienceItems(audience),
  });

  const submit = async (event: FormEvent) => {
    event.preventDefault();
    if (meta.superseded_by_id) return setError("3b");
    if (!pendingDoc) {
      if (!sameAudience(audience, original)) return setError("3a");
      if (!file || !isAccepted(file)) return setError("format");
      if (!issued) return setError("Nhập ngày ban hành.");
    } else if (pendingDoc.stage === "metadata" && !issued) {
      return setError("Nhập ngày ban hành.");
    }
    setError("");
    setBusy(true);
    const onStep = (_index: number, _state: StepState) => undefined;
    let docId = pendingDoc?.id ?? null;
    let stage: "metadata" | "index" | "supersede" = pendingDoc?.stage ?? "metadata";
    try {
      if (!pendingDoc) {
        const result = await ingestDocument(file!, meta.group_id, buildPayload(), onStep);
        docId = result.documentId;
        if (result.needsReview) {
          notify.info("Cần kiểm tra nội dung phiên bản mới");
          navigate(paths.review(result.documentId, meta.id));
          return;
        }
        stage = "supersede";
      } else if (pendingDoc.stage === "metadata") {
        await documentsApi.updateMetadata(pendingDoc.id, buildPayload());
        const docMeta = await documentsApi.metadata(pendingDoc.id);
        if (docMeta?.is_scanned) {
          notify.info("Cần kiểm tra nội dung phiên bản mới");
          navigate(paths.review(pendingDoc.id, meta.id));
          return;
        }
        stage = "index";
        await documentsApi.chunk(pendingDoc.id);
        stage = "supersede";
      } else if (pendingDoc.stage === "index") {
        await documentsApi.chunk(pendingDoc.id);
        stage = "supersede";
      }
      await documentsApi.supersede(meta.id, docId!);
      setPendingDoc(null);
      notify.success("Đã cập nhật phiên bản mới");
      navigate(paths.document(docId!));
    } catch (err) {
      const info = ingestError(err);
      const savedId = docId ?? info.documentId;
      const failedStage = info.stage === "metadata" || info.stage === "index" ? info.stage : savedId ? stage : null;
      if (savedId && failedStage) {
        setPendingDoc({ id: savedId, stage: failedStage });
      }
      setBusy(false);
      const msg = errorStatus(err) === 409 ? "3b" : info.message;
      setError(msg);
      notify.error("Cập nhật phiên bản thất bại", msg === "3b" ? "Văn bản này đã có một bản thay đang xử lý." : msg);
    }
  };

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="max-h-[90vh] overflow-y-auto sm:max-w-xl">
        <DialogHeader>
          <DialogTitle>Cập nhật phiên bản</DialogTitle>
          <DialogDescription>
            Thay: {meta.title || meta.file_name} (phiên bản {meta.version})
          </DialogDescription>
        </DialogHeader>
        <form className="space-y-4" onSubmit={submit}>
          <Button type="button" variant="outline" className="w-full justify-start gap-2 font-normal" onClick={() => inputRef.current?.click()}>
            {file ? <FileText size={16} aria-hidden="true" /> : <Upload size={16} aria-hidden="true" />}
            <span className="truncate font-medium">{file ? file.name : "Chọn tệp văn bản mới"}</span>
          </Button>
          <input
            ref={inputRef}
            type="file"
            accept={ACCEPT}
            hidden
            onChange={(e) => {
              setFile(e.target.files?.[0] ?? null);
              setPendingDoc(null);
            }}
          />
          <SourceField value={source} onChange={setSource} groups={groups} groupId={meta.group_id} />
          <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
            <DatePickerField label="Ngày ban hành" value={issued} onChange={setIssued} />
            <DatePickerField label="Ngày hết hạn" hint="(nếu có)" value={expiry} onChange={setExpiry} clearable />
          </div>
          <AudiencePicker value={audience} onChange={setAudience} compact />
          {error === "3a" ? (
            <ErrorAlert message="Đối tượng áp dụng khác bản cũ. Chỉ thay được văn bản cùng đối tượng áp dụng; hãy nạp văn bản này như tài liệu mới." />
          ) : error === "3b" ? (
            <ErrorAlert message="Văn bản này đã có một bản thay đang xử lý. Mỗi lần chỉ một bản thay." />
          ) : error === "format" ? (
            <ErrorAlert message="Định dạng không được hỗ trợ. Chỉ nhận PDF, DOCX hoặc bản scan. Tệp chưa được lưu." />
          ) : error ? (
            <ErrorAlert message={error} />
          ) : null}
          <p className="rounded-lg border bg-muted/40 p-3 text-xs leading-relaxed text-muted-foreground">
            Bản cũ vẫn được dùng để trả lời cho tới khi bản mới xử lý xong. Khi kích hoạt, bản mới thành phiên bản {meta.version + 1}, bản cũ chuyển sang
            “đã bị thay thế” và câu trả lời đệm liên quan bị hủy.
          </p>
          <DialogFooter>
            <Button variant="outline" type="button" onClick={() => onOpenChange(false)} disabled={busy}>
              Hủy
            </Button>
            <Button type="submit" disabled={busy}>
              {busy ? <Loader2 className="size-4 animate-spin" aria-hidden="true" /> : <AlertCircle className="hidden" aria-hidden="true" />}
              {pendingDoc ? "Thử lại" : "Tải lên bản mới"}
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  );
}
