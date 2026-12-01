import { useEffect, useId, useRef, useState, type DragEvent, type FormEvent } from "react";
import { AlertCircle, FileText, RotateCcw, Trash2, Upload, X } from "lucide-react";
import { AnimatePresence, motion } from "motion/react";
import { cn } from "cn";
import { EASE_OUT, ErrorAlert, useMotionPresets } from "@/components/app";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardFooter, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { Switch } from "@/components/ui/switch";
import { notify } from "@/lib/notify";
import { documents as documentsApi } from "../../api/adminApi";
import { errorMessage } from "../../api/http";
import {
  ACCEPT,
  AudiencePicker,
  DatePickerField,
  SourceField,
  StepRow,
  formatIndexFailure,
  ingestDocument,
  ingestError,
  isAccepted,
  toAudienceItems,
  type AudienceValue,
  type StepState,
} from "../ingest";
import { navigate, paths } from "../nav";
import { Crumb, useGroups } from "../shared";

const STEPS = [
  { title: "Kiểm tra định dạng, lưu tệp gốc" },
  { title: "Trích xuất nội dung", sub: "Giữ tiêu đề và bảng biểu" },
  { title: "Chia đoạn theo Chương, Điều, Khoản và chia cố định", sub: "Gắn khóa, ngành, năm học, ngày hết hạn" },
  { title: "Tách từ, tạo vector nhúng, lưu các đoạn" },
];

function formatFileSize(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
}

function formatElapsed(seconds: number): string {
  const mins = String(Math.floor(seconds / 60)).padStart(2, "0");
  const secs = String(seconds % 60).padStart(2, "0");
  return `${mins}:${secs}`;
}

/** A4: tải lên tài liệu và theo dõi xử lý (UC07 b1–7); lỗi định dạng (2a), trích xuất/lập chỉ mục lỗi (3b). */
export function UploadPage() {
  const groups = useGroups();
  const presets = useMotionPresets();
  const titleId = useId();
  const groupSelectId = useId();
  const [file, setFile] = useState<File | null>(null);
  const [dragOver, setDragOver] = useState(false);
  const [formatError, setFormatError] = useState(false);
  const [title, setTitle] = useState("");
  const [groupId, setGroupId] = useState("");
  const [source, setSource] = useState("");
  const [issued, setIssued] = useState("");
  const [expiry, setExpiry] = useState("");
  const [official, setOfficial] = useState(true);
  const [audience, setAudience] = useState<AudienceValue>({ cohorts: [], majors: [] });
  const [steps, setSteps] = useState<StepState[] | null>(null);
  const [error, setError] = useState("");
  const [failedDoc, setFailedDoc] = useState<{
    id: string | null;
    stage: "extract" | "metadata" | "index";
    message: string;
  } | null>(null);
  const [retrying, setRetrying] = useState(false);
  const [elapsedSec, setElapsedSec] = useState(0);
  const inputRef = useRef<HTMLInputElement>(null);

  useEffect(() => {
    if (!groupId && groups.length) setGroupId(groups[0].id);
  }, [groupId, groups]);

  const groupName = groups.find((g) => g.id === groupId)?.name ?? "";
  const busy = (steps !== null && !failedDoc && !error) || retrying;

  useEffect(() => {
    if (!busy) return;
    const timer = window.setInterval(() => setElapsedSec((prev) => prev + 1), 1000);
    return () => window.clearInterval(timer);
  }, [busy]);

  const completedCount = steps
    ? failedDoc?.stage === "extract"
      ? 1
      : steps.filter((state) => state === "done").length
    : 0;
  const progressPct = steps ? Math.round((completedCount / 5) * 100) : 0;

  const pick = (picked: File | null | undefined) => {
    if (!picked) return;
    setFile(picked);
    setFormatError(!isAccepted(picked));
    if (failedDoc) {
      setFailedDoc(null);
      setSteps(null);
      setError("");
    }
    if (!title) setTitle(picked.name.replace(/\.[^.]+$/, ""));
  };

  const drop = (event: DragEvent) => {
    event.preventDefault();
    setDragOver(false);
    pick(event.dataTransfer.files?.[0]);
  };

  const reset = () => {
    setFile(null);
    setSteps(null);
    setError("");
    setFailedDoc(null);
    setRetrying(false);
    setFormatError(false);
    setElapsedSec(0);
  };

  const buildMetadataPayload = () => ({
    title: title.trim(),
    source: source.trim() || undefined,
    is_official: official,
    issued_date: issued,
    expiry_date: expiry || undefined,
    audiences: toAudienceItems(audience),
  });

  const submit = async (event: FormEvent) => {
    event.preventDefault();
    if (!file || formatError) {
      setFormatError(!!file);
      if (!file) setError("Chọn tệp PDF hoặc DOCX trước khi tải lên.");
      return;
    }
    if (!title.trim() || !groupId || !issued) {
      setError("Nhập tên văn bản, nhóm tri thức và ngày ban hành.");
      return;
    }
    if (expiry && expiry < issued) {
      setError("Ngày hết hạn phải sau hoặc bằng ngày ban hành.");
      return;
    }
    setError("");
    setFailedDoc(null);
    setElapsedSec(0);
    setSteps(STEPS.map(() => "todo").concat("todo") as StepState[]);
    const onStep = (index: number, state: StepState) =>
      setSteps((current) => (current ? current.map((value, i) => (i === index ? state : value)) : current));
    try {
      const result = await ingestDocument(file, groupId, buildMetadataPayload(), onStep);
      if (result.needsReview) {
        notify.info("Cần kiểm tra nội dung", "Tài liệu là bản scan và đang chờ quản trị viên xác nhận.");
        navigate(paths.review(result.documentId));
      } else {
        notify.success("Tài liệu đã sẵn sàng", "Đã lập chỉ mục và kích hoạt tài liệu.");
        navigate(paths.document(result.documentId));
      }
    } catch (err) {
      const info = ingestError(err);
      if (info.stage) {
        setFailedDoc({ id: info.documentId, stage: info.stage, message: info.message });
        const titleMsg =
          info.stage === "extract"
            ? "Trích xuất nội dung thất bại"
            : info.stage === "metadata"
              ? "Lưu thông tin văn bản thất bại"
              : "Lập chỉ mục thất bại";
        notify.error(titleMsg, info.message);
      } else {
        setError(info.message);
        notify.error("Tải lên thất bại", info.message);
      }
    }
  };

  const removeFailed = async () => {
    if (failedDoc?.id) {
      try {
        await documentsApi.remove(failedDoc.id);
        notify.info("Đã xóa tài liệu lỗi");
      } catch (err) {
        const msg = errorMessage(err);
        setError(msg);
        notify.error("Không xóa được tài liệu", msg);
        return;
      }
    }
    reset();
  };

  const runChunkStep = async (docId: string) => {
    setRetrying(true);
    setFailedDoc(null);
    setError("");
    setSteps((current) =>
      current ? current.map((value, i) => (i === 2 || i === 3 ? "running" : i === 4 ? "todo" : value)) : current
    );
    try {
      await documentsApi.chunk(docId);
      setSteps((current) => (current ? current.map((value, i) => (i >= 2 ? "done" : value)) : current));
      notify.success("Đã lập chỉ mục tài liệu");
      navigate(paths.document(docId));
    } catch (err) {
      const msg = errorMessage(err);
      setSteps((current) => (current ? current.map((value, i) => (i === 2 || i === 3 ? "failed" : value)) : current));
      setFailedDoc({ id: docId, stage: "index", message: msg });
      notify.error("Thử lại lập chỉ mục thất bại", msg);
    } finally {
      setRetrying(false);
    }
  };

  const retryMetadata = async () => {
    if (!failedDoc?.id || retrying) return;
    if (!title.trim() || !issued) {
      setError("Nhập tên văn bản, nhóm tri thức và ngày ban hành.");
      return;
    }
    if (expiry && expiry < issued) {
      setError("Ngày hết hạn phải sau hoặc bằng ngày ban hành.");
      return;
    }
    const docId = failedDoc.id;
    setRetrying(true);
    setFailedDoc(null);
    setError("");
    try {
      await documentsApi.updateMetadata(docId, buildMetadataPayload());
      const docMeta = await documentsApi.metadata(docId);
      if (docMeta?.is_scanned) {
        notify.info("Cần kiểm tra nội dung", "Tài liệu là bản scan và đang chờ quản trị viên xác nhận.");
        navigate(paths.review(docId));
        return;
      }
    } catch (err) {
      const msg = errorMessage(err);
      setFailedDoc({ id: docId, stage: "metadata", message: msg });
      notify.error("Thử lại lưu thông tin thất bại", msg);
      setRetrying(false);
      return;
    }
    await runChunkStep(docId);
  };

  const retryIndex = async () => {
    if (!failedDoc?.id || retrying) return;
    await runChunkStep(failedDoc.id);
  };

  return (
    <motion.div {...presets.fade} className="space-y-6">
      <div className="space-y-2">
        <Crumb items={[{ label: "Tài liệu tri thức", path: paths.documents }, { label: "Tải lên tài liệu" }]} />
        <div>
          <h1 className="text-[22px] font-semibold tracking-[-0.02em] text-foreground">Tải lên tài liệu</h1>
          <p className="mt-1 text-sm text-muted-foreground">
            Hệ thống trích xuất nội dung và tạo chỉ mục tìm kiếm sau khi tải lên
          </p>
        </div>
      </div>

      <form className="grid grid-cols-1 gap-6 lg:grid-cols-[minmax(0,1fr)_340px] lg:items-start" onSubmit={submit}>
        <Card className="overflow-hidden py-0">
          <CardContent className="divide-y divide-border p-0">
            <section className="space-y-3 p-6">
              <h2 className="text-sm font-medium text-foreground">1. Tệp tài liệu</h2>
              <div
                className={cn(
                  "flex cursor-pointer flex-col items-center justify-center gap-2 rounded-xl border-2 border-dashed p-6 text-center transition-colors outline-none focus-visible:border-ring focus-visible:ring-[3px] focus-visible:ring-ring/50",
                  formatError
                    ? "border-destructive bg-destructive/5"
                    : dragOver
                      ? "border-primary bg-primary/5"
                      : "border-border bg-muted/20 hover:border-primary/50 hover:bg-muted/35"
                )}
                onDragOver={(e) => {
                  e.preventDefault();
                  setDragOver(true);
                }}
                onDragLeave={() => setDragOver(false)}
                onDrop={drop}
                onClick={() => inputRef.current?.click()}
                role="button"
                tabIndex={0}
                onKeyDown={(e) => {
                  if (e.key === "Enter" || e.key === " ") {
                    e.preventDefault();
                    inputRef.current?.click();
                  }
                }}
              >
                <span className="flex size-10 items-center justify-center rounded-xl bg-primary/10 text-primary">
                  <Upload size={18} aria-hidden="true" />
                </span>
                <div className="text-sm font-medium text-foreground">Chọn hoặc kéo thả tệp vào đây</div>
                <div className="text-xs text-muted-foreground">Hỗ trợ tệp PDF, DOCX hoặc bản scan</div>
                <input ref={inputRef} type="file" accept={ACCEPT} hidden onChange={(e) => pick(e.target.files?.[0])} />
                {file ? (
                  <div
                    className="mt-2 inline-flex max-w-full items-center gap-2 rounded-lg border bg-background px-3 py-1.5 text-xs shadow-xs"
                    onClick={(e) => e.stopPropagation()}
                  >
                    <FileText size={14} className="shrink-0 text-primary" aria-hidden="true" />
                    <span className="truncate font-medium text-foreground">{file.name}</span>
                    <span className="shrink-0 text-muted-foreground">({formatFileSize(file.size)})</span>
                    {!busy ? (
                      <button
                        type="button"
                        aria-label="Bỏ chọn tệp"
                        className="rounded p-0.5 text-muted-foreground hover:bg-muted hover:text-foreground"
                        onClick={() => {
                          setFile(null);
                          setFormatError(false);
                        }}
                      >
                        <X size={12} aria-hidden="true" />
                      </button>
                    ) : null}
                  </div>
                ) : null}
              </div>
              {formatError ? (
                <ErrorAlert message="Định dạng không được hỗ trợ. Chỉ nhận PDF, DOCX hoặc bản scan. Tệp chưa được lưu." />
              ) : null}
            </section>

            <section className="space-y-4 p-6">
              <h2 className="text-sm font-medium text-foreground">2. Thông tin văn bản</h2>
              <div className="space-y-1.5">
                <Label htmlFor={titleId}>Tên văn bản</Label>
                <Input
                  id={titleId}
                  placeholder="Ví dụ: Quy chế đào tạo trình độ đại học 2026"
                  value={title}
                  onChange={(e) => setTitle(e.target.value)}
                  maxLength={500}
                />
              </div>
              <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
                <div className="space-y-1.5">
                  <Label htmlFor={groupSelectId}>Nhóm tri thức</Label>
                  <Select value={groupId} onValueChange={setGroupId}>
                    <SelectTrigger id={groupSelectId} aria-label="Nhóm tri thức" className="w-full">
                      <SelectValue placeholder="Chọn nhóm tri thức" />
                    </SelectTrigger>
                    <SelectContent>
                      {groups.map((g) => (
                        <SelectItem key={g.id} value={g.id}>
                          {g.name}
                        </SelectItem>
                      ))}
                    </SelectContent>
                  </Select>
                </div>
                <SourceField value={source} onChange={setSource} groups={groups} groupId={groupId} />
                <DatePickerField label="Ngày ban hành" value={issued} onChange={setIssued} />
                <DatePickerField label="Ngày hết hạn" hint="(nếu có)" value={expiry} onChange={setExpiry} clearable />
              </div>
              <div className="flex items-center justify-between gap-4 rounded-lg border bg-muted/20 px-4 py-3">
                <div className="space-y-0.5">
                  <div className="text-[13px] font-medium text-foreground">Văn bản chính thức</div>
                  <div className="text-xs text-muted-foreground">Ưu tiên sử dụng làm căn cứ trả lời và trích dẫn</div>
                </div>
                <Switch checked={official} onCheckedChange={setOfficial} aria-label="Văn bản chính thức" />
              </div>
            </section>

            <section className="space-y-4 p-6">
              <h2 className="text-sm font-medium text-foreground">3. Đối tượng áp dụng</h2>
              <AudiencePicker value={audience} onChange={setAudience} />
              {error ? <ErrorAlert message={error} /> : null}
            </section>
          </CardContent>
          <CardFooter className="flex items-center justify-end gap-2.5 border-t bg-muted/35 px-6 py-4">
            <Button type="button" variant="outline" onClick={() => navigate(paths.documents)} disabled={busy}>
              Hủy
            </Button>
            <Button type="submit" disabled={busy || Boolean(failedDoc)}>
              Tải lên
            </Button>
          </CardFooter>
        </Card>

        <aside className="lg:sticky lg:top-6">
          <Card className="py-5">
            <CardHeader className="pb-3">
              <div className="flex items-center justify-between gap-2">
                <CardTitle className="text-sm font-medium">Tiến trình xử lý</CardTitle>
                <Badge
                  variant={failedDoc ? "destructive" : progressPct === 100 ? "default" : "secondary"}
                  className="tabular-nums font-normal"
                >
                  {failedDoc ? "Cần xử lý" : steps ? formatElapsed(elapsedSec) : "Chờ tải lên"}
                </Badge>
              </div>
              <CardDescription className="truncate text-xs">
                {file ? file.name : "Chưa có tệp nào được gửi lên"}
              </CardDescription>
            </CardHeader>
            <CardContent className="space-y-4">
              <div className="space-y-1.5">
                <div className="flex items-center justify-between text-xs text-muted-foreground">
                  <span>Tiến độ</span>
                  <span className="tabular-nums font-medium text-foreground">{progressPct}%</span>
                </div>
                <div className="h-2 w-full overflow-hidden rounded-full bg-muted">
                  <motion.div
                    className={cn("h-full rounded-full", failedDoc ? "bg-destructive" : "bg-primary")}
                    initial={false}
                    animate={{ width: `${progressPct}%` }}
                    transition={presets.reduced ? { duration: 0.08 } : { duration: 0.35, ease: EASE_OUT }}
                  />
                </div>
              </div>

              <AnimatePresence mode="wait">
                {steps ? (
                  <motion.div key="active-steps" {...presets.fade} className="steps space-y-3 pt-1">
                    {failedDoc?.stage === "extract" ? (
                      <>
                        <StepRow state="done" title={STEPS[0].title} />
                        <StepRow state="failed" title="Trích xuất nội dung thất bại" sub="Tài liệu không được kích hoạt" />
                        <StepRow state="todo" title="Chia đoạn" />
                        <StepRow state="todo" title="Lập chỉ mục" />
                        <div className="flex items-start gap-2.5 rounded-lg border border-destructive/40 bg-destructive/5 p-3 text-xs text-destructive" role="alert">
                          <AlertCircle size={15} className="mt-0.5 shrink-0" aria-hidden="true" />
                          <span>Không trích xuất được nội dung. Hãy xóa tài liệu và tải lại.</span>
                        </div>
                        <div className="flex flex-wrap items-center gap-2 pt-1">
                          <Button type="button" variant="outline" size="sm" onClick={removeFailed}>
                            <Trash2 size={14} aria-hidden="true" />
                            Xóa tài liệu
                          </Button>
                          <Button type="button" size="sm" onClick={reset}>
                            <RotateCcw size={14} aria-hidden="true" />
                            Tải lại
                          </Button>
                        </div>
                      </>
                    ) : failedDoc?.stage === "metadata" ? (
                      <>
                        <StepRow state="done" title={STEPS[0].title} />
                        <StepRow state="done" title={STEPS[1].title} sub={STEPS[1].sub} />
                        <StepRow state="failed" title="Lưu thông tin văn bản thất bại" sub="Tài liệu chưa được chia đoạn và kích hoạt" />
                        <StepRow state="todo" title={STEPS[2].title} sub={STEPS[2].sub} />
                        <StepRow state="todo" title={STEPS[3].title} />
                        <div className="flex items-start gap-2.5 rounded-lg border border-destructive/40 bg-destructive/5 p-3 text-xs text-destructive" role="alert">
                          <AlertCircle size={15} className="mt-0.5 shrink-0" aria-hidden="true" />
                          <span>{formatIndexFailure(failedDoc.message)}</span>
                        </div>
                        <div className="flex flex-wrap items-center gap-2 pt-1">
                          <Button type="button" variant="outline" size="sm" onClick={removeFailed}>
                            <Trash2 size={14} aria-hidden="true" />
                            Xóa tài liệu
                          </Button>
                          <Button type="button" size="sm" onClick={retryMetadata}>
                            <RotateCcw size={14} aria-hidden="true" />
                            Thử lại
                          </Button>
                        </div>
                      </>
                    ) : (
                      <>
                        {STEPS.map((step, index) => (
                          <StepRow key={step.title} state={steps[index]} title={step.title} sub={step.sub} />
                        ))}
                        <StepRow state={steps[4]} title={`Hủy câu trả lời đệm nhóm ${groupName}, chuyển sang đang hiệu lực`} />
                        {failedDoc?.stage === "index" ? (
                          <>
                            <div className="flex items-start gap-2.5 rounded-lg border border-destructive/40 bg-destructive/5 p-3 text-xs text-destructive" role="alert">
                              <AlertCircle size={15} className="mt-0.5 shrink-0" aria-hidden="true" />
                              <span>{formatIndexFailure(failedDoc.message)}</span>
                            </div>
                            <div className="flex flex-wrap items-center gap-2 pt-1">
                              <Button type="button" variant="outline" size="sm" onClick={removeFailed}>
                                <Trash2 size={14} aria-hidden="true" />
                                Xóa tài liệu
                              </Button>
                              <Button type="button" size="sm" onClick={retryIndex}>
                                <RotateCcw size={14} aria-hidden="true" />
                                Thử lại lập chỉ mục
                              </Button>
                            </div>
                          </>
                        ) : null}
                      </>
                    )}
                  </motion.div>
                ) : (
                  <motion.p key="idle-steps" {...presets.fade} className="rounded-lg border border-dashed bg-muted/20 p-4 text-xs leading-relaxed text-muted-foreground">
                    Điền thông tin bên trái và bấm <span>Tải lên</span> để bắt đầu trích xuất và lập chỉ mục tài liệu.
                  </motion.p>
                )}
              </AnimatePresence>
            </CardContent>
          </Card>
        </aside>
      </form>
    </motion.div>
  );
}
