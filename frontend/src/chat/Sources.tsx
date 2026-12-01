import { useEffect, useMemo, useState } from "react";
import { AlertTriangle, Check, ChevronDown, ChevronLeft, ChevronRight, ExternalLink, X } from "lucide-react";
import { motion } from "motion/react";
import { Drawer } from "vaul";
import { cn } from "cn";
import { ErrorAlert, useMotionPresets } from "@/components/app";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { Separator } from "@/components/ui/separator";
import { Skeleton } from "@/components/ui/skeleton";
import { errorMessage } from "../api/http";
import { sources as sourcesApi } from "../api/student";
import type { Source, SourceDetail } from "../api/types";
import { formatDay, sourceTitle } from "./format";

export interface ParsedClause {
  num: string | null;
  text: string;
}

/** Bỏ ký hiệu Markdown thô ở trích đoạn nguồn và văn bản gốc (P2). */
export function stripMarkdownSyntax(raw: string): string {
  return raw
    .replace(/^#{1,6}\s+/gm, "")
    .replace(/\*\*(.*?)\*\*/g, "$1")
    .replace(/__(.*?)__/g, "$1")
    .replace(/`([^`]+)`/g, "$1")
    .replace(/^\s*[-*+]\s+/gm, "")
    .trim();
}

/** Rút danh sách số hiệu Khoản được trích dẫn; trống nếu không xác định (P3). */
export function knownClauseNumbers(source: Pick<Source, "clauses" | "locator">): Set<string> {
  const nums = new Set<string>();
  for (const c of source.clauses ?? []) {
    const m = /(\d+[a-z]?)/i.exec(c);
    if (m) nums.add(m[1].toLowerCase());
  }
  const loc = source.locator ?? "";
  for (const m of loc.matchAll(/khoản\s+(\d+[a-z]?)/gi)) {
    nums.add(m[1].toLowerCase());
  }
  return nums;
}

/** Tách nội dung thành từng Khoản đánh số (1., 2., ...) sau khi bỏ Markdown. */
export function parseClauses(rawText: string): ParsedClause[] {
  const clean = stripMarkdownSyntax(rawText);
  if (!clean) return [];
  const lines = clean.split("\n").map((l) => l.trim()).filter(Boolean);
  const clauses: ParsedClause[] = [];

  for (const line of lines) {
    const match = /^(?:Khoản\s+)?(\d+[a-z]?)[.)]\s+(.+)$/i.exec(line);
    if (match) {
      clauses.push({ num: match[1], text: match[2].trim() });
    } else if (clauses.length > 0 && clauses[clauses.length - 1].num !== null) {
      clauses[clauses.length - 1].text = `${clauses[clauses.length - 1].text} ${line}`;
    } else {
      clauses.push({ num: null, text: line });
    }
  }
  return clauses;
}

function splitSectionHeading(sectionPath: string | null | undefined, article: string | null | undefined): {
  chapter: string | null;
  heading: string | null;
} {
  const parts = (sectionPath || "")
    .split(/\s*[>›/]\s*/)
    .map((p) => p.trim())
    .filter(Boolean);
  if (parts.length >= 2) {
    return {
      chapter: parts.slice(0, -1).join(" · "),
      heading: parts[parts.length - 1],
    };
  }
  if (parts.length === 1) {
    return { chapter: null, heading: parts[0] };
  }
  return { chapter: null, heading: article ?? null };
}

function distinctDocumentCount(items: Source[]): number {
  const keys = new Set(items.map((s) => s.document_id || s.document_title || s.source_name));
  return Math.max(1, keys.size);
}

function useSourceDetail(chunkId: string | null) {
  const [detail, setDetail] = useState<SourceDetail | null>(null);
  const [error, setError] = useState("");
  useEffect(() => {
    if (!chunkId) return undefined;
    const controller = new AbortController();
    setDetail(null);
    setError("");
    sourcesApi
      .get(chunkId, controller.signal)
      .then(setDetail)
      .catch((err) => !controller.signal.aborted && setError(errorMessage(err)));
    return () => controller.abort();
  }, [chunkId]);
  return { detail, error };
}

function SourceBadges({
  source,
  detail,
}: {
  source: Source;
  detail: SourceDetail | null;
}) {
  const official = detail?.is_official ?? source.is_official;
  const issued = detail?.issued_date ?? source.issued_date;
  const expiry = detail?.expiry_date;
  const orgSource = detail?.source;
  if (!official && !issued && !expiry && !orgSource) return null;

  return (
    <div className="flex flex-wrap gap-1.5">
      {official ? (
        <Badge
          variant="outline"
          className="h-[22px] gap-1 border-transparent bg-[var(--ui-success-soft)] px-2 text-xs font-medium text-[var(--ui-success)]"
        >
          <Check className="size-3" strokeWidth={2.4} aria-hidden="true" />
          Văn bản chính thức
        </Badge>
      ) : null}
      {issued ? (
        <Badge variant="outline" className="h-[22px] border-[var(--ui-border)] bg-transparent px-2 text-xs font-normal text-[var(--muted-foreground)]">
          Ban hành {formatDay(issued)}
        </Badge>
      ) : null}
      {expiry ? (
        <Badge variant="outline" className="h-[22px] border-[var(--ui-border)] bg-transparent px-2 text-xs font-normal text-[var(--muted-foreground)]">
          Hết hạn {formatDay(expiry)}
        </Badge>
      ) : null}
      {orgSource ? (
        <Badge variant="outline" className="h-[22px] border-[var(--ui-border)] bg-transparent px-2 text-xs font-normal text-[var(--muted-foreground)]">
          {orgSource}
        </Badge>
      ) : null}
    </div>
  );
}

function ClauseExcerptBox({
  text,
  source,
  inBox = true,
}: {
  text: string;
  source: Source;
  inBox?: boolean;
}) {
  const clauses = useMemo(() => parseClauses(text), [text]);
  const highlighted = useMemo(() => knownClauseNumbers(source), [source]);

  if (!clauses.length) return null;

  return (
    <div
      className={cn(
        "flex flex-col gap-1.5",
        inBox && "rounded-[var(--v2-radius)] bg-[var(--muted)] p-3"
      )}
    >
      {clauses.map((clause, idx) => {
        const shouldMark = Boolean(clause.num && highlighted.has(clause.num.toLowerCase()));
        return (
          <div
            key={`${clause.num ?? "p"}-${idx}`}
            className={cn(
              "flex gap-2 text-sm leading-[22px] text-[var(--foreground)]",
              !inBox && "gap-2.5 text-[15px] leading-[25px]"
            )}
          >
            {clause.num ? (
              <b className="min-w-[18px] font-medium text-[var(--subtle-foreground)]">{clause.num}.</b>
            ) : null}
            <span className="flex-1">
              {shouldMark ? (
                <mark className="rounded-[3px] bg-[var(--mark)] px-0.5 text-inherit">{clause.text}</mark>
              ) : (
                clause.text
              )}
            </span>
          </div>
        );
      })}
    </div>
  );
}

const STATUS_NOTE: Partial<Record<SourceDetail["status"], string>> = {
  superseded: "đã được thay thế",
  deleted: "đã bị xóa",
};

function ReplacedBanner({ detail }: { detail: SourceDetail | null }) {
  const presets = useMotionPresets();
  const label = detail ? STATUS_NOTE[detail.status] : undefined;
  if (!label) return null;
  return (
    <motion.div
      {...presets.riseSm}
      transition={
        presets.reduced
          ? presets.riseSm.transition
          : { ...presets.riseSm.transition, delay: 0.12 }
      }
      role="note"
      className="flex items-start gap-2.5 rounded-[10px] border border-[#f2dc9b] bg-[var(--ui-warning-soft)] px-3.5 py-3 text-[13px] leading-[19px] text-[var(--ui-warning)]"
    >
      <AlertTriangle className="mt-0.5 size-4 shrink-0" aria-hidden="true" />
      <div className="space-y-0.5">
        <div className="font-medium text-[var(--foreground)]">Văn bản này {label}</div>
        <p className="text-[var(--foreground)]/85">
          Đoạn dưới đây là nội dung đã được trích tại thời điểm trả lời và có thể khác với bản mới.
        </p>
      </div>
    </motion.div>
  );
}

/** Danh sách nguồn gọn dưới câu trả lời trên điện thoại (M4, UC03 b1–2). */
export function SourceList({ items, onOpen }: { items: Source[]; onOpen: (source: Source) => void }) {
  if (!items.length) return null;
  return (
    <section aria-label="Nguồn trích dẫn" className="flex flex-col gap-1.5">
      {items.map((source) => {
        const where = source.locator || source.section_path;
        const meta = [where, source.issued_date ? `Ban hành ${formatDay(source.issued_date)}` : ""]
          .filter(Boolean)
          .join(" · ");
        return (
          <button
            key={source.citation_id}
            type="button"
            onClick={() => onOpen(source)}
            className="flex w-full items-center gap-2.5 rounded-[10px] border border-[var(--ui-border)] bg-[var(--card)] px-3 py-2.5 text-left transition-colors hover:bg-[var(--muted)]"
          >
            <span className="inline-flex h-[18px] min-w-[18px] shrink-0 items-center justify-center rounded-[5px] border border-[var(--ui-border)] bg-[var(--muted)] px-[5px] text-[11px] font-semibold text-[var(--muted-foreground)]">
              {source.citation_id}
            </span>
            <span className="min-w-0 flex-1">
              <span className="block truncate text-[13px] font-medium leading-[18px] text-[var(--foreground)]">
                {sourceTitle(source)}
              </span>
              {meta ? (
                <span className="block truncate text-xs leading-4 text-[var(--muted-foreground)]">{meta}</span>
              ) : null}
            </span>
            <ChevronRight className="size-4 shrink-0 text-[var(--subtle-foreground)]" aria-hidden="true" />
          </button>
        );
      })}
    </section>
  );
}

function SourceDetailCard({
  source,
  active,
  onSelect,
  onOpenFull,
}: {
  source: Source;
  active: boolean;
  onSelect: () => void;
  onOpenFull?: (source: Source) => void;
}) {
  const { detail } = useSourceDetail(active ? source.chunk_id : null);
  const presets = useMotionPresets();
  const where = source.locator || source.section_path || detail?.section_path;

  if (!active) {
    return (
      <button
        type="button"
        onClick={onSelect}
        className="flex w-full items-center gap-2.5 rounded-[12px] border border-[var(--ui-border)] bg-[var(--card)] px-4 py-3.5 text-left transition-colors hover:bg-[var(--muted)]"
      >
        <span className="inline-flex h-[18px] min-w-[18px] shrink-0 items-center justify-center rounded-[5px] border border-[var(--ui-border)] bg-[var(--muted)] px-[5px] text-[11px] font-semibold text-[var(--muted-foreground)]">
          {source.citation_id}
        </span>
        <span className="min-w-0 flex-1">
          <span className="block truncate text-[13px] font-medium leading-[18px] text-[var(--foreground)]">
            {sourceTitle(source)}
          </span>
          {where ? (
            <span className="block truncate text-xs leading-4 text-[var(--muted-foreground)]">{where}</span>
          ) : null}
        </span>
        <ChevronDown className="size-4 shrink-0 text-[var(--subtle-foreground)]" aria-hidden="true" />
      </button>
    );
  }

  return (
    <motion.article
      {...presets.riseSm}
      className="flex flex-col gap-3 rounded-[12px] border border-[#ecd3d1] bg-[var(--card)] p-4 shadow-[0_0_0_3px_var(--primary-soft)]"
    >
      <div className="flex items-start gap-2.5">
        <span className="mt-0.5 inline-flex h-[18px] min-w-[18px] shrink-0 items-center justify-center rounded-[5px] border border-[#ecd3d1] bg-[var(--primary-soft)] px-[5px] text-[11px] font-semibold text-[var(--primary)]">
          {source.citation_id}
        </span>
        <div className="min-w-0 flex-1">
          <div className="text-[15px] font-semibold leading-5 text-[var(--foreground)]">{sourceTitle(source)}</div>
          {where ? <div className="mt-0.5 text-[13px] leading-[18px] text-[var(--muted-foreground)]">{where}</div> : null}
        </div>
      </div>

      <SourceBadges source={source} detail={detail} />
      <ReplacedBanner detail={detail} />

      {source.excerpt ? <ClauseExcerptBox text={source.excerpt} source={source} inBox /> : null}

      <div className="flex gap-2">
        {onOpenFull ? (
          <Button
            type="button"
            variant="outline"
            size="sm"
            className="h-8 flex-1 rounded-[var(--v2-radius)] border-[var(--input)] text-[13px]"
            onClick={() => onOpenFull(source)}
          >
            Xem cả Điều
          </Button>
        ) : null}
        {source.chunk_id ? (
          <a
            href={sourcesApi.fileUrl(source.chunk_id)}
            target="_blank"
            rel="noopener noreferrer"
            className="inline-flex h-8 flex-1 items-center justify-center gap-1.5 rounded-[var(--v2-radius)] px-3 text-[13px] font-medium text-[var(--foreground)] hover:bg-[var(--muted)]"
          >
            <ExternalLink className="size-3.5" aria-hidden="true" />
            Tệp gốc
          </a>
        ) : null}
      </div>
    </motion.article>
  );
}

/** M5: ngăn kéo Vaul snap 50% / 92% trên điện thoại (UC03 b1–2). */
export function SourcesSheet({
  open,
  items,
  activeId,
  onSelect,
  onOpen,
  onClose,
}: {
  open: boolean;
  items: Source[];
  activeId: number | null;
  onSelect?: (id: number) => void;
  onOpen: (source: Source) => void;
  onClose: () => void;
}) {
  const [snap, setSnap] = useState<number | string | null>(0.92);
  const currentActive = activeId ?? items[0]?.citation_id ?? null;
  const docCount = distinctDocumentCount(items);

  return (
    <Drawer.Root
      open={open}
      onOpenChange={(next) => !next && onClose()}
      snapPoints={[0.5, 0.92]}
      activeSnapPoint={snap}
      setActiveSnapPoint={setSnap}
    >
      <Drawer.Portal>
        <Drawer.Overlay className="fixed inset-0 z-50 bg-black/40" />
        <Drawer.Content
          aria-label="Nguồn trích dẫn"
          className="fixed inset-x-0 bottom-0 z-50 flex max-h-[92dvh] flex-col rounded-t-[16px] bg-[var(--background)] text-[var(--foreground)] shadow-[var(--v2-shadow-lg)] outline-none"
        >
          <div className="flex justify-center pb-1 pt-2.5">
            <Drawer.Handle className="h-1 w-10 rounded-full bg-[var(--input)]" />
          </div>
          <div className="flex items-center justify-between px-5 pb-3 pt-1">
            <div>
              <Drawer.Title className="text-[17px] font-semibold leading-6 tracking-[-0.015em]">
                Nguồn
              </Drawer.Title>
              <Drawer.Description className="text-xs leading-4 text-[var(--muted-foreground)]">
                {items.length} đoạn · {docCount} văn bản
              </Drawer.Description>
            </div>
            <button
              type="button"
              aria-label="Đóng"
              onClick={onClose}
              className="grid size-8 place-items-center rounded-[var(--v2-radius)] text-[var(--muted-foreground)] hover:bg-[var(--muted)]"
            >
              <X className="size-4" aria-hidden="true" />
            </button>
          </div>

          <div className="flex-1 space-y-2.5 overflow-y-auto px-4 pb-5">
            {items.map((source) => (
              <SourceDetailCard
                key={source.citation_id}
                source={source}
                active={source.citation_id === currentActive}
                onSelect={() => onSelect?.(source.citation_id)}
                onOpenFull={onOpen}
              />
            ))}
            <p className="px-1 pt-1 text-xs leading-4 text-[var(--subtle-foreground)]">
              Đoạn được đánh dấu là phần câu trả lời dựa vào. Hãy đối chiếu văn bản gốc trước khi làm thủ tục.
            </p>
          </div>
        </Drawer.Content>
      </Drawer.Portal>
    </Drawer.Root>
  );
}

/** W2: cột nguồn bên phải trên web 1440; trượt 320ms từ phải. */
export function SourcesAside({
  items,
  activeId,
  onSelect,
  onOpenFull,
  onClose,
}: {
  items: Source[];
  activeId: number | null;
  onSelect: (id: number) => void;
  onOpenFull?: (source: Source) => void;
  onClose: () => void;
}) {
  const presets = useMotionPresets();
  const docCount = distinctDocumentCount(items);

  return (
    <motion.aside
      initial={presets.reduced ? { opacity: 0 } : { opacity: 0, x: 24 }}
      animate={presets.reduced ? { opacity: 1 } : { opacity: 1, x: 0 }}
      exit={presets.reduced ? { opacity: 0 } : { opacity: 0, x: 24 }}
      transition={{ duration: presets.reduced ? 0.08 : 0.32, ease: [0.2, 0.8, 0.2, 1] }}
      aria-label="Nguồn trích dẫn"
      className="flex w-[380px] flex-none flex-col border-l border-[var(--ui-border)] bg-[var(--card)]"
    >
      <div className="flex h-[52px] shrink-0 items-center justify-between border-b border-[var(--ui-border)] pl-5 pr-3">
        <div className="flex items-baseline gap-2">
          <span className="text-[15px] font-semibold leading-5 tracking-[-0.01em]">Nguồn</span>
          <span className="text-xs text-[var(--muted-foreground)]">
            {items.length} đoạn · {docCount} văn bản
          </span>
        </div>
        <button
          className="grid size-8 place-items-center rounded-[var(--v2-radius)] text-[var(--muted-foreground)] hover:bg-[var(--muted)]"
          type="button"
          aria-label="Đóng"
          onClick={onClose}
        >
          <X className="size-4" aria-hidden="true" />
        </button>
      </div>
      <div className="flex-1 space-y-2.5 overflow-y-auto p-4">
        {items.map((source) => (
          <SourceDetailCard
            key={source.citation_id}
            source={source}
            active={source.citation_id === activeId}
            onSelect={() => onSelect(source.citation_id)}
            onOpenFull={onOpenFull}
          />
        ))}
      </div>
    </motion.aside>
  );
}

/** M6 & dialog chi tiết Điều: hiển thị Chương + Điều + các Khoản sạch + nút mở tệp gốc. */
function SourcePassageBody({
  source,
  detail,
  error,
}: {
  source: Source;
  detail: SourceDetail | null;
  error: string;
}) {
  const presets = useMotionPresets();
  const { chapter, heading } = splitSectionHeading(detail?.section_path ?? source.section_path, source.article);

  return (
    <div className="flex flex-col gap-4">
      <ReplacedBanner detail={detail} />
      <SourceBadges source={source} detail={detail} />

      {error ? <ErrorAlert message={error} guidance="Bạn có thể thử tải lại hoặc mở tệp gốc." /> : null}

      {detail ? (
        <motion.div {...presets.fade} className="flex flex-col gap-3">
          {chapter ? (
            <div className="text-[11px] font-semibold uppercase leading-4 tracking-[0.06em] text-[var(--subtle-foreground)]">
              {chapter}
            </div>
          ) : null}
          {heading ? (
            <h2 className="text-[18px] font-semibold leading-6 tracking-[-0.015em] text-[var(--foreground)]">
              {heading}
            </h2>
          ) : null}
          <ClauseExcerptBox text={detail.content} source={source} inBox={false} />
        </motion.div>
      ) : !error ? (
        <div className="space-y-2.5 pt-2" aria-hidden="true">
          <Skeleton className="h-4 w-48" />
          <Skeleton className="h-4 w-full" />
          <Skeleton className="h-4 w-5/6" />
          <Skeleton className="h-4 w-4/5" />
        </div>
      ) : null}
    </div>
  );
}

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
        <DialogContent className="max-h-[85vh] max-w-[680px] overflow-hidden p-0">
          <DialogHeader className="border-b border-[var(--ui-border)] px-6 py-4">
            <DialogTitle className="text-[17px] font-semibold">{title}</DialogTitle>
            <div className="text-xs text-[var(--muted-foreground)]">{subLabel}</div>
          </DialogHeader>
          <div className="max-h-[60vh] overflow-y-auto px-6 py-5">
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
                <ExternalLink className="size-4" aria-hidden="true" />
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
          <ChevronLeft className="size-5" aria-hidden="true" />
        </button>
        <div className="min-w-0 flex-1 pr-2">
          <div className="truncate text-[15px] font-semibold leading-5 tracking-[-0.01em]">{title}</div>
          <div className="truncate text-xs leading-4 text-[var(--muted-foreground)]">{subLabel}</div>
        </div>
      </header>

      <main className="flex-1 overflow-y-auto p-4">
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
            <ExternalLink className="size-4" aria-hidden="true" />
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
