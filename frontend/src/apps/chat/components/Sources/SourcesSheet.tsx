import { useState } from "react";
import { X } from "@phosphor-icons/react";
import { Drawer } from "vaul";
import type { Source } from "@/api/types";
import { distinctDocumentCount } from "@/apps/chat/lib/sources";
import { SourceDetailCard } from "./SourceDetailCard";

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

          <div className="min-w-0 flex-1 space-y-2.5 overflow-y-auto px-4 pb-5">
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
