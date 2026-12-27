import { ArrowSquareOut, CaretLeft } from "@phosphor-icons/react";
import { motion } from "motion/react";
import { useMotionPresets } from "@/components/common";
import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { Separator } from "@/components/ui/separator";
import { sources as sourcesApi } from "@/api/student";
import type { Source } from "@/api/types";
import { useSourceDetail } from "@/apps/chat/hooks/useSourceDetail";
import { sourceTitle } from "@/apps/chat/lib/format";
import { SourcePassageBody } from "./SourcePassageBody";

/** M6: trang đọc cả Điều + Chương trên điện thoại (trượt ngang push, UC03 b3–4, 4a). */
export function SourceView({
  source,
  desktop = false,
  onBack,
  onClose,
}: {
  source: Source;
  desktop?: boolean;
  onBack: () => void;
  onClose: () => void;
}) {
  const presets = useMotionPresets();
  const { detail, error } = useSourceDetail(source.chunk_id);
  const title = detail?.document_title || sourceTitle(source);
  const subLabel = [`Nguồn ${source.citation_id}`, source.article || source.locator]
    .filter(Boolean)
    .join(" · ");

  if (desktop) {
    return (
      <Dialog open={true} onOpenChange={(next) => !next && onClose()}>
        <DialogContent className="max-h-[85vh] max-w-[680px] sm:max-w-[680px] overflow-hidden p-0">
          <DialogHeader className="min-w-0 border-b border-[var(--ui-border)] px-6 py-4">
            <DialogTitle className="text-[17px] font-semibold">{title}</DialogTitle>
            <div className="text-xs text-[var(--muted-foreground)]">{subLabel}</div>
          </DialogHeader>
          <div className="min-w-0 max-h-[60vh] overflow-y-auto px-6 py-5">
            <SourcePassageBody source={source} detail={detail} error={error} />
          </div>
          <Separator className="bg-[var(--ui-border)]" />
          <div className="flex justify-end gap-2 bg-[var(--background)] px-6 py-3.5">
            {source.chunk_id ? (
              <a
                href={sourcesApi.fileUrl(source.chunk_id)}
                target="_blank"
                rel="noopener noreferrer"
                className="inline-flex h-9 items-center gap-1.5 rounded-[var(--v2-radius)] border border-[var(--input)] bg-[var(--card)] px-3.5 text-[13px] font-medium text-[var(--foreground)] hover:bg-[var(--muted)]"
              >
                <ArrowSquareOut className="size-4" aria-hidden="true" />
                Mở tệp gốc
              </a>
            ) : null}
            <Button type="button" onClick={onClose} className="h-9 bg-[var(--primary)] hover:bg-[var(--primary-hover)]">
              Đóng
            </Button>
          </div>
        </DialogContent>
      </Dialog>
    );
  }

  return (
    <motion.div
      initial={presets.reduced ? { opacity: 0 } : { opacity: 0, x: 24 }}
      animate={presets.reduced ? { opacity: 1 } : { opacity: 1, x: 0 }}
      transition={{ duration: presets.reduced ? 0.08 : 0.28, ease: [0.2, 0.8, 0.2, 1] }}
      className="flex h-dvh flex-col bg-[var(--background)] text-[var(--foreground)]"
    >
      <header className="flex h-14 shrink-0 items-center gap-1 border-b border-[var(--ui-border)] px-2">
        <button
          className="grid size-10 shrink-0 place-items-center rounded-[var(--v2-radius)] text-[var(--foreground)] hover:bg-[var(--muted)]"
          type="button"
          aria-label="Quay lại"
          onClick={onBack}
        >
          <CaretLeft className="size-5" aria-hidden="true" />
        </button>
        <div className="min-w-0 flex-1 pr-2">
          <div className="truncate text-[15px] font-semibold leading-5 tracking-[-0.01em]">{title}</div>
          <div className="truncate text-xs leading-4 text-[var(--muted-foreground)]">{subLabel}</div>
        </div>
      </header>

      <main className="min-w-0 flex-1 overflow-y-auto p-4">
        <SourcePassageBody source={source} detail={detail} error={error} />
      </main>

      <div className="flex shrink-0 gap-2 border-t border-[var(--ui-border)] bg-[var(--background)] p-4">
        {source.chunk_id ? (
          <a
            href={sourcesApi.fileUrl(source.chunk_id)}
            target="_blank"
            rel="noopener noreferrer"
            className="inline-flex h-11 flex-1 items-center justify-center gap-1.5 rounded-[var(--v2-radius)] border border-[var(--input)] bg-[var(--card)] px-4 text-sm font-medium text-[var(--foreground)] hover:bg-[var(--muted)]"
          >
            <ArrowSquareOut className="size-4" aria-hidden="true" />
            Mở tệp gốc
          </a>
        ) : null}
        <Button
          type="button"
          onClick={onBack}
          className="h-11 flex-1 rounded-[var(--v2-radius)] bg-[var(--primary)] text-sm font-medium text-[var(--primary-foreground)] hover:bg-[var(--primary-hover)]"
        >
          Quay lại câu trả lời
        </Button>
      </div>
    </motion.div>
  );
}
