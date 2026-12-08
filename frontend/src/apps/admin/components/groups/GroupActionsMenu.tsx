import { MoreHorizontal, Pencil, Trash2 } from "lucide-react";
import { cn } from "@/lib/utils";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";

/** Nút `⋯` mở menu Sửa/Xóa nhóm; dùng trên thẻ nhóm và ở đầu trang nhóm. */
export function GroupActionsMenu({
  groupName,
  onEdit,
  onDelete,
  className,
}: {
  groupName: string;
  onEdit: () => void;
  onDelete: () => void;
  className?: string;
}) {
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
        <DropdownMenuSeparator />
        <DropdownMenuItem variant="destructive" onSelect={onDelete}>
          <Trash2 className="size-4" aria-hidden="true" />
          Xóa nhóm…
        </DropdownMenuItem>
      </DropdownMenuContent>
    </DropdownMenu>
  );
}
