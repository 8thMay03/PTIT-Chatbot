import { useState, type FormEvent } from "react";
import { DotsThree, PencilSimple, Trash } from "@phosphor-icons/react";
import { motion } from "motion/react";
import type { ConversationItem } from "@/api/types";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";
import { Input } from "@/components/ui/input";
import { cn } from "@/lib/utils";

export function ConversationRow({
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
            className="h-8 rounded-[var(--v2-radius-sm)] border-[var(--input)] bg-[var(--card)] px-2 text-base lg:h-7 lg:text-[13px]"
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
              <DotsThree className="size-3.5" weight="bold" aria-hidden="true" />
            </button>
          </DropdownMenuTrigger>
          <DropdownMenuContent align="end" className="w-36">
            <DropdownMenuItem
              onClick={() => {
                setDraft(item.title ?? "");
                setEditing(true);
              }}
            >
              <PencilSimple className="size-3.5" aria-hidden="true" />
              Đổi tên
            </DropdownMenuItem>
            <DropdownMenuItem variant="destructive" onClick={onDelete}>
              <Trash className="size-3.5" aria-hidden="true" />
              Xóa
            </DropdownMenuItem>
          </DropdownMenuContent>
        </DropdownMenu>
      ) : null}
    </motion.div>
  );
}
