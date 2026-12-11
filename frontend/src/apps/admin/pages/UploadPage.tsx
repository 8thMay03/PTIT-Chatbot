import { useEffect, useState, type DragEvent, type FormEvent } from "react";
import { Loader2 } from "lucide-react";
import { motion } from "motion/react";
import { ErrorAlert, useMotionPresets } from "@/components/common";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardFooter } from "@/components/ui/card";
import { notify } from "@/lib/notify";
import { errorMessage } from "@/api/errors";
import { AudiencePicker } from "@/apps/admin/components/AudiencePicker";
import { Crumb } from "@/apps/admin/components/Crumb";
import { DocumentInfoSection, type DocumentInfoValue } from "@/apps/admin/components/DocumentInfoSection";
import { UploadDropzone, type UploadRowState } from "@/apps/admin/components/UploadDropzone";
import { useGroups } from "@/apps/admin/hooks/useGroups";
import {
  ingestDocument,
  ingestError,
  isAccepted,
  toAudienceItems,
  type AudienceValue,
  type StepState,
} from "@/apps/admin/lib/ingest";
import { navigate, paths } from "@/apps/admin/lib/nav";

const stripExtension = (name: string) => name.replace(/\.[^.]+$/, "");

/** Tải một hoặc nhiều tệp: lưu tệp và thông tin văn bản rồi tự trích xuất từng tệp (UC07). */
export function UploadPage({ group }: { group?: string | null } = {}) {
  const { groups, loading: groupsLoading, error: groupsError } = useGroups();
  const presets = useMotionPresets();
  const [files, setFiles] = useState<File[]>([]);
  const [rows, setRows] = useState<UploadRowState[]>([]);
  const [dragOver, setDragOver] = useState(false);
  const [info, setInfo] = useState<DocumentInfoValue>({
    title: "",
    groupId: group ?? "",
    source: "",
    issued: "",
    expiry: "",
    official: true,
    scanned: null,
  });
  const patchInfo = (patch: Partial<DocumentInfoValue>) => setInfo((prev) => ({ ...prev, ...patch }));
  const { title, groupId, source, issued, expiry, official, scanned } = info;
  const [audience, setAudience] = useState<AudienceValue>({ cohorts: [], majors: [] });
  const [error, setError] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const multiple = files.length > 1;

  // Chọn nhóm đầu tiên khi chưa chọn, hoặc khi `?group=` trỏ tới nhóm không còn (đã xóa).
  useEffect(() => {
    if (groupsLoading || groupsError || groups.some((item) => item.id === groupId)) return;
    const fallback = groups[0]?.id ?? "";
    if (fallback !== groupId) setInfo((prev) => ({ ...prev, groupId: fallback }));
  }, [groupId, groups, groupsLoading, groupsError]);

  const pick = (picked: File[]) => {
    if (!picked.length) return;
    setFiles((prev) => [...prev, ...picked]);
    setRows((prev) => [...prev, ...picked.map((): UploadRowState => ({ phase: "idle" }))]);
    if (!title && files.length === 0) patchInfo({ title: stripExtension(picked[0].name) });
  };

  const removeFile = (index: number) => {
    setFiles((prev) => prev.filter((_, i) => i !== index));
    setRows((prev) => prev.filter((_, i) => i !== index));
  };

  const drop = (event: DragEvent) => {
    event.preventDefault();
    setDragOver(false);
    pick(Array.from(event.dataTransfer.files ?? []));
  };

  const setRow = (index: number, state: UploadRowState) =>
    setRows((prev) => prev.map((row, i) => (i === index ? state : row)));

  const submit = async (event: FormEvent) => {
    event.preventDefault();
    const sendable = files.map((file, index) => ({ file, index })).filter(({ file }) => isAccepted(file));
    if (!sendable.length) {
      setError("Chọn tệp PDF hoặc DOCX trước khi tải lên.");
      return;
    }
    if ((!multiple && !title.trim()) || !groupId || !issued) {
      setError(multiple ? "Nhập nhóm tri thức và ngày ban hành." : "Nhập tên văn bản, nhóm tri thức và ngày ban hành.");
      return;
    }
    if (expiry && expiry < issued) {
      setError("Ngày hết hạn phải sau hoặc bằng ngày ban hành.");
      return;
    }
    setError("");
    setSubmitting(true);
    const succeeded: number[] = [];
    let reviewId: string | null = null;
    const extractErrors: string[] = [];
    let failed = 0;
    for (const { file, index } of sendable) {
      const onStep = (step: number, state: StepState) => {
        if (state === "running") setRow(index, { phase: step === 0 ? "storing" : "extracting" });
      };
      try {
        const result = await ingestDocument(
          file,
          groupId,
          {
            title: multiple ? stripExtension(file.name) : title.trim(),
            source: source.trim() || undefined,
            is_official: official,
            // Chỉ gửi khi quản trị viên đặt tay; bỏ trống thì bước trích xuất tự nhận diện.
            ...(scanned === null ? {} : { is_scanned: scanned }),
            issued_date: issued,
            expiry_date: expiry || undefined,
            audiences: toAudienceItems(audience),
          },
          onStep
        );
        setRow(index, { phase: result.needsReview ? "review" : "done" });
        succeeded.push(index);
        if (result.needsReview) reviewId = result.documentId;
      } catch (err) {
        const details = ingestError(err);
        if (details.extract) {
          // Tệp đã lưu nhưng trích xuất lỗi: không tải lại để khỏi trùng tên, thử lại từ danh sách tài liệu.
          setRow(index, { phase: "failed", message: details.message });
          extractErrors.push(details.message);
          succeeded.push(index);
        } else {
          failed += 1;
          setRow(index, { phase: "failed", message: errorMessage(err) });
        }
      }
    }
    const total = sendable.length;
    if (failed === 0) {
      if (extractErrors.length) {
        notify.error("Đã lưu tệp nhưng trích xuất lỗi", `${extractErrors[0]} Bấm Trích xuất tài liệu trong danh sách để thử lại.`);
      } else {
        notify.success(total > 1 ? `Đã tải lên ${total}/${total} tệp` : "Đã tải lên tài liệu");
      }
      navigate(total === 1 && reviewId ? paths.review(reviewId) : paths.group(groupId));
      return;
    }
    notify.error("Một số tệp chưa tải lên được", `Đã tải lên ${total - failed}/${total} tệp.`);
    const keep = (index: number) => !succeeded.includes(index);
    setFiles((prev) => prev.filter((_, i) => keep(i)));
    setRows((prev) => prev.filter((_, i) => keep(i)));
    setSubmitting(false);
  };

  return (
    <motion.div {...presets.fade} className="space-y-6">
      <div className="space-y-2">
        <Crumb items={[{ label: "Tài liệu tri thức", path: paths.documents }, { label: "Tải lên tài liệu" }]} />
        <div>
          <h1 className="text-[22px] font-semibold tracking-[-0.02em] text-foreground">Tải lên tài liệu</h1>
          <p className="mt-1 text-sm text-muted-foreground">
            Tải tệp và thông tin văn bản lên, hệ thống tự trích xuất nội dung và lập chỉ mục. Bản scan dừng ở bước kiểm tra nội dung.
          </p>
        </div>
      </div>

      <form className="max-w-3xl" onSubmit={submit}>
        <Card className="overflow-hidden py-0">
          <CardContent className="divide-y divide-border p-0">
            <UploadDropzone
              files={files}
              rows={rows}
              dragOver={dragOver}
              busy={submitting}
              onPick={pick}
              onDragOver={(e) => {
                e.preventDefault();
                setDragOver(true);
              }}
              onDragLeave={() => setDragOver(false)}
              onDrop={drop}
              onRemoveFile={removeFile}
            />

            <DocumentInfoSection value={info} groups={groups} onChange={patchInfo} hideTitle={multiple} />

            <section className="space-y-4 p-6">
              <h2 className="text-sm font-medium text-foreground">3. Đối tượng áp dụng</h2>
              <AudiencePicker value={audience} onChange={setAudience} />
              {error ? <ErrorAlert message={error} /> : null}
            </section>
          </CardContent>
          <CardFooter className="flex items-center justify-end gap-2.5 border-t bg-muted/35 px-6 py-4">
            <Button type="button" variant="outline" onClick={() => navigate(paths.documents)} disabled={submitting}>
              Hủy
            </Button>
            <Button type="submit" disabled={submitting}>
              {submitting ? <Loader2 className="size-4 animate-spin" aria-hidden="true" /> : null}
              Tải lên
            </Button>
          </CardFooter>
        </Card>
      </form>
    </motion.div>
  );
}
