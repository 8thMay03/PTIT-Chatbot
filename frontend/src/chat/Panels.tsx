import { useState, type FormEvent, type KeyboardEvent } from "react";
import { ArrowUp, History, LogOut, MoreHorizontal, Pencil, SquarePen, Trash2 } from "lucide-react";
import { AnimatePresence, motion } from "motion/react";
import { cn } from "cn";
import { useMotionPresets } from "@/components/app";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";
import { Input } from "@/components/ui/input";
import { Separator } from "@/components/ui/separator";
import type { ConversationItem, StudentProfile } from "../api/types";
import { cohortLine, initial, isLastWeek, isToday } from "./format";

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

function ConversationRow({
  item,
  active,
  reduced,
  onOpen,
  onRename,
  onDelete,
}: {
  item: ConversationItem;
  active: boolean;
  reduced: boolean;
  onOpen: () => void;
  onRename: (title: string) => void;
  onDelete: () => void;
}) {
  const [editing, setEditing] = useState(false);
  const [draft, setDraft] = useState(item.title ?? "");

  const save = (event: FormEvent) => {
    event.preventDefault();
    const title = draft.trim();
    if (title && title !== item.title) onRename(title);
    setEditing(false);
  };

  return (
    <motion.div
      layout={!reduced}
      initial={reduced ? { opacity: 0 } : { opacity: 0, height: 0 }}
      animate={reduced ? { opacity: 1 } : { opacity: 1, height: "auto" }}
      exit={reduced ? { opacity: 0 } : { opacity: 0, height: 0 }}
      transition={{ duration: reduced ? 0.08 : 0.18 }}
      className={cn(
        "group relative flex items-center gap-1 rounded-[var(--v2-radius-sm)] px-2.5 py-[7px] transition-colors",
        active ? "bg-[#ecebe7] font-medium text-[var(--foreground)]" : "text-[#3d3a36] hover:bg-black/5"
      )}
    >
      {editing ? (
        <form onSubmit={save} className="flex-1">
          <label className="sr-only" htmlFor={`rename-${item.id}`}>
            Tên hội thoại
          </label>
          <Input
            id={`rename-${item.id}`}
            value={draft}
            autoFocus
            onChange={(e) => setDraft(e.target.value)}
            onBlur={save}
            maxLength={200}
            className="h-7 rounded-[var(--v2-radius-sm)] border-[var(--input)] bg-[var(--card)] px-2 text-[13px]"
          />
        </form>
      ) : (
        <button
          type="button"
          onClick={onOpen}
          className="min-w-0 flex-1 truncate text-left text-[13px] leading-5 focus-visible:outline-none"
        >
          {item.title || "Hội thoại mới"}
        </button>
      )}

      {!editing ? (
        <DropdownMenu>
          <DropdownMenuTrigger asChild>
            <button
              type="button"
              aria-label="Thao tác"
              className="grid size-6 shrink-0 place-items-center rounded-[var(--v2-radius-sm)] text-[var(--muted-foreground)] opacity-0 transition-opacity hover:bg-black/10 group-focus-within:opacity-100 group-hover:opacity-100 data-[state=open]:opacity-100 lg:opacity-0 max-lg:opacity-100"
            >
              <MoreHorizontal className="size-3.5" aria-hidden="true" />
            </button>
          </DropdownMenuTrigger>
          <DropdownMenuContent align="end" className="w-36">
            <DropdownMenuItem
              onClick={() => {
                setDraft(item.title ?? "");
                setEditing(true);
              }}
            >
              <Pencil className="size-3.5" aria-hidden="true" />
              Đổi tên
            </DropdownMenuItem>
            <DropdownMenuItem
              variant="destructive"
              onClick={onDelete}
            >
              <Trash2 className="size-3.5" aria-hidden="true" />
              Xóa
            </DropdownMenuItem>
          </DropdownMenuContent>
        </DropdownMenu>
      ) : null}
    </motion.div>
  );
}

interface HistoryProps {
  user: StudentProfile;
  items: ConversationItem[];
  activeId: string | null;
  variant: "drawer" | "side";
  onNew: () => void;
  onOpen: (id: string) => void;
  onRename: (id: string, title: string) => void;
  onDelete: (id: string) => void;
  onLogout: () => void;
}

/** Lịch sử hội thoại (CN05): cột trái 260px trên web (W1b/W2) và ngăn kéo trái trên điện thoại. */
export function HistoryPanel({ user, items, activeId, variant, onNew, onOpen, onRename, onDelete, onLogout }: HistoryProps) {
  const presets = useMotionPresets();
  const today = items.filter((item) => isToday(item.updated_at || item.created_at));
  const lastWeek = items.filter((item) => isLastWeek(item.updated_at || item.created_at));
  const older = items.filter((item) => {
    const stamp = item.updated_at || item.created_at;
    return !isToday(stamp) && !isLastWeek(stamp);
  });

  const renderGroup = (label: string, list: ConversationItem[]) => {
    if (!list.length) return null;
    return (
      <div className="mb-2 flex flex-col gap-0.5">
        <div className="px-2.5 pb-1 pt-2 text-[11px] font-semibold uppercase leading-4 tracking-[0.06em] text-[var(--subtle-foreground)]">
          {label}
        </div>
        <AnimatePresence initial={false}>
          {list.map((item) => (
            <ConversationRow
              key={item.id}
              item={item}
              active={item.id === activeId}
              reduced={presets.reduced}
              onOpen={() => onOpen(item.id)}
              onRename={(title) => onRename(item.id, title)}
              onDelete={() => onDelete(item.id)}
            />
          ))}
        </AnimatePresence>
      </div>
    );
  };

  return (
    <aside
      className={cn(
        "flex h-full flex-col bg-[var(--secondary)] p-3 text-[var(--foreground)]",
        variant === "side" && "w-[260px] flex-none border-r border-[var(--ui-border)]"
      )}
      aria-label="Lịch sử hội thoại"
    >
      <div className="flex items-center justify-between px-1 pb-3 pt-1">
        <div className="flex items-center gap-2">
          <span className="grid size-[26px] place-items-center rounded-[7px] bg-[var(--primary)] text-xs font-bold text-white">
            P
          </span>
          <span className="text-[15px] font-semibold leading-5 tracking-[-0.01em]">Trợ lý PTIT</span>
        </div>
        <button
          type="button"
          aria-label="Hội thoại mới"
          onClick={onNew}
          className="grid size-8 place-items-center rounded-[var(--v2-radius)] text-[var(--muted-foreground)] transition-colors hover:bg-black/5 hover:text-[var(--foreground)]"
        >
          <SquarePen className="size-4" aria-hidden="true" />
        </button>
      </div>

      <div className="flex-1 overflow-y-auto">
        {renderGroup("Hôm nay", today)}
        {renderGroup("7 ngày trước", lastWeek)}
        {renderGroup("Trước đó", older)}
      </div>

      <Separator className="bg-[var(--ui-border)]" />
      <div className="flex items-center gap-2.5 px-1 pb-1 pt-3">
        <span className="grid size-8 shrink-0 place-items-center rounded-full bg-[var(--ui-border)] text-[13px] font-semibold text-[var(--foreground)]">
          {initial(user)}
        </span>
        <div className="min-w-0 flex-1">
          <div className="truncate text-[13px] font-medium leading-[18px]">{user.full_name}</div>
          <div className="truncate text-xs leading-4 text-[var(--muted-foreground)]">
            {[user.student_code, cohortLine(user)].filter(Boolean).join(" · ")}
          </div>
        </div>
        <button
          className="grid size-8 shrink-0 place-items-center rounded-[var(--v2-radius)] text-[var(--muted-foreground)] transition-colors hover:bg-black/5 hover:text-[var(--foreground)]"
          type="button"
          aria-label="Đăng xuất"
          onClick={onLogout}
        >
          <LogOut className="size-4" aria-hidden="true" />
        </button>
      </div>
    </aside>
  );
}

export function HistoryButton({ onClick, label = "Lịch sử hội thoại" }: { onClick: () => void; label?: string }) {
  return (
    <button
      className="grid size-10 shrink-0 place-items-center rounded-[var(--v2-radius)] text-[var(--foreground)] hover:bg-[var(--muted)]"
      type="button"
      aria-label={label}
      onClick={onClick}
    >
      <History className="size-5" aria-hidden="true" />
    </button>
  );
}
