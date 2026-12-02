import { useEffect, useMemo, useState } from "react";
import { AlertTriangle, Upload } from "lucide-react";
import { motion } from "motion/react";
import { cn } from "@/lib/utils";
import { ErrorAlert, useMotionPresets } from "@/components/common";
import { Button } from "@/components/ui/button";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { documents as documentsApi } from "@/api/admin";
import { errorMessage } from "@/api/errors";
import type { DocumentItem, DocumentStatus } from "@/api/types";
import { DocumentsTable } from "@/apps/admin/components/DocumentsTable";
import { useGroups } from "@/apps/admin/hooks/useGroups";
import { navigate, paths } from "@/apps/admin/lib/nav";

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
        <div
          className="inline-flex flex-wrap gap-0.5 rounded-[var(--v2-radius)] bg-[#efede9] p-[3px]"
          role="tablist"
          aria-label="Lọc theo trạng thái"
        >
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

      <DocumentsTable
        items={items}
        rows={rows}
        status={status}
        group={group}
        groupName={groupName}
        error={error}
        onOpen={open}
      />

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
