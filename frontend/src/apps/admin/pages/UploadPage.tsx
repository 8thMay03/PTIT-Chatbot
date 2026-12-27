import { useEffect, useState, type DragEvent, type FormEvent } from "react";
import { Loader2 } from "lucide-react";
import { motion } from "motion/react";
import { ErrorAlert, useMotionPresets } from "@/components/common";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardFooter } from "@/components/ui/card";
import { notify } from "@/lib/notify";
import { documents as documentsApi } from "@/api/admin";
import { errorMessage } from "@/api/errors";
import type { ParserOption } from "@/api/types";
import { AudiencePicker } from "@/apps/admin/components/AudiencePicker";
import { Crumb } from "@/apps/admin/components/Crumb";
import { DocumentInfoSection, type DocumentInfoValue } from "@/apps/admin/components/DocumentInfoSection";
import { ParserPicker } from "@/apps/admin/components/ParserPicker";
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
import { firstSelection, isParserSelection, showsParserChoice } from "@/apps/admin/lib/parsers";

const stripExtension = (name: string) => name.replace(/\.[^.]+$/, "");

function fileExtension(name: string): string {
  const dot = name.lastIndexOf(".");
  return dot >= 0 ? name.slice(dot).toLowerCase() : "";
}

/** Một tên tệp đại diện cho mỗi đuôi, để hỏi danh sách bộ trích xuất đúng một lần. */
function parserSamples(files: File[]): Record<string, string> {
  const samples: Record<string, string> = {};
  for (const file of files) {
    if (!isAccepted(file)) continue;
    const ext = fileExtension(file.name);
    if (!(ext in samples)) samples[ext] = file.name;
  }
  return samples;
}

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
  const [parsersByExt, setParsersByExt] = useState<Record<string, ParserOption[]>>({});
  const [selection, setSelection] = useState("");
  const [error, setError] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const multiple = files.length > 1;
  const parserQueryKey = JSON.stringify(parserSamples(files));
  const parserLists = Object.values(parsersByExt);
  const options = parserLists.find((list) => showsParserChoice(list, firstSelection(list))) ?? parserLists[0] ?? [];
  const parserName = isParserSelection(selection, options) ? selection : firstSelection(options);
  const directRead = files.filter((file) => {
    if (!isAccepted(file) || !showsParserChoice(options, parserName)) return false;
    const list = parsersByExt[fileExtension(file.name)] ?? [];
    return list.length > 0 && !isParserSelection(parserName, list);
  });

  // Danh sách bộ trích xuất phụ thuộc đuôi tệp. PDF/DOCX có thể có LlamaParse; Markdown thì không.
  useEffect(() => {
    const samples = JSON.parse(parserQueryKey) as Record<string, string>;
    const entries = Object.entries(samples);
    if (!entries.length) {
      setParsersByExt((prev) => (Object.keys(prev).length ? {} : prev));
      return;
    }
    const controller = new AbortController();
    Promise.all(
      entries.map(async ([ext, name]) => {
        const data = await documentsApi.parsers(name, controller.signal);
        return [ext, data.parsers] as const;
      })
    )
      .then((rows) => {
        if (!controller.signal.aborted) setParsersByExt(Object.fromEntries(rows));
      })
      .catch(() => {
        if (!controller.signal.aborted) setParsersByExt({});
      });
    return () => controller.abort();
  }, [parserQueryKey]);

  // Chọn nhóm đầu tiên khi chưa chọn, hoặc khi `?group=` trỏ tới nhóm không còn (đã xóa).
  useEffect(() => {
    if (groupsLoading || groupsError || groups.some((item) => item.id === groupId)) return;
    const fallback = groups[0]?.id ?? "";
    if (fallback !== groupId) setInfo((prev) => ({ ...prev, groupId: fallback }));
  }, [groupId, groups, groupsLoading, groupsError]);

  // Nhóm mở form tải lên (`?group=`), không phải nhóm đang chọn trong form: đường dẫn trỏ về nơi vừa đi tới.
  const entryGroup = groups.find((item) => item.id === group);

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

  const parserForFile = (file: File): string | undefined => {
    const list = parsersByExt[fileExtension(file.name)] ?? [];
    if (!list.length) return undefined;
    const chosen = isParserSelection(parserName, list) ? parserName : firstSelection(list);
    return chosen || undefined;
  };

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
    const extractErrors: string[] = [];
    let failed = 0;
    for (const { file, index } of sendable) {
      const onStep = (step: number, state: StepState) => {
        if (state === "running") setRow(index, { phase: step === 0 ? "storing" : "extracting" });
      };
      try {
        await ingestDocument(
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
          onStep,
          undefined,
          parserForFile(file)
        );
        setRow(index, { phase: "done" });
        succeeded.push(index);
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
      navigate(paths.group(groupId));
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
        <Crumb
          items={[
            { label: "Tài liệu tri thức", path: paths.documents },
            ...(entryGroup ? [{ label: entryGroup.name, path: paths.group(entryGroup.id) }] : []),
            { label: "Tải lên tài liệu" },
          ]}
        />
        <div>
          <h1 className="text-[22px] font-semibold tracking-[-0.02em] text-foreground">Tải lên tài liệu</h1>
          <p className="mt-1 text-sm text-muted-foreground">
            Tải tệp và thông tin văn bản lên, hệ thống tự trích xuất nội dung và lập chỉ mục.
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

            {showsParserChoice(options, parserName) ? (
              <section className="space-y-3 p-6">
                <ParserPicker options={options} value={parserName} disabled={submitting} onChange={setSelection} />
                {directRead.length ? (
                  <p className="text-xs text-muted-foreground">
                    {directRead.map((file) => `“${file.name}”`).join(", ")} đọc trực tiếp, không dùng bộ trích xuất đang chọn.
                  </p>
                ) : null}
              </section>
            ) : null}

            <DocumentInfoSection value={info} groups={groups} onChange={patchInfo} hideTitle={multiple} />

            <section className="space-y-4 p-6">
              <h2 className="text-sm font-medium text-foreground">3. Đối tượng áp dụng</h2>
              <AudiencePicker value={audience} onChange={setAudience} />
              {error ? <ErrorAlert message={error} /> : null}
            </section>
          </CardContent>
          <CardFooter className="flex items-center justify-end gap-2.5 border-t bg-muted/35 px-6 py-4">
            <Button
              type="button"
              variant="outline"
              onClick={() => navigate(entryGroup ? paths.group(entryGroup.id) : paths.documents)}
              disabled={submitting}
            >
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
