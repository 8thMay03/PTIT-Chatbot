import { useCallback, useEffect, useMemo, useState } from "react";
import { AlertTriangle, ChevronLeft, Loader2, Upload } from "lucide-react";
import { motion } from "motion/react";
import { cn } from "@/lib/utils";
import { ErrorAlert, useMotionPresets } from "@/components/common";
import { Button } from "@/components/ui/button";
import { documents as documentsApi } from "@/api/admin";
import { errorMessage } from "@/api/errors";
import { notify } from "@/lib/notify";
import type { DocumentItem, DocumentMetadata, DocumentStatus } from "@/api/types";
import { DeleteDocumentDialog } from "@/apps/admin/components/DeleteDocumentDialog";
import { ExtractJobsPanel } from "@/apps/admin/components/ExtractJobsPanel";
import { ParseDocumentDialog } from "@/apps/admin/components/ParseDocumentDialog";
import { DocumentsTable, type InlineEdit } from "@/apps/admin/components/DocumentsTable";
import { EditMetadataSheet } from "@/apps/admin/components/EditMetadataSheet";
import { KnowledgeGroupCards } from "@/apps/admin/components/KnowledgeGroupCards";
import { MoveDocumentDialog } from "@/apps/admin/components/MoveDocumentDialog";
import { VersionDialog } from "@/apps/admin/components/VersionDialog";
import { useGroups } from "@/apps/admin/hooks/useGroups";
import { goBack, navigate, paths, useRoute } from "@/apps/admin/lib/nav";

type TabFilter = "all" | DocumentStatus;

/** A3: lưới nhóm tri thức; mở một nhóm thì quản lý tài liệu của nhóm đó (UC07, CN07). */
export function DocumentsPage() {
  const groups = useGroups();
  const route = useRoute();
  const groupId = route.page === "documents" ? route.groupId : null;
  const [items, setItems] = useState<DocumentItem[] | null>(null);
  const [error, setError] = useState("");
  const [status, setStatus] = useState<TabFilter>("all");
  const presets = useMotionPresets();
  const [acting, setActing] = useState<{ kind: "edit" | "version"; meta: DocumentMetadata | null } | null>(null);
  const [deleting, setDeleting] = useState<DocumentItem | null>(null);
  const [moving, setMoving] = useState<DocumentItem | null>(null);
  const [parsing, setParsing] = useState<DocumentItem | null>(null);

  const load = useCallback((signal?: AbortSignal) => {
    return documentsApi
      .list(signal)
      .then((data) => {
        setItems(data.documents);
        setError("");
      })
      .catch((err) => !signal?.aborted && setError(errorMessage(err)));
  }, []);

  useEffect(() => {
    const controller = new AbortController();
    void load(controller.signal);
    return () => controller.abort();
  }, [load]);

  useEffect(() => {
    setStatus("all");
  }, [groupId]);

  const selected = groups.find((group) => group.id === groupId) ?? null;
  const groupName = useMemo(() => new Map(groups.map((g) => [g.id, g.name])), [groups]);

  const scoped = useMemo(
    () => (items ?? []).filter((doc) => doc.dataset_id === groupId),
    [items, groupId]
  );

  const counts = useMemo(
    () => ({
      all: scoped.length,
      active: scoped.filter((d) => d.status === "active").length,
      needs_review: scoped.filter((d) => d.status === "needs_review").length,
      superseded: scoped.filter((d) => d.status === "superseded").length,
      processing: scoped.filter((d) => d.status === "processing").length,
      deleted: scoped.filter((d) => d.status === "deleted").length,
    }),
    [scoped]
  );

  const rows = useMemo(
    () => scoped.filter((doc) => status === "all" || doc.status === status),
    [scoped, status]
  );

  const tabs: Array<{ key: TabFilter; label: string; count: number }> = [
    { key: "all", label: "Tất cả", count: counts.all },
    { key: "active", label: "Đang hiệu lực", count: counts.active },
    { key: "needs_review", label: "Chờ kiểm tra", count: counts.needs_review },
    { key: "superseded", label: "Đã bị thay thế", count: counts.superseded },
    ...(counts.processing > 0 ? [{ key: "processing" as const, label: "Chưa trích xuất", count: counts.processing }] : []),
    ...(counts.deleted > 0 ? [{ key: "deleted" as const, label: "Đã xóa", count: counts.deleted }] : []),
  ];

  const open = (doc: DocumentItem) =>
    navigate(doc.status === "needs_review" ? paths.review(doc.id) : paths.document(doc.id));

  const openGroup = (id: string) => {
    navigate(paths.group(id), { view: "knowledge-group" });
  };

  const backToGroups = () => {
    goBack(paths.documents);
  };

  // Sửa/xóa cần siêu dữ liệu đầy đủ (đối tượng áp dụng, bản thay thế), bảng chỉ có bản rút gọn.
  const openWithMeta = async (kind: "edit" | "version", doc: DocumentItem) => {
    setActing({ kind, meta: null });
    try {
      const meta = await documentsApi.metadata(doc.id);
      setActing({ kind, meta });
    } catch (err) {
      setActing(null);
      const msg = errorMessage(err);
      setError(msg);
      notify.error("Không mở được tài liệu", msg);
    }
  };

  const saveInline = async (doc: DocumentItem, value: InlineEdit) => {
    await documentsApi.updateMetadata(doc.id, { title: value.title, issued_date: value.issued });
    notify.success("Đã lưu thay đổi");
    await load();
  };

  return (
    <div className="flex flex-col gap-5">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          {groupId ? (
            <button
              type="button"
              onClick={backToGroups}
              className="mb-2 inline-flex items-center gap-1 text-[13px] font-medium text-[var(--muted-foreground)] hover:text-[var(--foreground)]"
            >
              <ChevronLeft className="size-4" aria-hidden="true" />
              Tài liệu tri thức
            </button>
          ) : null}
          <h1 className="text-[22px] font-semibold leading-7 tracking-[-0.02em]">
            {groupId ? selected?.name ?? "Nhóm tri thức" : "Tài liệu tri thức"}
          </h1>
          <p className="mt-1 text-[13px] leading-[19px] text-[var(--muted-foreground)]">
            {groupId
              ? [selected?.department.trim() || "Chưa gán phòng ban", selected?.contact].filter(Boolean).join(" · ")
              : "Mỗi nhóm tri thức gom văn bản dùng để trả lời sinh viên. Chọn một nhóm để xem tài liệu bên trong."}
          </p>
        </div>
        <motion.div whileTap={presets.reduced ? undefined : { scale: 0.98 }}>
          <Button
            type="button"
            onClick={() => navigate(groupId ? paths.uploadToGroup(groupId) : paths.upload)}
            className="h-9 rounded-[var(--v2-radius)] bg-[var(--primary)] px-3.5 text-sm font-medium text-white hover:bg-[var(--primary-hover)]"
          >
            <Upload className="size-4" aria-hidden="true" />
            Tải lên tài liệu
          </Button>
        </motion.div>
      </div>

      {error ? <ErrorAlert message={error} /> : null}

      {groupId ? (
        <>
          <div
            className="inline-flex flex-wrap gap-0.5 self-start rounded-[var(--v2-radius)] bg-[#efede9] p-[3px]"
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

          <ExtractJobsPanel groupId={groupId} onFinished={() => void load()} />

          <DocumentsTable
            items={items}
            rows={rows}
            status={status}
            group={groupId}
            groupName={groupName}
            error={error}
            onOpen={open}
            onEdit={(doc) => void openWithMeta("edit", doc)}
            onVersion={(doc) => void openWithMeta("version", doc)}
            onDelete={setDeleting}
            onMove={groups.length > 1 ? setMoving : undefined}
            onInlineSave={saveInline}
            onUpload={() => navigate(paths.uploadToGroup(groupId))}
            onParse={setParsing}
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
        </>
      ) : (
        <KnowledgeGroupCards groups={groups} documents={items} onOpen={openGroup} />
      )}

      {acting && !acting.meta ? (
        <p className="flex items-center gap-2 text-[13px] text-[var(--muted-foreground)]" role="status">
          <Loader2 className="size-4 animate-spin" aria-hidden="true" />
          Đang mở tài liệu…
        </p>
      ) : null}

      {acting?.meta ? (
        acting.kind === "edit" ? (
          <EditMetadataSheet
            open
            meta={acting.meta}
            groups={groups}
            onOpenChange={(next) => !next && setActing(null)}
            onSaved={() => {
              setActing(null);
              void load();
            }}
          />
        ) : (
          <VersionDialog
            open
            meta={acting.meta}
            groups={groups}
            onOpenChange={(next) => !next && setActing(null)}
          />
        )
      ) : null}

      {deleting ? (
        <DeleteDocumentDialog
          open
          meta={deleting}
          groupName={groupName.get(deleting.dataset_id ?? "") ?? ""}
          onOpenChange={(next) => !next && setDeleting(null)}
          onDone={() => {
            setDeleting(null);
            void load();
          }}
        />
      ) : null}

      <ParseDocumentDialog
        doc={parsing}
        onOpenChange={(next) => !next && setParsing(null)}
        onStarted={() => {
          setParsing(null);
          void load();
        }}
      />

      <MoveDocumentDialog
        doc={moving}
        groups={groups}
        onOpenChange={(next) => !next && setMoving(null)}
        onMoved={(target) => {
          setMoving(null);
          notify.success(`Đã chuyển sang nhóm “${target.name}”`);
          void load();
        }}
      />
    </div>
  );
}
