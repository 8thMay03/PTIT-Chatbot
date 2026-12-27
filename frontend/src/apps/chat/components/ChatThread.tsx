import type { RefObject } from "react";
import { motion } from "motion/react";
import { useMotionPresets } from "@/components/common";
import type { Rating, Source } from "@/api/types";
import type { Turn } from "@/apps/chat/hooks/useChat";
import { AnswerCard } from "@/apps/chat/components/AnswerCard";

interface Props {
  turns: Turn[];
  desktop: boolean;
  busy: boolean;
  activeCitation: { key: string; citation: number } | null;
  scrollContainerRef: RefObject<HTMLDivElement>;
  endRef: RefObject<HTMLDivElement>;
  onCite: (turn: Turn, citation: number) => void;
  onOpenSource: (source: Source) => void;
  onRate: (turn: Turn, rating: Rating) => void;
  onAskRelated: (question: string) => void;
  onRetry: (turnKey: string) => void;
}

/** Các lượt hỏi - đáp của hội thoại: bong bóng câu hỏi + thẻ trả lời. */
export function ChatThread({
  turns,
  desktop,
  busy,
  activeCitation,
  scrollContainerRef,
  endRef,
  onCite,
  onOpenSource,
  onRate,
  onAskRelated,
  onRetry,
}: Props) {
  const presets = useMotionPresets();
  return (
    <div className="mx-auto flex w-full max-w-[680px] flex-col gap-5">
      {turns.map((turn, index) => {
        const latest = index === turns.length - 1;
        return (
          <div key={turn.key} className="flex flex-col gap-4">
            <motion.div
              layoutId={presets.reduced ? undefined : turn.layoutId}
              initial={turn.layoutId || presets.reduced ? undefined : presets.riseSm.initial}
              animate={presets.reduced ? undefined : presets.riseSm.animate}
              transition={turn.layoutId ? presets.spring : presets.riseSm.transition}
              className="max-w-[82%] self-end rounded-[18px] rounded-br-[6px] bg-[var(--muted)] px-4 py-2.5 text-[15px] leading-[22px] text-[var(--foreground)]"
            >
              {turn.question}
            </motion.div>
            <AnswerCard
              turn={turn}
              desktop={desktop}
              latest={latest}
              busy={busy}
              activeCitationId={activeCitation?.key === turn.key ? activeCitation.citation : null}
              scrollContainerRef={latest ? scrollContainerRef : undefined}
              onCite={(citation) => onCite(turn, citation)}
              onOpenSource={onOpenSource}
              onRate={(rating) => onRate(turn, rating)}
              onAskRelated={onAskRelated}
              onRetry={() => onRetry(turn.key)}
            />
          </div>
        );
      })}
      <div ref={endRef} />
    </div>
  );
}
