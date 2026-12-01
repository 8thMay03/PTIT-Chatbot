import { useEffect, useLayoutEffect, useMemo, useRef, useState, type MouseEvent, type ReactNode, type RefObject } from "react";
import {
  AlertCircle,
  Ban,
  Building2,
  Check,
  ChevronDown,
  CornerDownRight,
  Loader2,
  Lock,
  RefreshCw,
  Search,
  ServerCrash,
  ThumbsDown,
  ThumbsUp,
  WifiOff,
} from "lucide-react";
import { AnimatePresence, motion } from "motion/react";
import { cn } from "cn";
import { useMotionPresets } from "@/components/app";
import { Badge } from "@/components/ui/badge";
import { Skeleton } from "@/components/ui/skeleton";
import type { Rating, Source } from "../api/types";
import { renderMarkdownHtml } from "../lib/markdown";
import { sourceTitle } from "./format";
import { SourceList } from "./Sources";
import { StreamingMarkdown } from "./StreamingMarkdown";
import type { Turn } from "./useChat";

interface Props {
  turn: Turn;
  desktop?: boolean;
  latest?: boolean;
  busy?: boolean;
  activeCitationId?: number | null;
  scrollContainerRef?: RefObject<HTMLElement | null>;
  onCite: (citationId: number) => void;
  onOpenSource?: (source: Source) => void;
  onRate: (rating: Rating) => void;
  onAskRelated?: (question: string) => void;
  onRetry: () => void;
}

/** Bỏ ký hiệu Markdown thô ở trích đoạn xem nhanh (spec 09 P2). */
function plainExcerpt(raw: string): string {
  return raw
    .replace(/^#{1,6}\s+/gm, "")
    .replace(/\*\*(.*?)\*\*/g, "$1")
    .replace(/\*(.*?)\*/g, "$1")
    .replace(/`([^`]+)`/g, "$1")
    .replace(/\s+/g, " ")
    .trim();
}

/**
 * Tổng hợp nhãn "Áp dụng cho" từ `sources[].audiences` (P2, QT4).
 * Ẩn hoàn toàn nếu backend chưa trả trường `audiences`.
 */
function buildAudienceLabels(sources: Source[]): string[] {
  const withField = sources.filter((s) => Array.isArray(s.audiences));
  if (!withField.length) return [];

  const cohorts = new Set<string>();
  const majors = new Set<string>();
  let allCohorts = false;
  let allMajors = false;

  for (const s of withField) {
    const items = s.audiences ?? [];
    if (items.length === 0) {
      allCohorts = true;
      allMajors = true;
      continue;
    }
    for (const aud of items) {
      if (aud.cohort) cohorts.add(`Khóa ${aud.cohort}`);
      else allCohorts = true;
      if (aud.major) majors.add(aud.major);
      else allMajors = true;
    }
  }

  const labels: string[] = [];
  if (cohorts.size > 0) labels.push(...[...cohorts].sort());
  else if (allCohorts) labels.push("Tất cả khóa");

  if (majors.size > 0) labels.push(...[...majors].sort());
  else if (allMajors) labels.push("Tất cả ngành");

  return labels;
}

function PlainMarkdown({ text, turn, onCite }: { text: string; turn: Turn; onCite: (id: number) => void }) {
  const html = renderMarkdownHtml(text, turn.sources);
  const click = (event: MouseEvent<HTMLDivElement>) => {
    const chip = (event.target as HTMLElement).closest<HTMLElement>("[data-citation-id]");
    if (chip) onCite(Number(chip.dataset.citationId));
  };
  return <div className="prose max-w-none" onClick={click} dangerouslySetInnerHTML={{ __html: html }} />;
}

function parseNoContextAnswer(raw: string): {
  note: string;
  department: string | null;
  contact: string | null;
} {
  const basePrefix = /^Chưa tìm thấy thông tin này trong tài liệu\.?\s*/i;
  let body = raw.trim().replace(basePrefix, "").trim();
  const contactMatch = /Bạn vui lòng liên hệ\s+(.+?)\s+để được hỗ trợ\.?$/i.exec(body);
  if (!contactMatch) {
    return {
      note: body || "Các văn bản hiện có chưa nêu rõ nội dung này.",
      department: null,
      contact: null,
    };
  }
  const note = body.slice(0, contactMatch.index).trim();
  const target = contactMatch[1].trim();
  const parenMatch = /^(.+?)\s*\(([^)]+)\)$/.exec(target);
  return {
    note: note || "Các văn bản hiện có chưa nêu rõ chế độ này. Bạn nên hỏi trực tiếp phòng phụ trách:",
    department: parenMatch ? parenMatch[1].trim() : target,
    contact: parenMatch ? parenMatch[2].trim() : null,
  };
}

/** Thẻ trạng thái: từ chối (4a), không đủ căn cứ (7a, QT2), lỗi (8a, mục 2.3.4). */
function StatusCard({
  tone,
  icon,
  title,
  children,
}: {
  tone: "neutral" | "butter" | "error";
  icon: ReactNode;
  title: string;
  children: ReactNode;
}) {
  const presets = useMotionPresets();
  if (tone === "error") {
    return (
      <motion.article
        {...presets.riseSm}
        role="alert"
        className="flex items-start gap-3 rounded-[12px] border border-[#f5cdc8] bg-[var(--destructive-soft)] p-3.5 text-[#7a1a12]"
      >
        <span className="mt-0.5 shrink-0">{icon}</span>
        <div className="min-w-0 flex-1 space-y-2">
          <div>
            <div className="text-[13px] font-medium leading-[18px]">{title}</div>
            <div className="mt-0.5 text-[13px] leading-[19px] text-[#7a1a12]">{children}</div>
          </div>
        </div>
      </motion.article>
    );
  }
  return (
    <motion.article
      {...presets.riseSm}
      className="flex flex-col gap-3 rounded-[12px] border border-[var(--ui-border)] bg-[var(--card)] p-3.5"
    >
      <div className="flex items-start gap-3">
        <span
          className={cn(
            "grid size-8 shrink-0 place-items-center rounded-[8px]",
            tone === "neutral"
              ? "bg-[var(--muted)] text-[var(--muted-foreground)]"
              : "bg-[var(--ui-warning-soft)] text-[var(--ui-warning)]"
          )}
        >
          {icon}
        </span>
        <div className="min-w-0 flex-1 space-y-1">
          <div className="text-[13px] font-medium leading-[18px] text-[var(--foreground)]">{title}</div>
          {children}
        </div>
      </div>
    </motion.article>
  );
}

export function AnswerCard({
  turn,
  desktop = false,
  latest = false,
  busy = false,
  activeCitationId = null,
  scrollContainerRef,
  onCite,
  onOpenSource,
  onRate,
  onAskRelated,
  onRetry,
}: Props) {
  const presets = useMotionPresets();
  const cardRef = useRef<HTMLElement>(null);
  const cardPeakRef = useRef(0);
  const [lockedCardMinHeight, setLockedCardMinHeight] = useState(0);
  const hasAnswerText = turn.answer.trim().length > 0;
  const [stepsExpanded, setStepsExpanded] = useState(false);
  const [hoveredCite, setHoveredCite] = useState<{
    source: Source;
    top: number;
    left: number;
  } | null>(null);

  // Tự thu gọn khung bước ngay khi những chữ đầu tiên xuất hiện (spec 09, M3 -> M4).
  useEffect(() => {
    if (hasAnswerText) setStepsExpanded(false);
  }, [hasAnswerText]);

  // Trong lúc loading/streaming, giữ chiều cao tối đa của cả khối trả lời không bao giờ tụt xuống.
  const activeTurn = turn.phase === "loading" || turn.phase === "streaming";
  useLayoutEffect(() => {
    if (!activeTurn) {
      cardPeakRef.current = 0;
      setLockedCardMinHeight(0);
      return;
    }
    const el = cardRef.current;
    if (el && el.offsetHeight > cardPeakRef.current) {
      cardPeakRef.current = el.offsetHeight;
      setLockedCardMinHeight(el.offsetHeight);
    }
  }, [activeTurn, turn.answer, turn.steps.length, stepsExpanded]);

  const audienceLabels = useMemo(() => buildAudienceLabels(turn.sources), [turn.sources]);

  const handleCiteHover = (cid: number | null, anchor?: HTMLElement) => {
    if (!desktop || cid === null || !anchor) {
      setHoveredCite(null);
      return;
    }
    const found = turn.sources.find((s) => s.citation_id === cid);
    const root = cardRef.current;
    if (!found || !root) {
      setHoveredCite(null);
      return;
    }
    const anchorRect = anchor.getBoundingClientRect();
    const rootRect = root.getBoundingClientRect();
    setHoveredCite({
      source: found,
      top: anchorRect.bottom - rootRect.top + 8,
      left: Math.max(0, Math.min(anchorRect.left - rootRect.left, Math.max(0, rootRect.width - 310))),
    });
  };

  const retryButton = latest ? (
    <div className="pt-2.5">
      <button
        className="inline-flex h-8 items-center gap-1.5 rounded-[var(--v2-radius)] border border-[var(--input)] bg-[var(--card)] px-3 text-[13px] font-medium text-[var(--foreground)] hover:bg-[var(--muted)]"
        type="button"
        onClick={onRetry}
      >
        <RefreshCw className="size-3.5" aria-hidden="true" />
        Thử lại
      </button>
    </div>
  ) : null;

  if (turn.phase === "error" && !hasAnswerText) {
    if (turn.error === "network") {
      return (
        <StatusCard tone="error" icon={<WifiOff className="size-[18px]" aria-hidden="true" />} title="Mất kết nối">
          <p>Không gửi được câu hỏi.</p>
          {retryButton}
        </StatusCard>
      );
    }
    if (turn.error === "server") {
      return (
        <StatusCard tone="error" icon={<ServerCrash className="size-[18px]" aria-hidden="true" />} title="Máy chủ đang gặp sự cố">
          <p>Không gửi được câu hỏi.</p>
          {retryButton}
        </StatusCard>
      );
    }
    return (
      <StatusCard tone="error" icon={<AlertCircle className="size-[18px]" aria-hidden="true" />} title="Chưa tạo được câu trả lời">
        <p>{turn.errorDetail || "Dịch vụ trả lời đang bận. Câu hỏi của bạn vẫn được lưu."}</p>
        {retryButton}
      </StatusCard>
    );
  }

  if (turn.phase === "done" && (turn.answerStatus === "out_of_scope" || turn.answerStatus === "injection")) {
    const isPersonal = /dữ liệu cá nhân|tra cứu điểm|công nợ|lịch thi cá nhân/i.test(turn.answer);
    return (
      <StatusCard
        tone="neutral"
        icon={isPersonal ? <Lock className="size-4" aria-hidden="true" /> : <Ban className="size-4" aria-hidden="true" />}
        title={isPersonal ? "Mình không tra cứu được dữ liệu cá nhân" : "Câu hỏi nằm ngoài phạm vi hỗ trợ"}
      >
        <div className="text-[13px] leading-[19px] text-[var(--muted-foreground)]">
          <PlainMarkdown text={turn.answer} turn={turn} onCite={onCite} />
        </div>
      </StatusCard>
    );
  }

  if (turn.phase === "done" && turn.answerStatus === "no_context") {
    const parsed = parseNoContextAnswer(turn.answer);
    return (
      <StatusCard
        tone="butter"
        icon={<Search className="size-4" aria-hidden="true" />}
        title="Chưa đủ căn cứ để trả lời"
      >
        <p className="text-[13px] leading-[19px] text-[var(--muted-foreground)]">{parsed.note}</p>
        {parsed.department ? (
          <div className="mt-2.5 flex items-center gap-3 rounded-[10px] bg-[var(--muted)] p-3">
            <Building2 className="size-4 shrink-0 text-[var(--muted-foreground)]" aria-hidden="true" />
            <div className="min-w-0 flex-1">
              <div className="text-[13px] font-medium leading-[18px] text-[var(--foreground)]">
                {parsed.department}
              </div>
              {parsed.contact ? (
                <div className="text-xs leading-4 text-[var(--muted-foreground)]">{parsed.contact}</div>
              ) : null}
            </div>
          </div>
        ) : null}
      </StatusCard>
    );
  }

  const showExpandedSteps = !hasAnswerText || stepsExpanded;
  const collapseLabel =
    turn.retrievedCount > 0 ? `Đã tìm ${turn.retrievedCount} đoạn` : turn.steps.length > 0 ? "Các bước xử lý" : "";
  const showDoneExtras = turn.phase === "done" && (turn.answerStatus === "answered" || !turn.answerStatus);
  const fastPostDone = (step: number) =>
    presets.reduced
      ? { initial: { opacity: 0 }, animate: { opacity: 1 }, transition: { duration: 0.08 } }
      : {
          initial: { opacity: 0, y: 4 },
          animate: { opacity: 1, y: 0 },
          transition: { duration: 0.14, delay: step * 0.04, ease: "easeOut" as const },
        };

  return (
    <article
      ref={cardRef}
      className="relative flex flex-col"
      style={activeTurn && lockedCardMinHeight > 0 ? { minHeight: `${lockedCardMinHeight}px` } : undefined}
    >
      {/* Đầu dòng Trợ lý PTIT + nút mở/thu gọn bước (M3 -> M4) */}
      <div className="mb-3 flex items-center justify-between gap-2">
        <div className="flex items-center gap-2">
          <span className="grid size-6 place-items-center rounded-[7px] bg-[var(--primary)] text-[11px] font-bold text-white">
            P
          </span>
          <span className="text-[13px] font-medium leading-[18px] text-[var(--foreground)]">Trợ lý PTIT</span>
        </div>
        {hasAnswerText && collapseLabel ? (
          <button
            type="button"
            aria-expanded={stepsExpanded}
            onClick={() => setStepsExpanded((open) => !open)}
            className="inline-flex items-center gap-1 rounded-[var(--v2-radius-sm)] px-2 py-1 text-[13px] font-medium text-[var(--muted-foreground)] transition-colors hover:bg-[var(--muted)] hover:text-[var(--foreground)]"
          >
            <span>{collapseLabel}</span>
            <ChevronDown
              className={cn("size-3.5 transition-transform", stepsExpanded && "rotate-180")}
              aria-hidden="true"
            />
          </button>
        ) : null}
      </div>

      {/* Khung bước xử lý: thu gọn mượt trong 180ms qua wrapper ngoài zero-padding để không tụt 38px */}
      <AnimatePresence initial={false}>
        {showExpandedSteps && (turn.steps.length > 0 || turn.phase === "loading") ? (
          <motion.div
            key="steps-panel"
            initial={presets.reduced ? { opacity: 0 } : { opacity: 0, height: 0 }}
            animate={presets.reduced ? { opacity: 1 } : { opacity: 1, height: "auto" }}
            exit={presets.reduced ? { opacity: 0 } : { opacity: 0, height: 0 }}
            transition={{ duration: presets.reduced ? 0.08 : 0.18, ease: "easeOut" }}
            aria-busy={turn.phase === "loading"}
            className="overflow-hidden"
          >
            <div className="mb-3 flex flex-col gap-2 rounded-[12px] border border-[var(--ui-border)] bg-[var(--card)] px-3.5 py-3">
              {turn.steps.length > 0 ? (
                turn.steps.map((item) => (
                  <motion.div
                    key={item.step}
                    initial={presets.reduced ? { opacity: 0 } : { opacity: 0, y: 6 }}
                    animate={presets.reduced ? { opacity: 1 } : { opacity: 1, y: 0 }}
                    transition={{ duration: presets.reduced ? 0.08 : 0.2 }}
                    className="flex items-start gap-2 text-[13px] leading-[19px]"
                  >
                    {item.status === "start" ? (
                      <Loader2
                        className="mt-0.5 size-4 shrink-0 animate-spin text-[var(--primary)]"
                        aria-hidden="true"
                      />
                    ) : (
                      <Check className="mt-0.5 size-4 shrink-0 text-[var(--ui-success)]" aria-hidden="true" />
                    )}
                    <span className={item.status === "start" ? "text-[var(--foreground)]" : "text-[var(--muted-foreground)]"}>
                      {item.label}{" "}
                      {item.emphasis ? (
                        <span className="font-medium text-[var(--foreground)]">{item.emphasis}</span>
                      ) : null}
                    </span>
                  </motion.div>
                ))
              ) : (
                <div className="flex items-center gap-2 text-[13px] text-[var(--muted-foreground)]">
                  <Loader2 className="size-4 shrink-0 animate-spin text-[var(--primary)]" aria-hidden="true" />
                  <span>Đang tìm trong văn bản…</span>
                </div>
              )}
            </div>
          </motion.div>
        ) : null}
      </AnimatePresence>

      {/* Nội dung câu trả lời mượt (N4) + giữ min-height 72px từ lúc skeleton tới khi chữ cao hơn */}
      {!hasAnswerText && turn.phase === "loading" ? (
        <div className="min-h-[72px] space-y-2.5 pt-1" aria-hidden="true">
          <Skeleton className="h-3.5 w-[92%]" />
          <Skeleton className="h-3.5 w-[78%]" />
          <Skeleton className="h-3.5 w-[55%]" />
        </div>
      ) : (
        <StreamingMarkdown
          text={turn.answer}
          sources={turn.sources}
          isStreaming={turn.phase === "streaming"}
          streamCached={turn.streamCached}
          activeCitationId={activeCitationId}
          onCitationClick={onCite}
          onCitationHover={desktop ? handleCiteHover : undefined}
          scrollContainerRef={scrollContainerRef}
          minHeight={turn.phase === "loading" || turn.phase === "streaming" ? 72 : undefined}
        />
      )}

      {/* Xem nhanh trích dẫn khi hover trên web W2 */}
      <AnimatePresence>
        {desktop && hoveredCite ? (
          <motion.div
            key={hoveredCite.source.citation_id}
            initial={presets.reduced ? { opacity: 0 } : { opacity: 0, scale: 0.96, y: 4 }}
            animate={presets.reduced ? { opacity: 1 } : { opacity: 1, scale: 1, y: 0 }}
            exit={presets.reduced ? { opacity: 0 } : { opacity: 0, scale: 0.96 }}
            transition={{ duration: presets.reduced ? 0.08 : 0.14 }}
            style={{ top: hoveredCite.top, left: hoveredCite.left }}
            role="tooltip"
            className="pointer-events-none absolute z-20 flex w-[300px] flex-col gap-1.5 rounded-[12px] border border-[var(--ui-border)] bg-[var(--popover)] p-3 shadow-[var(--v2-shadow-md)]"
          >
            <div className="flex items-center gap-2">
              <span className="inline-flex h-[18px] min-w-[18px] items-center justify-center rounded-[5px] border border-[var(--ui-border)] bg-[var(--muted)] px-[5px] text-[11px] font-semibold text-[var(--muted-foreground)]">
                {hoveredCite.source.citation_id}
              </span>
              <span className="truncate text-[13px] font-medium leading-[18px] text-[var(--foreground)]">
                {sourceTitle(hoveredCite.source)}
              </span>
            </div>
            {hoveredCite.source.locator || hoveredCite.source.section_path ? (
              <div className="text-xs leading-4 text-[var(--muted-foreground)]">
                {hoveredCite.source.locator || hoveredCite.source.section_path}
              </div>
            ) : null}
            {hoveredCite.source.excerpt ? (
              <p className="line-clamp-3 text-[13px] leading-[19px] text-[var(--foreground)]/85">
                {plainExcerpt(hoveredCite.source.excerpt)}
              </p>
            ) : null}
          </motion.div>
        ) : null}
      </AnimatePresence>

      {/* Lỗi sau khi đã stream một phần chữ: giữ phần đã hiện + thẻ gián đoạn + Thử lại */}
      {turn.phase === "error" && hasAnswerText ? (
        <div className="mt-3">
          <StatusCard tone="error" icon={<AlertCircle className="size-4" aria-hidden="true" />} title="Câu trả lời bị gián đoạn">
            <p>{turn.errorDetail || "Chưa nhận đủ nội dung từ hệ thống."}</p>
            {retryButton}
          </StatusCard>
        </div>
      ) : null}

      {/* Các phần phụ sau done: vào nhanh lần lượt 40ms (M4, W2) */}
      {showDoneExtras ? (
        <div className="mt-3 flex flex-col gap-3">
          {audienceLabels.length > 0 ? (
            <motion.div {...fastPostDone(0)} className="flex flex-wrap items-center gap-1.5">
              <span className="text-xs leading-4 text-[var(--subtle-foreground)]">Áp dụng cho</span>
              {audienceLabels.map((label) => (
                <Badge
                  key={label}
                  variant="outline"
                  className="h-[22px] border-[var(--ui-border)] bg-[var(--card)] px-2 text-xs font-medium text-[var(--foreground)]"
                >
                  {label}
                </Badge>
              ))}
            </motion.div>
          ) : null}

          {!desktop && latest && turn.sources.length > 0 ? (
            <motion.div {...fastPostDone(1)}>
              <SourceList
                items={turn.sources}
                onOpen={(source) => (onOpenSource ? onOpenSource(source) : onCite(source.citation_id))}
              />
            </motion.div>
          ) : null}

          <motion.div {...fastPostDone(2)} className="flex items-center justify-between gap-3">
            <span className="text-xs leading-4 text-[var(--subtle-foreground)]">
              Hãy đối chiếu văn bản gốc trước khi làm thủ tục.
            </span>
            {turn.messageId ? (
              <div className="flex shrink-0 items-center gap-0.5">
                <motion.button
                  whileTap={presets.reduced ? undefined : { scale: 0.96 }}
                  className={cn(
                    "grid size-8 place-items-center rounded-[var(--v2-radius)] transition-colors hover:bg-[var(--muted)]",
                    turn.rating === "helpful"
                      ? "bg-[var(--primary-soft)] text-[var(--primary)]"
                      : "text-[var(--muted-foreground)]"
                  )}
                  type="button"
                  aria-label="Hữu ích"
                  aria-pressed={turn.rating === "helpful"}
                  onClick={() => onRate("helpful")}
                >
                  <ThumbsUp className="size-4" aria-hidden="true" />
                </motion.button>
                <motion.button
                  whileTap={presets.reduced ? undefined : { scale: 0.96 }}
                  className={cn(
                    "grid size-8 place-items-center rounded-[var(--v2-radius)] transition-colors hover:bg-[var(--muted)]",
                    turn.rating === "not_helpful"
                      ? "bg-[var(--primary-soft)] text-[var(--primary)]"
                      : "text-[var(--muted-foreground)]"
                  )}
                  type="button"
                  aria-label="Không hữu ích"
                  aria-pressed={turn.rating === "not_helpful"}
                  onClick={() => onRate("not_helpful")}
                >
                  <ThumbsDown className="size-4" aria-hidden="true" />
                </motion.button>
              </div>
            ) : null}
          </motion.div>

          {latest && turn.related.length > 0 && onAskRelated ? (
            <motion.div {...fastPostDone(3)}>
              {desktop ? (
                <div className="flex flex-wrap gap-2">
                  {turn.related.map((question) => (
                    <motion.button
                      key={question}
                      type="button"
                      disabled={busy}
                      whileTap={presets.reduced || busy ? undefined : { scale: 0.98 }}
                      onClick={() => onAskRelated(question)}
                      className="inline-flex h-[34px] items-center gap-2 rounded-[var(--v2-radius)] border border-[var(--ui-border)] bg-[var(--card)] px-3 text-[13px] font-normal text-[var(--foreground)] transition-colors hover:bg-[var(--muted)] disabled:opacity-50"
                    >
                      <CornerDownRight className="size-3.5 shrink-0 text-[var(--subtle-foreground)]" aria-hidden="true" />
                      <span>{question}</span>
                    </motion.button>
                  ))}
                </div>
              ) : (
                <div>
                  <div className="mb-0.5 text-[11px] font-semibold uppercase leading-4 tracking-[0.06em] text-[var(--subtle-foreground)]">
                    Hỏi tiếp
                  </div>
                  {turn.related.map((question) => (
                    <button
                      key={question}
                      type="button"
                      disabled={busy}
                      onClick={() => onAskRelated(question)}
                      className="flex w-full items-center gap-2.5 border-t border-[var(--border-subtle)] py-2.5 text-left text-sm leading-5 text-[var(--foreground)] hover:text-[var(--primary)] disabled:opacity-50"
                    >
                      <CornerDownRight className="size-4 shrink-0 text-[var(--subtle-foreground)]" aria-hidden="true" />
                      <span className="flex-1">{question}</span>
                    </button>
                  ))}
                </div>
              )}
            </motion.div>
          ) : null}
        </div>
      ) : null}
    </article>
  );
}
