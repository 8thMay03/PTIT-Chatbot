import { useState } from "react";
import { ArrowElbowDownRight, Check, Copy, ThumbsDown, ThumbsUp } from "@phosphor-icons/react";
import { motion } from "motion/react";
import { cn } from "@/lib/utils";
import { notify } from "@/lib/notify";
import { copyText } from "@/apps/chat/lib/clipboard";
import { useMotionPresets } from "@/components/common";
import { Badge } from "@/components/ui/badge";
import { Skeleton } from "@/components/ui/skeleton";
import type { Rating, Source } from "@/api/types";
import type { Turn } from "@/apps/chat/hooks/useChat";
import { SourceList } from "@/apps/chat/components/Sources";
import { hasAdvisory } from "@/apps/chat/lib/answerHelpers";

export function AnswerPostDone({
  turn,
  audienceLabels,
  desktop,
  latest,
  busy,
  onCite,
  onOpenSource,
  onRate,
  onAskRelated,
}: {
  turn: Turn;
  audienceLabels: string[];
  desktop: boolean;
  latest: boolean;
  busy: boolean;
  onCite: (citationId: number) => void;
  onOpenSource?: (source: Source) => void;
  onRate: (rating: Rating) => void;
  onAskRelated?: (question: string) => void;
}) {
  const presets = useMotionPresets();
  const [copied, setCopied] = useState(false);
  const advisoryAlreadyShown = hasAdvisory(turn.answer);
  const copy = async () => {
    if (await copyText(turn.answer)) {
      setCopied(true);
      window.setTimeout(() => setCopied(false), 2000);
    } else {
      notify.error("Không sao chép được");
    }
  };
  const fastPostDone = (step: number) =>
    presets.reduced
      ? { initial: { opacity: 0 }, animate: { opacity: 1 }, transition: { duration: 0.08 } }
      : {
          initial: { opacity: 0, y: 4 },
          animate: { opacity: 1, y: 0 },
          transition: { duration: 0.14, delay: step * 0.04, ease: "easeOut" as const },
        };

  return (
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
        {/* QT5: câu trả lời đã có khuyến cáo thì không in thêm dòng tĩnh (tránh lặp hai lần). */}
        {advisoryAlreadyShown ? null : (
          <span className="text-xs leading-4 text-[var(--subtle-foreground)]">
            Hãy đối chiếu văn bản gốc trước khi làm thủ tục.
          </span>
        )}
        {turn.messageId || turn.answer.trim() ? (
          <div className="flex shrink-0 items-center gap-0.5">
            {turn.answer.trim() ? (
              <button
                className="grid size-8 place-items-center rounded-[var(--v2-radius)] text-[var(--muted-foreground)] transition-colors hover:bg-[var(--muted)]"
                type="button"
                aria-label="Sao chép câu trả lời"
                onClick={copy}
              >
                {copied ? <Check className="size-4" aria-hidden="true" /> : <Copy className="size-4" aria-hidden="true" />}
              </button>
            ) : null}
            {turn.messageId ? (
              <>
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
              <ThumbsUp className="size-4" weight={turn.rating === "helpful" ? "fill" : "regular"} aria-hidden="true" />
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
              <ThumbsDown className="size-4" weight={turn.rating === "not_helpful" ? "fill" : "regular"} aria-hidden="true" />
            </motion.button>
              </>
            ) : null}
          </div>
        ) : null}
      </motion.div>

      {latest && turn.relatedPending && turn.related.length === 0 && onAskRelated ? (
        <div role="status" aria-live="polite" className="flex flex-col gap-2">
          <span className="text-[11px] font-semibold uppercase leading-4 tracking-[0.06em] text-[var(--subtle-foreground)]">
            Đang chuẩn bị câu hỏi gợi ý…
          </span>
          <div className={cn("flex gap-2", desktop ? "flex-wrap" : "flex-col")}>
            {[0, 1, 2].map((index) => (
              <Skeleton
                key={index}
                className={cn("h-[34px] rounded-[var(--v2-radius)]", desktop ? ["w-[220px]", "w-[180px]", "w-[240px]"][index] : "w-full")}
              />
            ))}
          </div>
        </div>
      ) : null}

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
                  <ArrowElbowDownRight className="size-3.5 shrink-0 text-[var(--subtle-foreground)]" aria-hidden="true" />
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
                  <ArrowElbowDownRight className="size-4 shrink-0 text-[var(--subtle-foreground)]" aria-hidden="true" />
                  <span className="flex-1">{question}</span>
                </button>
              ))}
            </div>
          )}
        </motion.div>
      ) : null}
    </div>
  );
}
