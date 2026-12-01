import type { ComponentProps } from "react";
import { Sheet, SheetContent, SheetTitle } from "@/components/ui/sheet";
import { HistoryPanel } from "@/apps/chat/components/HistoryPanel";

type PanelProps = Omit<ComponentProps<typeof HistoryPanel>, "variant">;

interface Props {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  panel: PanelProps;
}

/** Lịch sử hội thoại trên điện thoại: ngăn kéo trượt từ trái. */
export function HistoryDrawer({ open, onOpenChange, panel }: Props) {
  return (
    <Sheet open={open} onOpenChange={onOpenChange}>
      <SheetContent
        side="left"
        showCloseButton={false}
        className="w-[280px] border-r border-[var(--ui-border)] bg-[var(--secondary)] p-0"
      >
        <SheetTitle className="sr-only">Lịch sử hội thoại</SheetTitle>
        <HistoryPanel {...panel} variant="drawer" />
      </SheetContent>
    </Sheet>
  );
}
