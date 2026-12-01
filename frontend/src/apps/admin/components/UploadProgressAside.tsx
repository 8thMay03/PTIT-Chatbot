import { AlertCircle, RotateCcw, Trash2 } from "lucide-react";
import { AnimatePresence, motion } from "motion/react";
import { cn } from "@/lib/utils";
import { EASE_OUT, useMotionPresets } from "@/components/common";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { StepRow } from "@/apps/admin/components/StepRow";
import { formatIndexFailure, type StepState } from "@/apps/admin/lib/ingest";

const STEPS = [
  { title: "Kiểm tra định dạng, lưu tệp gốc" },
  { title: "Trích xuất nội dung", sub: "Giữ tiêu đề và bảng biểu" },
  { title: "Chia đoạn theo Chương, Điều, Khoản và chia cố định", sub: "Gắn khóa, ngành, năm học, ngày hết hạn" },
  { title: "Tách từ, tạo vector nhúng, lưu các đoạn" },
];

function formatElapsed(seconds: number): string {
  const mins = String(Math.floor(seconds / 60)).padStart(2, "0");
  const secs = String(seconds % 60).padStart(2, "0");
  return `${mins}:${secs}`;
}

export function UploadProgressAside({
  fileName,
  groupName,
  steps,
  elapsedSec,
  progressPct,
  failedDoc,
  onRemoveFailed,
  onReset,
  onRetryMetadata,
  onRetryIndex,
}: {
  fileName: string | null;
  groupName: string;
  steps: StepState[] | null;
  elapsedSec: number;
  progressPct: number;
  failedDoc: { id: string | null; stage: "extract" | "metadata" | "index"; message: string } | null;
  onRemoveFailed: () => void;
  onReset: () => void;
  onRetryMetadata: () => void;
  onRetryIndex: () => void;
}) {
  const presets = useMotionPresets();

  return (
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
            {fileName ?? "Chưa có tệp nào được gửi lên"}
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
                      <Button type="button" variant="outline" size="sm" onClick={onRemoveFailed}>
                        <Trash2 size={14} aria-hidden="true" />
                        Xóa tài liệu
                      </Button>
                      <Button type="button" size="sm" onClick={onReset}>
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
                      <Button type="button" variant="outline" size="sm" onClick={onRemoveFailed}>
                        <Trash2 size={14} aria-hidden="true" />
                        Xóa tài liệu
                      </Button>
                      <Button type="button" size="sm" onClick={onRetryMetadata}>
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
                          <Button type="button" variant="outline" size="sm" onClick={onRemoveFailed}>
                            <Trash2 size={14} aria-hidden="true" />
                            Xóa tài liệu
                          </Button>
                          <Button type="button" size="sm" onClick={onRetryIndex}>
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
  );
}
