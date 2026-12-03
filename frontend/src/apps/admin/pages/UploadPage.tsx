import { useEffect, useState, type DragEvent, type FormEvent } from "react";
import { motion } from "motion/react";
import { ErrorAlert, useMotionPresets } from "@/components/common";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardFooter } from "@/components/ui/card";
import { notify } from "@/lib/notify";
import { documents as documentsApi } from "@/api/admin";
import { errorMessage } from "@/api/errors";
import { AudiencePicker } from "@/apps/admin/components/AudiencePicker";
import { Crumb } from "@/apps/admin/components/Crumb";
import { DocumentInfoSection, type DocumentInfoValue } from "@/apps/admin/components/DocumentInfoSection";
import { ParserPicker } from "@/apps/admin/components/ParserPicker";
import { UploadDropzone } from "@/apps/admin/components/UploadDropzone";
import { UploadProgressAside } from "@/apps/admin/components/UploadProgressAside";
import { useGroups } from "@/apps/admin/hooks/useGroups";
import { useParserOptions } from "@/apps/admin/hooks/useParserOptions";
import {
  ingestDocument,
  ingestError,
  isAccepted,
  toAudienceItems,
  type AudienceValue,
  type StepState,
} from "@/apps/admin/lib/ingest";
import { navigate, paths } from "@/apps/admin/lib/nav";

/** A4: tải lên tài liệu và theo dõi xử lý (UC07 b1–7); lỗi định dạng (2a), trích xuất/lập chỉ mục lỗi (3b). */
export function UploadPage({ group }: { group?: string | null } = {}) {
  const groups = useGroups();
  const presets = useMotionPresets();
  const [file, setFile] = useState<File | null>(null);
  const [dragOver, setDragOver] = useState(false);
  const [formatError, setFormatError] = useState(false);
  const [info, setInfo] = useState<DocumentInfoValue>({
    title: "",
    groupId: group ?? "",
    source: "",
    issued: "",
    expiry: "",
    official: true,
  });
  const patchInfo = (patch: Partial<DocumentInfoValue>) => setInfo((prev) => ({ ...prev, ...patch }));
  const { title, groupId, source, issued, expiry, official } = info;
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
  const [pickedParser, setPickedParser] = useState("");
  const parserOptions = useParserOptions(file, !formatError);
  // Giữ lựa chọn của admin nếu tệp mới vẫn đọc được bằng bộ đó, không thì về bộ mặc định.
  const parserName = parserOptions.some((option) => option.name === pickedParser)
    ? pickedParser
    : (parserOptions.find((option) => option.is_default) ?? parserOptions[0])?.name ?? "";

  useEffect(() => {
    if (!groupId && groups.length) setInfo((prev) => ({ ...prev, groupId: groups[0].id }));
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
    if (!title) patchInfo({ title: picked.name.replace(/\.[^.]+$/, "") });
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
    setSteps(Array.from({ length: 5 }, (): StepState => "todo"));
    const onStep = (index: number, state: StepState) =>
      setSteps((current) => (current ? current.map((value, i) => (i === index ? state : value)) : current));
    try {
      const result = await ingestDocument(file, groupId, buildMetadataPayload(), onStep, parserName || undefined);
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
            <UploadDropzone
              file={file}
              dragOver={dragOver}
              formatError={formatError}
              busy={busy}
              onPick={pick}
              onDragOver={(e) => {
                e.preventDefault();
                setDragOver(true);
              }}
              onDragLeave={() => setDragOver(false)}
              onDrop={drop}
              onClearFile={() => {
                setFile(null);
                setFormatError(false);
              }}
              footer={
                <ParserPicker
                  options={parserOptions}
                  value={parserName}
                  disabled={busy}
                  onChange={setPickedParser}
                />
              }
            />

            <DocumentInfoSection value={info} groups={groups} onChange={patchInfo} />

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

        <UploadProgressAside
          fileName={file?.name ?? null}
          groupName={groupName}
          steps={steps}
          elapsedSec={elapsedSec}
          progressPct={progressPct}
          failedDoc={failedDoc}
          onRemoveFailed={removeFailed}
          onReset={reset}
          onRetryMetadata={retryMetadata}
          onRetryIndex={retryIndex}
        />
      </form>
    </motion.div>
  );
}
