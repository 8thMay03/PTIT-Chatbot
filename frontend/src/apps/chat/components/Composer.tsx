import { useState, type FormEvent, type KeyboardEvent } from "react";
import { ArrowUp, Stop } from "@phosphor-icons/react";
import { motion } from "motion/react";
import { useMotionPresets } from "@/components/common";
import { cn } from "@/lib/utils";

/**
 * Ô nhập câu hỏi; Enter gửi, Shift + Enter xuống dòng. Khi đang trả lời, có `onStop` thì nút Gửi
 * thành nút Dừng (Esc cũng dừng), không có thì khóa ô nhập.
 */
export function Composer({
  busy,
  placeholder,
  onSend,
  onStop,
  initialText = "",
  elevated = false,
  footerText,
}: {
  busy: boolean;
  placeholder: string;
  onSend: (text: string) => void;
  onStop?: () => void;
  initialText?: string;
  elevated?: boolean;
  footerText?: string;
}) {
  const [text, setText] = useState(initialText);
  const presets = useMotionPresets();
  const canSend = !busy && Boolean(text.trim());

  const submitText = () => {
    if (!canSend) return;
    onSend(text);
    setText("");
  };

  const submit = (event: FormEvent) => {
    event.preventDefault();
    submitText();
  };

  const handleKeyDown = (event: KeyboardEvent<HTMLTextAreaElement>) => {
    if (event.nativeEvent.isComposing || event.keyCode === 229) return;
    if (event.key === "Escape" && busy && onStop) {
      event.preventDefault();
      onStop();
      return;
    }
    if (event.key === "Enter" && !event.shiftKey) {
      event.preventDefault();
      submitText();
    }
  };

  return (
    <form onSubmit={submit} className="w-full">
      <label htmlFor="q" className="sr-only">
        Câu hỏi
      </label>
      <div
        className={cn(
          "flex items-end gap-2 rounded-[30px] bg-[var(--card)] p-1.5 pl-4 transition-shadow focus-within:ring-2 focus-within:ring-[var(--composer-focus-ring)]",
          elevated
            ? "p-2 pl-[18px] shadow-[var(--composer-shadow-elevated)]"
            : "shadow-[var(--composer-shadow)]"
        )}
      >
        <textarea
          id="q"
          rows={1}
          value={text}
          onChange={(e) => setText(e.target.value)}
          onKeyDown={handleKeyDown}
          placeholder={busy ? "Đang trả lời…" : placeholder}
          disabled={busy && !onStop}
          readOnly={busy}
          autoComplete="off"
          className={cn(
            "max-h-32 min-h-[24px] flex-1 resize-none border-0 bg-transparent text-[var(--foreground)] placeholder:text-[var(--subtle-foreground)] focus:outline-none disabled:cursor-not-allowed",
            elevated ? "py-2.5 text-[16px] leading-6" : "py-2 text-[16px] leading-6 lg:text-[15px] lg:leading-[22px]"
          )}
        />
        {busy && onStop ? (
          <motion.button
            type="button"
            aria-label="Dừng"
            title="Dừng (Esc)"
            onClick={onStop}
            whileTap={presets.reduced ? undefined : { scale: 0.94 }}
            className={cn(
              "grid shrink-0 cursor-pointer place-items-center rounded-full bg-[var(--primary)] text-white transition-colors hover:bg-[var(--primary-hover)]",
              elevated ? "size-10" : "size-9"
            )}
          >
            <Stop className="size-[14px]" weight="fill" aria-hidden="true" />
          </motion.button>
        ) : (
          <motion.button
            type="submit"
            aria-label="Gửi"
            disabled={!canSend}
            whileTap={presets.reduced || !canSend ? undefined : { scale: 0.94 }}
            className={cn(
              "grid shrink-0 place-items-center rounded-full transition-colors",
              elevated ? "size-10" : "size-9",
              canSend
                ? "cursor-pointer bg-[var(--primary)] text-white hover:bg-[var(--primary-hover)]"
                : "cursor-not-allowed bg-[var(--muted)] text-[var(--subtle-foreground)]"
            )}
          >
            <ArrowUp className="size-[18px]" weight="bold" aria-hidden="true" />
          </motion.button>
        )}
      </div>
      {footerText ? (
        <p className="mt-2 text-center text-xs leading-4 text-[var(--subtle-foreground)]">{footerText}</p>
      ) : null}
    </form>
  );
}
