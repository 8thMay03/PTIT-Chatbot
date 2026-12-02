import { useState, type FormEvent, type KeyboardEvent } from "react";
import { ArrowUp } from "lucide-react";
import { motion } from "motion/react";
import { useMotionPresets } from "@/components/common";
import { cn } from "@/lib/utils";

/** Ô nhập câu hỏi; Enter gửi, Shift + Enter xuống dòng, khóa khi đang trả lời. */
export function Composer({
  busy,
  placeholder,
  onSend,
  elevated = false,
  footerText,
}: {
  busy: boolean;
  placeholder: string;
  onSend: (text: string) => void;
  elevated?: boolean;
  footerText?: string;
}) {
  const [text, setText] = useState("");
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
          "flex items-end gap-2 rounded-[16px] border border-[var(--input)] bg-[var(--card)] p-1.5 pl-4 transition-colors focus-within:border-[var(--primary)]",
          elevated ? "p-2 pl-[18px] shadow-[var(--v2-shadow-md)]" : "shadow-[var(--v2-shadow-xs)]"
        )}
      >
        <textarea
          id="q"
          rows={1}
          value={text}
          onChange={(e) => setText(e.target.value)}
          onKeyDown={handleKeyDown}
          placeholder={busy ? "Đang trả lời…" : placeholder}
          disabled={busy}
          autoComplete="off"
          className={cn(
            "max-h-32 min-h-[24px] flex-1 resize-none border-0 bg-transparent text-[var(--foreground)] placeholder:text-[var(--subtle-foreground)] focus:outline-none disabled:cursor-not-allowed",
            elevated ? "py-2.5 text-[16px] leading-6" : "py-2 text-[15px] leading-[22px]"
          )}
        />
        <motion.button
          type="submit"
          aria-label="Gửi"
          disabled={!canSend}
          whileTap={presets.reduced || !canSend ? undefined : { scale: 0.94 }}
          className={cn(
            "grid shrink-0 place-items-center rounded-[10px] transition-colors",
            elevated ? "size-10" : "size-9",
            canSend
              ? "cursor-pointer bg-[var(--primary)] text-white hover:bg-[var(--primary-hover)]"
              : "cursor-not-allowed bg-[var(--muted)] text-[var(--subtle-foreground)]"
          )}
        >
          <ArrowUp className="size-[18px]" strokeWidth={2.2} aria-hidden="true" />
        </motion.button>
      </div>
      {footerText ? (
        <p className="mt-2 text-center text-xs leading-4 text-[var(--subtle-foreground)]">{footerText}</p>
      ) : null}
    </form>
  );
}
