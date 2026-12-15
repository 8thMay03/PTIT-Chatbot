import { MoreHorizontal, Pencil, Power, PowerOff, Trash2 } from "lucide-react";
import { cn } from "@/lib/utils";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";

/** Nút `⋯` mở menu Sửa/Bật-tắt/Xóa nhóm; dùng trên thẻ nhóm và ở đầu trang nhóm. */
export function GroupActionsMenu({
  groupName,
  enabled,
  isDefault,
  onEdit,
  onToggle,
  onDelete,
  className,
}: {
  groupName: string;
  enabled: boolean;
  isDefault: boolean;
  onEdit: () => void;
  onToggle: () => void;
  onDelete: () => void;
  className?: string;
}) {
  // Nhóm mặc định luôn bật: không tắt được, nhưng nhóm mặc định cũ đang tắt vẫn bật lại được.
  const toggleLocked = isDefault && enabled;
  return (
    <DropdownMenu modal={false}>
      <DropdownMenuTrigger asChild>
        <button
          type="button"
          aria-label={`Thao tác nhóm ${groupName}`}
          title="Thao tác nhóm"
          className={cn(
            "grid size-8 place-items-center rounded-[var(--v2-radius)] text-[var(--muted-foreground)] transition-colors hover:bg-[var(--muted)] hover:text-[var(--foreground)] focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[var(--ui-ring)] data-[state=open]:bg-[var(--muted)] data-[state=open]:text-[var(--foreground)]",
            className
          )}
        >
          <MoreHorizontal className="size-4" aria-hidden="true" />
        </button>
      </DropdownMenuTrigger>
      <DropdownMenuContent align="end" className="min-w-[10rem]">
        <DropdownMenuItem onSelect={onEdit}>
          <Pencil className="size-4" aria-hidden="true" />
          Sửa nhóm…
        </DropdownMenuItem>
        <DropdownMenuItem
          disabled={toggleLocked}
          title={toggleLocked ? "Nhóm mặc định luôn bật." : undefined}
          onSelect={onToggle}
        >
          {enabled ? (
            <PowerOff className="size-4" aria-hidden="true" />
          ) : (
            <Power className="size-4" aria-hidden="true" />
          )}
          {enabled ? "Tắt nhóm" : "Bật nhóm"}
        </DropdownMenuItem>
        <DropdownMenuSeparator />
        <DropdownMenuItem variant="destructive" onSelect={onDelete}>
          <Trash2 className="size-4" aria-hidden="true" />
          Xóa nhóm…
        </DropdownMenuItem>
      </DropdownMenuContent>
    </DropdownMenu>
  );
}
