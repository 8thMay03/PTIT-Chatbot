import { MoreHorizontal } from "lucide-react";
import { AnimatePresence, motion } from "motion/react";
import { cn } from "@/lib/utils";
import { EmptyState, GroupBadge, StatusBadge, useMotionPresets } from "@/components/common";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";
import { Skeleton } from "@/components/ui/skeleton";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import type { DocumentItem } from "@/api/types";
import { audienceText, formatDay } from "@/apps/admin/lib/format";
import { navigate, paths } from "@/apps/admin/lib/nav";

export function DocumentsTable({
  items,
  rows,
  status,
  group,
  groupName,
  error,
  onOpen,
}: {
  items: DocumentItem[] | null;
  rows: DocumentItem[];
  status: string;
  group: string;
  groupName: Map<string, string>;
  error: string;
  onOpen: (doc: DocumentItem) => void;
}) {
  const presets = useMotionPresets();

  return (
    <Card className="overflow-hidden border-[var(--ui-border)] bg-[var(--card)] p-0">
      <AnimatePresence mode="wait">
        <motion.div
          key={`${status}-${group}`}
          initial={presets.reduced ? { opacity: 0 } : { opacity: 0.4 }}
          animate={{ opacity: 1 }}
          transition={{ duration: presets.reduced ? 0.08 : 0.16 }}
        >
          <Table>
            <TableHeader className="bg-[var(--background)]">
              <TableRow className="border-[var(--ui-border)] hover:bg-transparent">
                <TableHead className="w-[34%] px-4 text-xs font-medium text-[var(--muted-foreground)]">Tên văn bản</TableHead>
                <TableHead className="px-4 text-xs font-medium text-[var(--muted-foreground)]">Nhóm</TableHead>
                <TableHead className="px-4 text-xs font-medium text-[var(--muted-foreground)]">Ban hành</TableHead>
                <TableHead className="px-4 text-xs font-medium text-[var(--muted-foreground)]">Hết hạn</TableHead>
                <TableHead className="px-4 text-xs font-medium text-[var(--muted-foreground)]">Áp dụng</TableHead>
                <TableHead className="px-4 text-xs font-medium text-[var(--muted-foreground)]">Phiên bản</TableHead>
                <TableHead className="px-4 text-xs font-medium text-[var(--muted-foreground)]">Trạng thái</TableHead>
                <TableHead className="w-16 px-4">
                  <span className="sr-only">Thao tác</span>
                </TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {items === null && !error ? (
                Array.from({ length: 3 }).map((_, idx) => (
                  <TableRow key={idx}>
                    <TableCell colSpan={8} className="px-4 py-3">
                      <Skeleton className="h-5 w-full" />
                    </TableCell>
                  </TableRow>
                ))
              ) : rows.length > 0 ? (
                rows.map((doc, index) => {
                  const subInfo =
                    doc.is_scanned && doc.status === "needs_review"
                      ? `${doc.file_name} · bản scan`
                      : `${doc.file_name} · ${doc.chunk_count} đoạn`;
                  return (
                    <motion.tr
                      key={doc.id}
                      initial={presets.reduced ? { opacity: 0 } : { opacity: 0, y: 6 }}
                      animate={{ opacity: 1, y: 0 }}
                      transition={{
                        duration: presets.reduced ? 0.08 : 0.22,
                        delay: presets.reduced ? 0 : Math.min(index, 10) * 0.07,
                      }}
                      onClick={() => onOpen(doc)}
                      className={cn(
                        "cursor-pointer border-b border-[var(--border-subtle)] transition-colors last:border-b-0 hover:bg-[var(--background)]",
                        doc.status === "superseded" && "opacity-75"
                      )}
                    >
                      <TableCell className="px-4 py-3">
                        <a
                          href={doc.status === "needs_review" ? paths.review(doc.id) : paths.document(doc.id)}
                          onClick={(event) => {
                            event.preventDefault();
                            event.stopPropagation();
                            onOpen(doc);
                          }}
                          className="block font-medium text-[var(--foreground)] hover:underline"
                        >
                          {doc.title || doc.file_name}
                        </a>
                        <div className="text-xs leading-4 text-[var(--muted-foreground)]">{subInfo}</div>
                      </TableCell>
                      <TableCell className="px-4 py-3">
                        <GroupBadge name={doc.dataset_id ? groupName.get(doc.dataset_id) : null} />
                      </TableCell>
                      <TableCell className="px-4 py-3 text-sm text-[var(--muted-foreground)]">
                        {formatDay(doc.issued_date)}
                      </TableCell>
                      <TableCell className="px-4 py-3 text-sm text-[var(--subtle-foreground)]">
                        {formatDay(doc.expiry_date, "Không thời hạn")}
                      </TableCell>
                      <TableCell className="px-4 py-3 text-[13px]">{audienceText(doc.audiences)}</TableCell>
                      <TableCell className="px-4 py-3 text-[13px]">v{doc.version}</TableCell>
                      <TableCell className="px-4 py-3">
                        <StatusBadge status={doc.status} />
                      </TableCell>
                      <TableCell className="px-4 py-3 text-right" onClick={(e) => e.stopPropagation()}>
                        {doc.status === "needs_review" ? (
                          <Button
                            type="button"
                            variant="outline"
                            size="sm"
                            onClick={() => navigate(paths.review(doc.id))}
                            className="h-8 rounded-[var(--v2-radius)] border-[var(--input)] text-[13px]"
                          >
                            Kiểm tra
                          </Button>
                        ) : (
                          <DropdownMenu>
                            <DropdownMenuTrigger asChild>
                              <button
                                type="button"
                                aria-label="Thao tác"
                                className="grid size-8 place-items-center rounded-[var(--v2-radius)] text-[var(--muted-foreground)] hover:bg-[var(--muted)]"
                              >
                                <MoreHorizontal className="size-4" aria-hidden="true" />
                              </button>
                            </DropdownMenuTrigger>
                            <DropdownMenuContent align="end">
                              <DropdownMenuItem onClick={() => onOpen(doc)}>Xem chi tiết</DropdownMenuItem>
                            </DropdownMenuContent>
                          </DropdownMenu>
                        )}
                      </TableCell>
                    </motion.tr>
                  );
                })
              ) : null}
            </TableBody>
          </Table>
        </motion.div>
      </AnimatePresence>

      {items !== null && rows.length === 0 ? (
        <EmptyState
          title="Chưa có tài liệu"
          description="Hãy tải lên tài liệu tri thức hoặc thử đổi bộ lọc."
          className="border-0 bg-transparent"
        />
      ) : null}
    </Card>
  );
}
