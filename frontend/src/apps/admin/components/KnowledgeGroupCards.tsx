import { motion } from "motion/react";
import { Plus } from "lucide-react";
import { cn } from "@/lib/utils";
import { resolveGroupTone, useMotionPresets, type GroupTone } from "@/components/common";
import { Button } from "@/components/ui/button";
import type { DocumentItem, KnowledgeGroup } from "@/api/types";
import { GroupActionsMenu } from "@/apps/admin/components/groups/GroupActionsMenu";

const TONE_BAR: Record<GroupTone, string> = {
  hocphi: "bg-[var(--g-hocphi-fg)]",
  lichthi: "bg-[var(--g-lichthi-fg)]",
  quyche: "bg-[var(--g-quyche-fg)]",
  hocvu: "bg-[var(--g-hocvu-fg)]",
  doisong: "bg-[var(--g-doisong-fg)]",
  faq: "bg-[var(--muted-foreground)]",
};

function countFor(documents: DocumentItem[] | null, groupId: string) {
  const rows = (documents ?? []).filter((doc) => doc.dataset_id === groupId);
  return {
    total: rows.length,
    needsReview: rows.filter((doc) => doc.status === "needs_review").length,
  };
}

/**
 * Lưới nhóm tri thức. Nút tên nhóm phủ cả thẻ để mở nhóm; nút `⋯` nằm trên lớp phủ đó
 * nên không lồng `button` trong `button` và bấm menu không mở nhóm (D-06).
 */
export function KnowledgeGroupCards({
  groups,
  loading,
  documents,
  onOpen,
  onEdit,
  onToggle,
  onDelete,
  onCreate,
}: {
  groups: KnowledgeGroup[];
  /** Danh sách nhóm đang tải lần đầu. */
  loading: boolean;
  documents: DocumentItem[] | null;
  onOpen: (id: string) => void;
  onEdit: (group: KnowledgeGroup) => void;
  onToggle: (group: KnowledgeGroup) => void;
  onDelete: (group: KnowledgeGroup) => void;
  onCreate: () => void;
}) {
  const presets = useMotionPresets();

  if (loading) {
    return (
      <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-3" aria-hidden="true">
        {Array.from({ length: 3 }).map((_, index) => (
          <div
            key={index}
            className="h-[132px] animate-pulse rounded-[var(--v2-radius-lg)] border border-[var(--ui-border)] bg-[var(--card)]"
          />
        ))}
      </div>
    );
  }

  if (groups.length === 0) {
    return (
      <div className="flex flex-col items-start gap-3 rounded-[var(--v2-radius-lg)] border border-dashed border-[var(--ui-border)] px-4 py-5">
        <p className="text-[13px] text-[var(--muted-foreground)]">Chưa có nhóm tri thức.</p>
        <Button type="button" variant="outline" size="sm" onClick={onCreate}>
          <Plus className="size-4" aria-hidden="true" />
          Thêm nhóm đầu tiên
        </Button>
      </div>
    );
  }

  return (
    <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-3">
      {groups.map((group, index) => {
        const counts = countFor(documents, group.id);
        const tone = resolveGroupTone(group.name);
        return (
          <motion.div
            key={group.id}
            initial={presets.reduced ? { opacity: 0 } : { opacity: 0, y: 6 }}
            animate={{
              opacity: 1,
              y: 0,
              transition: {
                duration: presets.reduced ? 0.08 : 0.22,
                delay: presets.reduced ? 0 : Math.min(index, 8) * 0.05,
              },
            }}
            whileHover={presets.reduced ? undefined : { y: -3 }}
            whileTap={presets.reduced ? undefined : { scale: 0.99 }}
            transition={presets.spring}
            className={cn(
              "group relative flex flex-col overflow-hidden rounded-[var(--v2-radius-lg)] border border-[var(--ui-border)] bg-[var(--card)] text-left shadow-[var(--v2-shadow-xs)] transition-[box-shadow,border-color] duration-200 ease-out hover:border-[var(--foreground)]/18 hover:shadow-[var(--v2-shadow-md)] has-[[data-card-open]:focus-visible]:outline-2 has-[[data-card-open]:focus-visible]:outline-offset-2 has-[[data-card-open]:focus-visible]:outline-[var(--ui-ring)]",
              !group.is_enabled && "opacity-80"
            )}
          >
            <span
              className={cn(
                "h-1 w-full origin-top transition-transform duration-200 ease-out group-hover:scale-y-150",
                TONE_BAR[tone]
              )}
              aria-hidden="true"
            />
            <div className="flex min-w-0 flex-1 flex-col gap-2 px-4 pt-3 pb-4">
              <div className="flex items-start justify-between gap-2">
                <button
                  type="button"
                  data-card-open=""
                  onClick={() => onOpen(group.id)}
                  className="min-w-0 cursor-pointer text-left text-[15px] leading-5 font-semibold break-words text-[var(--foreground)] outline-none after:absolute after:inset-0 after:content-['']"
                >
                  {group.name}
                </button>
                <span className="-mt-1 -mr-2 flex shrink-0 items-center gap-1">
                  {group.is_default ? (
                    <span className="rounded-full bg-[var(--primary-soft)] px-2 py-0.5 text-[11px] font-medium text-[var(--primary)]">
                      Mặc định
                    </span>
                  ) : null}
                  {!group.is_enabled ? (
                    <span className="rounded-full bg-[var(--muted)] px-2 py-0.5 text-[11px] font-medium text-[var(--muted-foreground)]">
                      Đang tắt
                    </span>
                  ) : null}
                  {/* z-10: nằm trên lớp phủ của nút mở nhóm. */}
                  <GroupActionsMenu
                    groupName={group.name}
                    enabled={group.is_enabled}
                    isDefault={group.is_default}
                    onEdit={() => onEdit(group)}
                    onToggle={() => onToggle(group)}
                    onDelete={() => onDelete(group)}
                    className="relative z-10"
                  />
                </span>
              </div>
              <span className="text-[13px] leading-[18px] text-[var(--muted-foreground)]">
                {group.department.trim() || "Chưa gán phòng ban"}
              </span>
              {group.contact ? (
                <span className="block truncate text-xs text-[var(--subtle-foreground)]">{group.contact}</span>
              ) : null}
              <span className="mt-auto flex flex-wrap gap-x-3 gap-y-1 pt-1 text-[13px]">
                <span className="text-[var(--foreground)]">
                  {documents === null ? "…" : `${counts.total} tài liệu`}
                </span>
                {counts.needsReview > 0 ? (
                  <span className="font-medium text-[var(--ui-warning)]">{counts.needsReview} chờ kiểm tra</span>
                ) : null}
              </span>
            </div>
          </motion.div>
        );
      })}
    </div>
  );
}
