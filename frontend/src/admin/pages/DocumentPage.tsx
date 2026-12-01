import { useCallback, useEffect, useId, useMemo, useRef, useState, type FormEvent } from "react";
import { AlertCircle, FileText, Loader2, Pencil, RefreshCw, Trash2, Upload } from "lucide-react";
import { AnimatePresence, motion } from "motion/react";
import { EASE_OUT, ErrorAlert, GroupBadge, useMotionPresets } from "@/components/app";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader } from "@/components/ui/card";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Sheet, SheetContent, SheetDescription, SheetFooter, SheetHeader, SheetTitle } from "@/components/ui/sheet";
import { Switch } from "@/components/ui/switch";
import { Tabs, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { notify } from "@/lib/notify";
import { renderMarkdownHtml } from "../../lib/markdown";
import { documents as documentsApi } from "../../api/adminApi";
import { errorMessage, errorStatus } from "../../api/http";
import type { ChunkItem, DocumentChunks, DocumentMetadata, KnowledgeGroup } from "../../api/types";
import {
  ACCEPT,
  AudiencePicker,
  DatePickerField,
  SourceField,
  fromAudienceItems,
  ingestDocument,
  ingestError,
  isAccepted,
  sameAudience,
  toAudienceItems,
  type AudienceValue,
  type StepState,
} from "../ingest";
import { navigate, paths } from "../nav";
import { Crumb, StatusTag, audienceText, formatDay, useGroups } from "../shared";

/** A6: chi tiết tài liệu và các đoạn đã chia (UC07 b7); sửa metadata (Sheet), xóa mềm, cập nhật phiên bản (UC08). */
export function DocumentPage({ id }: { id: string }) {
  const groups = useGroups();
  const presets = useMotionPresets();
  const [meta, setMeta] = useState<DocumentMetadata | null>(null);
  const [chunks, setChunks] = useState<DocumentChunks | null>(null);
  const [strategy, setStrategy] = useState<"legal" | "fixed">("legal");
  const [error, setError] = useState("");
  const [modal, setModal] = useState<"" | "edit" | "delete" | "version">("");

  const load = useCallback(() => {
    const controller = new AbortController();
    Promise.all([documentsApi.metadata(id, controller.signal), documentsApi.chunks(id, controller.signal)])
      .then(([m, c]) => {
        setMeta(m);
        setChunks(c);
      })
      .catch((err) => !controller.signal.aborted && setError(errorMessage(err)));
    return () => controller.abort();
  }, [id]);

  useEffect(() => load(), [load]);

  const group = groups.find((g) => g.id === meta?.group_id);
  const counts = chunks?.strategy_counts ?? {};
  const shown = (chunks?.chunks ?? []).filter((c) => (c.chunk_strategy ?? "legal") === strategy);
  const editable = meta?.status === "active";

  return (
    <motion.div {...presets.fade} className="space-y-6">
      <div className="space-y-3">
        <Crumb items={[{ label: "Tài liệu tri thức", path: paths.documents }, { label: "Chi tiết" }]} />
        <div className="flex flex-wrap items-start justify-between gap-4">
          <div className="min-w-0 space-y-2">
            <h1 className="text-[22px] font-semibold tracking-[-0.02em] text-foreground">
              {meta?.title || meta?.file_name || "Đang tải tài liệu…"}
            </h1>
            {meta ? (
              <div className="flex flex-wrap items-center gap-2 text-xs text-muted-foreground">
                <StatusTag status={meta.status} />
                {group ? <GroupBadge name={group.name} /> : null}
                <span>
                  {meta.file_name} · v{meta.version}
                </span>
              </div>
            ) : null}
          </div>
          {editable ? (
            <div className="flex flex-wrap items-center gap-2">
              <Button variant="outline" size="sm" type="button" onClick={() => setModal("edit")}>
                <Pencil className="size-3.5" aria-hidden="true" />
                Sửa thông tin
              </Button>
              <Button size="sm" type="button" onClick={() => setModal("version")}>
                <RefreshCw className="size-3.5" aria-hidden="true" />
                Cập nhật phiên bản
              </Button>
              <Button
                variant="outline"
                size="icon-sm"
                type="button"
                aria-label="Xóa tài liệu"
                className="text-destructive hover:bg-destructive/10 hover:text-destructive"
                onClick={() => setModal("delete")}
              >
                <Trash2 className="size-4" aria-hidden="true" />
              </Button>
            </div>
          ) : null}
        </div>
      </div>

      {error ? <ErrorAlert message={error} /> : null}

      {meta ? (
        <Card className="py-5">
          <CardContent className="meta-grid grid grid-cols-2 gap-4 sm:grid-cols-3 lg:grid-cols-6">
            <MetaItem label="Nguồn" value={meta.source || "—"} />
            <MetaItem label="Văn bản chính thức" value={meta.is_official ? "Có" : "Không"} />
            <MetaItem label="Ban hành" value={formatDay(meta.issued_date)} />
            <MetaItem label="Hết hạn" value={formatDay(meta.expiry_date)} />
            <MetaItem label="Đối tượng áp dụng" value={audienceText(meta.audiences, true)} />
            <MetaItem label="Phiên bản" value={`v${meta.version}`} />
          </CardContent>
        </Card>
      ) : null}

      <Card className="py-5">
        <CardHeader className="pb-4">
          <Tabs value={strategy} onValueChange={(next) => setStrategy(next as "legal" | "fixed")}>
            <TabsList>
              <TabsTrigger value="legal">Theo Điều, Khoản ({counts.legal ?? 0})</TabsTrigger>
              <TabsTrigger value="fixed">Chia cố định ({counts.fixed ?? 0})</TabsTrigger>
            </TabsList>
          </Tabs>
        </CardHeader>
        <CardContent>
          <AnimatePresence mode="wait">
            <motion.div key={strategy} {...presets.fade} className="space-y-3">
              {shown.length === 0 ? (
                <div className="rounded-lg border border-dashed py-8 text-center text-sm text-muted-foreground">
                  Chưa có đoạn nào theo chiến lược này.
                </div>
              ) : (
                shown.map((chunk, index) => <ChunkRow key={chunk.id} chunk={chunk} index={index} />)
              )}
            </motion.div>
          </AnimatePresence>
        </CardContent>
      </Card>

      {meta ? (
        <EditMetadataSheet
          open={modal === "edit"}
          meta={meta}
          groups={groups}
          onOpenChange={(open) => !open && setModal("")}
          onSaved={() => {
            setModal("");
            load();
          }}
        />
      ) : null}

      {meta ? (
        <DeleteDialog
          open={modal === "delete"}
          meta={meta}
          groupName={group?.name ?? ""}
          onOpenChange={(open) => !open && setModal("")}
          onDone={() => {
            setModal("");
            load();
          }}
        />
      ) : null}

      {meta ? (
        <VersionDialog
          open={modal === "version"}
          meta={meta}
          groups={groups}
          onOpenChange={(open) => !open && setModal("")}
        />
      ) : null}
    </motion.div>
  );
}

function MetaItem({ label, value }: { label: string; value: string }) {
  return (
    <div className="min-w-0 space-y-1">
      <div className="text-xs text-muted-foreground">{label}</div>
      <div className="truncate text-sm font-medium text-foreground" title={value}>
        {value}
      </div>
    </div>
  );
}

function ChunkRow({ chunk, index }: { chunk: ChunkItem; index: number }) {
  const presets = useMotionPresets();
  const path = (chunk.section_path || "").split(/\s*[>›/]\s*/).filter(Boolean).join(" › ");
  const extra = [chunk.academic_year ? `năm học ${chunk.academic_year}` : "", chunk.expiry_date ? `hết hạn ${formatDay(chunk.expiry_date)}` : ""]
    .filter(Boolean)
    .join(" · ");
  const html = useMemo(() => renderMarkdownHtml(chunk.text), [chunk.text]);

  return (
    <motion.div
      initial={presets.reduced ? { opacity: 0 } : { opacity: 0, y: 6 }}
      animate={{ opacity: 1, y: 0 }}
      transition={presets.reduced ? { duration: 0.08 } : { duration: 0.35, ease: EASE_OUT, delay: Math.min(index, 8) * 0.07 }}
      className="rounded-xl border bg-background p-4"
    >
      <div className="mb-2 flex flex-wrap items-center justify-between gap-2">
        <div className="text-[13px] font-medium text-foreground">{path || `Đoạn ${chunk.chunk_index + 1}`}</div>
        {extra ? <span className="text-xs text-muted-foreground">{extra}</span> : null}
      </div>
      <div className="prose text-[13.5px] leading-relaxed text-foreground/90" dangerouslySetInnerHTML={{ __html: html }} />
    </motion.div>
  );
}

function EditMetadataSheet({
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
  const [issued, setIssued] = useState(meta.issued_date ?? "");
  const [expiry, setExpiry] = useState(meta.expiry_date ?? "");
  const [audience, setAudience] = useState<AudienceValue>(() => fromAudienceItems(meta.audiences));
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    if (!open) return;
    setTitle(meta.title ?? "");
    setSource(meta.source ?? "");
    setOfficial(meta.is_official);
    setIssued(meta.issued_date ?? "");
    setExpiry(meta.expiry_date ?? "");
    setAudience(fromAudienceItems(meta.audiences));
    setError("");
  }, [open, meta]);

  const submit = async (event: FormEvent) => {
    event.preventDefault();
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
        source: source.trim() || undefined,
        is_official: official,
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
          <SourceField value={source} onChange={setSource} groups={groups} groupId={meta.group_id} />
          <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
            <DatePickerField label="Ngày ban hành" value={issued} onChange={setIssued} />
            <DatePickerField label="Ngày hết hạn" hint="(nếu có)" value={expiry} onChange={setExpiry} clearable />
          </div>
          <div className="flex items-center justify-between gap-3 rounded-lg border px-3.5 py-2.5">
            <Label className="text-sm font-normal">Văn bản chính thức</Label>
            <Switch checked={official} onCheckedChange={setOfficial} aria-label="Văn bản chính thức" />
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

/** A5b: xóa là xóa mềm (mục 2.2.3). */
function DeleteDialog({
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

/** A6: cập nhật phiên bản (UC08); 3a khác đối tượng áp dụng, 3b đã có bản thay đang xử lý. */
function VersionDialog({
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
  }, [open, meta.id]);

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
