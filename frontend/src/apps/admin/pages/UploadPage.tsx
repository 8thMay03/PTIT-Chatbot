import { useEffect, useState, type DragEvent, type FormEvent } from "react";
import { Loader2 } from "lucide-react";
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
import { UploadDropzone } from "@/apps/admin/components/UploadDropzone";
import { useGroups } from "@/apps/admin/hooks/useGroups";
import { isAccepted, toAudienceItems, type AudienceValue } from "@/apps/admin/lib/ingest";
import { navigate, paths } from "@/apps/admin/lib/nav";

/** Tải tệp và thông tin văn bản lên trước. Trích xuất là nút trên từng tài liệu. */
export function UploadPage({ group }: { group?: string | null } = {}) {
  const { groups, loading: groupsLoading, error: groupsError } = useGroups();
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
  const [error, setError] = useState("");
  const [submitting, setSubmitting] = useState(false);

  // Chọn nhóm đầu tiên khi chưa chọn, hoặc khi `?group=` trỏ tới nhóm không còn (đã xóa).
  useEffect(() => {
    if (groupsLoading || groupsError || groups.some((item) => item.id === groupId)) return;
    const fallback = groups[0]?.id ?? "";
    if (fallback !== groupId) setInfo((prev) => ({ ...prev, groupId: fallback }));
  }, [groupId, groups, groupsLoading, groupsError]);

  const pick = (picked: File | null | undefined) => {
    if (!picked) return;
    setFile(picked);
    setFormatError(!isAccepted(picked));
    if (!title) patchInfo({ title: picked.name.replace(/\.[^.]+$/, "") });
  };

  const drop = (event: DragEvent) => {
    event.preventDefault();
    setDragOver(false);
    pick(event.dataTransfer.files?.[0]);
  };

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
    setSubmitting(true);
    try {
      const stored = await documentsApi.store(file, groupId, {
        title: title.trim(),
        source: source.trim() || undefined,
        is_official: official,
        issued_date: issued,
        expiry_date: expiry || undefined,
        audiences: toAudienceItems(audience),
      });
      notify.success("Đã tải lên tài liệu", "Bấm Trích xuất tài liệu khi muốn trích xuất nội dung.");
      navigate(paths.group(stored.dataset_id || groupId));
    } catch (err) {
      const message = errorMessage(err);
      setError(message);
      notify.error("Tải lên thất bại", message);
      setSubmitting(false);
    }
  };

  return (
    <motion.div {...presets.fade} className="space-y-6">
      <div className="space-y-2">
        <Crumb items={[{ label: "Tài liệu tri thức", path: paths.documents }, { label: "Tải lên tài liệu" }]} />
        <div>
          <h1 className="text-[22px] font-semibold tracking-[-0.02em] text-foreground">Tải lên tài liệu</h1>
          <p className="mt-1 text-sm text-muted-foreground">
            Tải tệp và thông tin văn bản lên trước. Trích xuất nội dung khi bạn bấm Trích xuất tài liệu.
          </p>
        </div>
      </div>

      <form className="max-w-3xl" onSubmit={submit}>
        <Card className="overflow-hidden py-0">
          <CardContent className="divide-y divide-border p-0">
            <UploadDropzone
              file={file}
              dragOver={dragOver}
              formatError={formatError}
              busy={submitting}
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
            />

            <DocumentInfoSection value={info} groups={groups} onChange={patchInfo} />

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
