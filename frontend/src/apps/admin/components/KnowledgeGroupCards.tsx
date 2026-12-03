import { motion } from "motion/react";
import { cn } from "@/lib/utils";
import { resolveGroupTone, useMotionPresets, type GroupTone } from "@/components/common";
import type { DocumentItem, KnowledgeGroup } from "@/api/types";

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

/** Lưới nhóm tri thức. Mỗi card mở danh sách tài liệu của nhóm đó. */
export function KnowledgeGroupCards({
  groups,
  documents,
  onOpen,
}: {
  groups: KnowledgeGroup[];
  documents: DocumentItem[] | null;
  onOpen: (id: string) => void;
}) {
  const presets = useMotionPresets();
  const loading = documents === null && groups.length === 0;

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
    return <p className="text-[13px] text-[var(--muted-foreground)]">Chưa có nhóm tri thức.</p>;
  }

  return (
    <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-3">
      {groups.map((group, index) => {
        const counts = countFor(documents, group.id);
        const tone = resolveGroupTone(group.name);
        return (
          <motion.button
            key={group.id}
            type="button"
            onClick={() => onOpen(group.id)}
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
              "group flex cursor-pointer flex-col overflow-hidden rounded-[var(--v2-radius-lg)] border border-[var(--ui-border)] bg-[var(--card)] p-0 text-left shadow-[var(--v2-shadow-xs)] transition-[box-shadow,border-color] duration-200 ease-out hover:border-[var(--foreground)]/18 hover:shadow-[var(--v2-shadow-md)] focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[var(--ui-ring)]",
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
            <span className="flex min-w-0 flex-1 flex-col gap-2 px-4 pt-3 pb-4">
              <span className="flex items-start justify-between gap-2">
                <span className="text-[15px] font-semibold leading-5 text-[var(--foreground)]">{group.name}</span>
                <span className="flex shrink-0 flex-wrap justify-end gap-1">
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
                </span>
              </span>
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
            </span>
          </motion.button>
        );
      })}
    </div>
  );
}
