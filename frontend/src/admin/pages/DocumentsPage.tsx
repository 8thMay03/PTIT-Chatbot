import { useEffect, useMemo, useState } from "react";
import { AlertTriangle, MoreHorizontal, Upload } from "lucide-react";
import { AnimatePresence, motion } from "motion/react";
import { cn } from "cn";
import { EmptyState, ErrorAlert, GroupBadge, StatusBadge, useMotionPresets } from "@/components/app";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { Skeleton } from "@/components/ui/skeleton";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { documents as documentsApi } from "../../api/adminApi";
import { errorMessage } from "../../api/http";
import type { DocumentItem, DocumentStatus } from "../../api/types";
import { navigate, paths } from "../nav";
import { audienceText, formatDay, useGroups } from "../shared";

type TabFilter = "all" | DocumentStatus;

/** A3 (board A2): danh sách tài liệu tri thức với tab trạng thái có số đếm và chọn nhóm (UC07, CN07). */
export function DocumentsPage() {
  const groups = useGroups();
  const [items, setItems] = useState<DocumentItem[] | null>(null);
  const [error, setError] = useState("");
  const [group, setGroup] = useState<string>("all");
  const [status, setStatus] = useState<TabFilter>("all");
  const presets = useMotionPresets();

  useEffect(() => {
    const controller = new AbortController();
    documentsApi
      .list(controller.signal)
      .then((data) => setItems(data.documents))
      .catch((err) => !controller.signal.aborted && setError(errorMessage(err)));
    return () => controller.abort();
  }, []);

  const groupName = useMemo(() => new Map(groups.map((g) => [g.id, g.name])), [groups]);

  const counts = useMemo(() => {
    const base = items ?? [];
    return {
      all: base.length,
      active: base.filter((d) => d.status === "active").length,
      needs_review: base.filter((d) => d.status === "needs_review").length,
      superseded: base.filter((d) => d.status === "superseded").length,
      processing: base.filter((d) => d.status === "processing").length,
      deleted: base.filter((d) => d.status === "deleted").length,
    };
  }, [items]);

  const rows = useMemo(
    () =>
      (items ?? []).filter(
        (doc) => (group === "all" || doc.dataset_id === group) && (status === "all" || doc.status === status)
      ),
    [items, group, status]
  );

  const tabs: Array<{ key: TabFilter; label: string; count: number }> = [
    { key: "all", label: "Tất cả", count: counts.all },
    { key: "active", label: "Đang hiệu lực", count: counts.active },
    { key: "needs_review", label: "Chờ kiểm tra", count: counts.needs_review },
    { key: "superseded", label: "Đã bị thay thế", count: counts.superseded },
    ...(counts.processing > 0 ? [{ key: "processing" as const, label: "Đang xử lý", count: counts.processing }] : []),
    ...(counts.deleted > 0 ? [{ key: "deleted" as const, label: "Đã xóa", count: counts.deleted }] : []),
  ];

  const open = (doc: DocumentItem) =>
    navigate(doc.status === "needs_review" ? paths.review(doc.id) : paths.document(doc.id));

  return (
    <div className="flex flex-col gap-5">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1 className="text-[22px] font-semibold leading-7 tracking-[-0.02em]">Tài liệu tri thức</h1>
          <p className="mt-1 text-[13px] leading-[19px] text-[var(--muted-foreground)]">
            Văn bản đang dùng để trả lời sinh viên. Bản đã bị thay thế hoặc hết hạn không được truy xuất.
          </p>
        </div>
        <motion.div whileTap={presets.reduced ? undefined : { scale: 0.98 }}>
          <Button
            type="button"
            onClick={() => navigate(paths.upload)}
            className="h-9 rounded-[var(--v2-radius)] bg-[var(--primary)] px-3.5 text-sm font-medium text-white hover:bg-[var(--primary-hover)]"
          >
            <Upload className="size-4" aria-hidden="true" />
            Tải lên tài liệu
          </Button>
        </motion.div>
      </div>

      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="inline-flex flex-wrap gap-0.5 rounded-[var(--v2-radius)] bg-[#efede9] p-[3px]" role="tablist" aria-label="Lọc theo trạng thái">
          {tabs.map((tab) => {
            const active = status === tab.key;
            return (
              <button
                key={tab.key}
                type="button"
                role="tab"
                aria-selected={active}
                onClick={() => setStatus(tab.key)}
                className={cn(
                  "inline-flex h-8 items-center gap-1.5 rounded-[var(--v2-radius-sm)] px-3 text-[13px] font-medium transition-all",
                  active
                    ? "bg-[var(--card)] text-[var(--foreground)] shadow-[var(--v2-shadow-xs)]"
                    : "text-[var(--muted-foreground)] hover:text-[var(--foreground)]"
                )}
              >
                <span>{tab.label}</span>
                <span className="text-xs text-[var(--subtle-foreground)]">{tab.count}</span>
              </button>
            );
          })}
        </div>

        <Select value={group} onValueChange={setGroup}>
          <SelectTrigger aria-label="Nhóm tri thức" className="h-9 w-[220px] rounded-[var(--v2-radius)] border-[var(--input)] bg-[var(--card)] text-[13px]">
            <span className="text-[var(--muted-foreground)]">Nhóm:</span>
            <SelectValue placeholder="Tất cả nhóm" />
          </SelectTrigger>
          <SelectContent>
            <SelectItem value="all">Tất cả nhóm</SelectItem>
            {groups.map((g) => (
              <SelectItem key={g.id} value={g.id}>
                {g.name}
              </SelectItem>
            ))}
          </SelectContent>
        </Select>
      </div>

      {error ? <ErrorAlert message={error} /> : null}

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
                        onClick={() => open(doc)}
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
                              open(doc);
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
                          {formatDay(doc.expiry_date)}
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
                                <DropdownMenuItem onClick={() => open(doc)}>Xem chi tiết</DropdownMenuItem>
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

      {counts.needs_review > 0 ? (
        <motion.div
          {...presets.riseSm}
          role="note"
          className="flex max-w-[640px] items-start gap-2.5 rounded-[10px] border border-[#f2dc9b] bg-[var(--ui-warning-soft)] px-3.5 py-3 text-[13px] leading-[19px] text-[var(--ui-warning)]"
        >
          <AlertTriangle className="mt-0.5 size-4 shrink-0" aria-hidden="true" />
          <div className="text-[var(--foreground)]/90">
            <span className="font-semibold text-[var(--foreground)]">
              {counts.needs_review} tài liệu chờ kiểm tra.
            </span>{" "}
            Sinh viên chưa nhận được câu trả lời từ tài liệu này cho tới khi bạn xác nhận nội dung.
          </div>
        </motion.div>
      ) : null}
    </div>
  );
}
