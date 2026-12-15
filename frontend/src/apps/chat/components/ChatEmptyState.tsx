import { motion } from "motion/react";
import { useMotionPresets } from "@/components/common";
import type { StudentProfile, SuggestedQuestion } from "@/api/types";
import { firstName } from "@/apps/chat/lib/format";
import { Composer } from "@/apps/chat/components/Composer";
import { SuggestedBento } from "@/apps/chat/components/SuggestedBento";

export function ChatEmptyState({
  desktop,
  user,
  popular,
  busy,
  initialText,
  onAsk,
  onStop,
  onPickPopular,
}: {
  desktop: boolean;
  user: StudentProfile;
  popular: SuggestedQuestion[];
  busy: boolean;
  initialText?: string;
  onAsk: (question: string) => void;
  onStop?: () => void;
  onPickPopular: (item: SuggestedQuestion) => void;
}) {
  const presets = useMotionPresets();

  if (desktop) {
    return (
      <div className="flex flex-1 flex-col items-center justify-center overflow-y-auto p-10">
        <div className="flex w-full max-w-[760px] flex-col gap-7">
          <motion.div {...presets.riseSm} className="flex flex-col gap-2 text-center">
            <h1 className="text-[30px] font-semibold leading-[38px] tracking-[-0.025em]">
              Chào {firstName(user)}, bạn cần tra cứu gì?
            </h1>
            <p className="text-[15px] leading-[22px] text-[var(--muted-foreground)]">
              Hỏi về quy chế, học vụ, học phí, lịch thi và đời sống sinh viên. Mỗi câu trả lời đều có nguồn văn bản.
            </p>
          </motion.div>

          <motion.div
            {...presets.riseSm}
            transition={
              presets.reduced
                ? presets.riseSm.transition
                : { ...presets.riseSm.transition, delay: 0.06 }
            }
          >
            <Composer
              elevated
              busy={busy}
              placeholder="Nhập câu hỏi..."
              initialText={initialText}
              onSend={onAsk}
              onStop={onStop}
            />
          </motion.div>

          {popular.length ? (
            <div className="flex flex-col gap-2.5">
              <div className="px-0.5 text-[11px] font-semibold uppercase leading-4 tracking-[0.06em] text-[var(--subtle-foreground)]">
                Câu hỏi phổ biến
              </div>
              <SuggestedBento items={popular} onPick={onPickPopular} disabled={busy} />
            </div>
          ) : null}

          <p className="text-center text-xs leading-4 text-[var(--subtle-foreground)]">
            Trả lời dựa trên văn bản của Học viện. Hãy đối chiếu văn bản gốc trước khi làm thủ tục.
          </p>
        </div>
      </div>
    );
  }

  return (
    <main id="noi-dung-chinh" tabIndex={-1} className="flex flex-1 flex-col gap-5 overflow-y-auto px-4 pb-4 pt-6 outline-none">
      <motion.div {...presets.riseSm} className="flex flex-col gap-1.5 px-1">
        <h1 className="text-[22px] font-semibold leading-7 tracking-[-0.02em]">
          Chào {firstName(user)},
        </h1>
        <p className="text-sm leading-[21px] text-[var(--muted-foreground)]">
          Bạn cần tra cứu quy định nào? Chọn một câu hỏi phổ biến hoặc tự hỏi bên dưới.
        </p>
      </motion.div>
      {popular.length ? (
        <div className="flex flex-col gap-2">
          <div className="px-1 text-[11px] font-semibold uppercase leading-4 tracking-[0.06em] text-[var(--subtle-foreground)]">
            Câu hỏi phổ biến
          </div>
          <SuggestedBento items={popular} onPick={onPickPopular} disabled={busy} />
        </div>
      ) : null}
    </main>
  );
}
