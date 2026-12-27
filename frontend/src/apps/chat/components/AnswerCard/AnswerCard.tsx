import { useEffect, useLayoutEffect, useMemo, useRef, useState, type MouseEvent, type RefObject } from "react";
import {
  ArrowsClockwise,
  Buildings,
  CaretDown,
  HardDrives,
  LockSimple,
  MagnifyingGlass,
  Prohibit,
  Stop,
  WarningCircle,
  WifiSlash,
} from "@phosphor-icons/react";
import { cn } from "@/lib/utils";
import { Skeleton } from "@/components/ui/skeleton";
import type { Rating, Source } from "@/api/types";
import { renderMarkdownHtml } from "@/lib/markdown";
import type { Turn } from "@/apps/chat/hooks/useChat";
import { buildAudienceLabels, parseNoContextAnswer } from "@/apps/chat/lib/answerHelpers";
import { StreamingMarkdown } from "@/apps/chat/components/StreamingMarkdown";
import { AnswerPostDone } from "./AnswerPostDone";
import { CitationHoverTooltip } from "./CitationHoverTooltip";
import { StatusCard } from "./StatusCard";
import { StepsPanel } from "./StepsPanel";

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

function PlainMarkdown({ text, turn, onCite }: { text: string; turn: Turn; onCite: (id: number) => void }) {
  const html = renderMarkdownHtml(text, turn.sources);
  const click = (event: MouseEvent<HTMLDivElement>) => {
    if (!(event.target instanceof Element)) return;
    const chip = event.target.closest<HTMLElement>("[data-citation-id]");
    if (chip) onCite(Number(chip.dataset.citationId));
  };
  return <div className="prose max-w-none" onClick={click} dangerouslySetInnerHTML={{ __html: html }} />;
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
  const cardRef = useRef<HTMLElement>(null);
  const cardPeakRef = useRef(0);
  const [lockedCardMinHeight, setLockedCardMinHeight] = useState(0);
  const hasAnswerText = turn.answer.trim().length > 0;
  const [revealing, setRevealing] = useState(
    () => turn.phase === "streaming" || (turn.phase === "done" && turn.streamCached)
  );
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

  const immediateReveal = turn.phase === "stopped" || turn.phase === "error";
  const effectiveRevealing = revealing && !immediateReveal && hasAnswerText;

  // Trong lúc loading/streaming/xả chữ, giữ chiều cao tối đa của cả khối trả lời không bao giờ tụt xuống.
  const activeTurn = turn.phase === "loading" || turn.phase === "streaming" || effectiveRevealing;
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

  const retryButtonWith = (label: string) =>
    latest ? (
      <div className="pt-2.5">
        <button
          className="inline-flex h-8 items-center gap-1.5 rounded-[var(--v2-radius)] border border-[var(--input)] bg-[var(--card)] px-3 text-[13px] font-medium text-[var(--foreground)] hover:bg-[var(--muted)]"
          type="button"
          onClick={onRetry}
        >
          <ArrowsClockwise className="size-3.5" aria-hidden="true" />
          {label}
        </button>
      </div>
    ) : null;
  const retryButton = retryButtonWith("Thử lại");

  if (turn.phase === "stopped" && !hasAnswerText) {
    return (
      <StatusCard tone="neutral" icon={<Stop className="size-4" weight="fill" aria-hidden="true" />} title="Đã dừng">
        <p className="text-[13px] leading-[19px] text-[var(--muted-foreground)]">
          Câu trả lời chưa hoàn tất nên không được lưu. Bạn có thể hỏi lại.
        </p>
        {retryButtonWith("Hỏi lại")}
      </StatusCard>
    );
  }

  if (turn.phase === "error" && !hasAnswerText) {
    if (turn.error === "network") {
      return (
        <StatusCard tone="error" icon={<WifiSlash className="size-[18px]" aria-hidden="true" />} title="Mất kết nối">
          <p>Không gửi được câu hỏi.</p>
          {retryButton}
        </StatusCard>
      );
    }
    if (turn.error === "server") {
      return (
        <StatusCard tone="error" icon={<HardDrives className="size-[18px]" aria-hidden="true" />} title="Máy chủ đang gặp sự cố">
          <p>Không gửi được câu hỏi.</p>
          {retryButton}
        </StatusCard>
      );
    }
    return (
      <StatusCard tone="error" icon={<WarningCircle className="size-[18px]" aria-hidden="true" />} title="Chưa tạo được câu trả lời">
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
        icon={isPersonal ? <LockSimple className="size-4" aria-hidden="true" /> : <Prohibit className="size-4" aria-hidden="true" />}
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
        icon={<MagnifyingGlass className="size-4" aria-hidden="true" />}
        title="Chưa đủ căn cứ để trả lời"
      >
        <p className="text-[13px] leading-[19px] text-[var(--muted-foreground)]">{parsed.note}</p>
        {parsed.department ? (
          <div className="mt-2.5 flex items-center gap-3 rounded-[10px] bg-[var(--muted)] p-3">
            <Buildings className="size-4 shrink-0 text-[var(--muted-foreground)]" aria-hidden="true" />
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
  const showDoneExtras =
    turn.phase === "done" && !effectiveRevealing && (turn.answerStatus === "answered" || !turn.answerStatus);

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
            <CaretDown
              className={cn("size-3.5 transition-transform", stepsExpanded && "rotate-180")}
              aria-hidden="true"
            />
          </button>
        ) : null}
      </div>

      {/* Khung bước xử lý: thu gọn mượt trong 180ms qua wrapper ngoài zero-padding để không tụt 38px */}
      <StepsPanel show={showExpandedSteps} phase={turn.phase} steps={turn.steps} />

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
          immediate={immediateReveal}
          activeCitationId={activeCitationId}
          onCitationClick={onCite}
          onCitationHover={desktop ? handleCiteHover : undefined}
          onRevealingChange={setRevealing}
          scrollContainerRef={scrollContainerRef}
          minHeight={activeTurn ? 72 : undefined}
        />
      )}

      {/* Xem nhanh trích dẫn khi hover trên web W2 */}
      <CitationHoverTooltip hovered={desktop ? hoveredCite : null} />

      {/* Lỗi sau khi đã stream một phần chữ: giữ phần đã hiện + thẻ gián đoạn + Thử lại */}
      {turn.phase === "error" && hasAnswerText ? (
        <div className="mt-3">
          <StatusCard tone="error" icon={<WarningCircle className="size-4" aria-hidden="true" />} title="Câu trả lời bị gián đoạn">
            <p>{turn.errorDetail || "Chưa nhận đủ nội dung từ hệ thống."}</p>
            {retryButton}
          </StatusCard>
        </div>
      ) : null}

      {/* Dừng khi đã có chữ: giữ phần đã hiện, không nguồn, không đánh giá */}
      {turn.phase === "stopped" ? (
        <div className="mt-3 text-xs leading-4 text-[var(--subtle-foreground)]">
          <p>Đã dừng. Phần trả lời này chưa được kiểm tra nguồn nên không được lưu vào lịch sử.</p>
          {retryButtonWith("Hỏi lại")}
        </div>
      ) : null}

      {/* Các phần phụ sau done: vào nhanh lần lượt 40ms (M4, W2) */}
      {showDoneExtras ? (
        <AnswerPostDone
          turn={turn}
          audienceLabels={audienceLabels}
          desktop={desktop}
          latest={latest}
          busy={busy}
          onCite={onCite}
          onOpenSource={onOpenSource}
          onRate={onRate}
          onAskRelated={onAskRelated}
        />
      ) : null}
    </article>
  );
}
