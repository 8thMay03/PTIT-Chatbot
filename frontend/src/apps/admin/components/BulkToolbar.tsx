import { Download, Eraser, FileScan, RefreshCw, Trash2 } from "lucide-react";
import { motion } from "motion/react";
import { Button } from "@/components/ui/button";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuLabel,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";
import { useMotionPresets } from "@/components/common";

/**
 * Thanh thao tác hàng loạt hiện phía trên bảng khi admin đã tích ít nhất một tài liệu.
 * Nút "Tải xuống" là menu vì có hai nội dung (Markdown / tệp gốc).
 */
export function BulkToolbar({
  count,
  onClear,
  onDelete,
  onParse,
  onEmbed,
  onDownload,
  busy,
}: {
  count: number;
  onClear: () => void;
  onDelete: () => void;
  onParse: () => void;
  onEmbed: () => void;
  onDownload: (kind: "markdown" | "original") => void;
  /** Một thao tác đang chạy: khóa mọi nút để không gửi hai lô cùng lúc. */
  busy: boolean;
}) {
  const presets = useMotionPresets();
  return (
    <motion.div
      initial={presets.reduced ? { opacity: 0 } : { opacity: 0, y: -6 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: presets.reduced ? 0.08 : 0.18 }}
      role="region"
      aria-label="Thao tác hàng loạt"
      className="flex flex-wrap items-center gap-2 rounded-[var(--v2-radius)] border border-[var(--ui-border)] bg-[var(--card)] px-3 py-2.5"
    >
      <span className="text-[13px] font-medium text-[var(--foreground)]" role="status">
        Đã chọn {count} tài liệu
      </span>
      <Button
        type="button"
        variant="ghost"
        size="sm"
        onClick={onClear}
        disabled={busy}
        className="h-8 gap-1.5 px-2 text-[13px] text-[var(--muted-foreground)]"
      >
        <Eraser className="size-4" aria-hidden="true" />
        Bỏ chọn
      </Button>
      <div className="ml-auto flex flex-wrap items-center gap-1.5">
        <Button type="button" variant="outline" size="sm" onClick={onParse} disabled={busy} className="h-8 text-[13px]">
          <FileScan className="size-4" aria-hidden="true" />
          Trích xuất
        </Button>
        <Button type="button" variant="outline" size="sm" onClick={onEmbed} disabled={busy} className="h-8 text-[13px]">
          <RefreshCw className="size-4" aria-hidden="true" />
          Nhúng lại
        </Button>
        <DropdownMenu>
          <DropdownMenuTrigger asChild>
            <button
              type="button"
              disabled={busy}
              className="inline-flex h-8 shrink-0 items-center justify-center gap-1.5 rounded-md border bg-background px-3 text-sm font-medium shadow-xs transition-all hover:bg-accent hover:text-accent-foreground disabled:pointer-events-none disabled:opacity-50 [&_svg]:size-4 [&_svg]:shrink-0"
            >
              <Download aria-hidden="true" />
              Tải xuống
            </button>
          </DropdownMenuTrigger>
          <DropdownMenuContent align="end">
            <DropdownMenuLabel>Tải thành tệp ZIP</DropdownMenuLabel>
            <DropdownMenuItem onClick={() => onDownload("markdown")}>
              <Download className="size-4" aria-hidden="true" />
              Bản Markdown đã trích xuất
            </DropdownMenuItem>
            <DropdownMenuItem onClick={() => onDownload("original")}>
              <Download className="size-4" aria-hidden="true" />
              Tệp gốc đã tải lên
            </DropdownMenuItem>
            <DropdownMenuSeparator />
            <p className="px-2 py-1.5 text-xs leading-4 text-muted-foreground">
              Tài liệu chưa trích xuất sẽ bị bỏ qua khi tải Markdown.
            </p>
          </DropdownMenuContent>
        </DropdownMenu>
        <Button
          type="button"
          variant="destructive"
          size="sm"
          onClick={onDelete}
          disabled={busy}
          className="h-8 text-[13px]"
        >
          <Trash2 className="size-4" aria-hidden="true" />
          Xóa
        </Button>
      </div>
    </motion.div>
  );
}
