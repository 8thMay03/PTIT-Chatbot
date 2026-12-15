import { useCallback, useEffect, useMemo, useState } from "react";
import { AlertTriangle, ChevronLeft, FolderX, Loader2, Plus, Search, Upload } from "lucide-react";
import { motion } from "motion/react";
import { cn } from "@/lib/utils";
import { ErrorAlert, useMotionPresets } from "@/components/common";
import { Button } from "@/components/ui/button";
import { documents as documentsApi, groups as groupsApi } from "@/api/admin";
import { errorMessage } from "@/api/errors";
import { notify } from "@/lib/notify";
import type {
  BulkDeleteResult,
  BulkDownloadKind,
  DatasetDeleteResult,
  DatasetItem,
  DocumentItem,
  DocumentMetadata,
  DocumentStatus,
  KnowledgeGroup,
} from "@/api/types";
import { BulkDeleteDialog, BulkParseDialog } from "@/apps/admin/components/BulkActionDialogs";
import { BulkToolbar } from "@/apps/admin/components/BulkToolbar";
import { DeleteDocumentDialog } from "@/apps/admin/components/DeleteDocumentDialog";
import { ExtractJobsPanel } from "@/apps/admin/components/ExtractJobsPanel";
import { ParseDocumentDialog } from "@/apps/admin/components/ParseDocumentDialog";
import { DocumentsTable, type InlineEdit } from "@/apps/admin/components/DocumentsTable";
import { EditMetadataSheet } from "@/apps/admin/components/EditMetadataSheet";
import { DeleteGroupDialog } from "@/apps/admin/components/groups/DeleteGroupDialog";
import { GroupActionsMenu } from "@/apps/admin/components/groups/GroupActionsMenu";
import { GroupFormDialog } from "@/apps/admin/components/groups/GroupFormDialog";
import { KnowledgeGroupCards } from "@/apps/admin/components/KnowledgeGroupCards";
import { MaintenanceMenu } from "@/apps/admin/components/MaintenanceMenu";
import { MoveDocumentDialog } from "@/apps/admin/components/MoveDocumentDialog";
import { VersionDialog } from "@/apps/admin/components/VersionDialog";
import { Input } from "@/components/ui/input";
import { useGroups } from "@/apps/admin/hooks/useGroups";
import { foldText } from "@/apps/admin/lib/format";
import { useDocumentSelection } from "@/apps/admin/hooks/useDocumentSelection";
import { notifyDocumentsChanged } from "@/apps/admin/lib/events";
import { goBack, navigate, paths, useRoute } from "@/apps/admin/lib/nav";

type TabFilter = "all" | DocumentStatus;

const PAGE_SIZE = 20;

/** A3: lưới nhóm tri thức; mở một nhóm thì quản lý tài liệu của nhóm đó (UC07, CN07). */
export function DocumentsPage() {
  const { groups, loading: groupsLoading, error: groupsError, reload: reloadGroups } = useGroups();
  const route = useRoute();
  const groupId = route.page === "documents" ? route.groupId : null;
  const [items, setItems] = useState<DocumentItem[] | null>(null);
  const [error, setError] = useState("");
  const [status, setStatus] = useState<TabFilter>("all");
  const [search, setSearch] = useState("");
  const [page, setPage] = useState(1);
  const presets = useMotionPresets();
  const [acting, setActing] = useState<{ kind: "edit" | "version"; meta: DocumentMetadata | null } | null>(null);
  const [deleting, setDeleting] = useState<DocumentItem | null>(null);
  const [moving, setMoving] = useState<DocumentItem | null>(null);
  const [parsing, setParsing] = useState<DocumentItem | null>(null);
  // Hàng loạt: docs giữ đúng bản chụp lúc bấm để hộp thoại không đổi nội dung giữa chừng.
  const [bulkDeleting, setBulkDeleting] = useState<DocumentItem[] | null>(null);
  const [bulkParsing, setBulkParsing] = useState<DocumentItem[] | null>(null);
  const [bulkBusy, setBulkBusy] = useState(false);
  // Tăng sau mỗi lần tải lại danh sách để lựa chọn hàng loạt không sống qua dữ liệu mới.
  const [loadSeq, setLoadSeq] = useState(0);
  // Giữ groupId khi đóng để tiêu đề hộp thoại không đổi trong lúc chạy hiệu ứng đóng.
  const [groupForm, setGroupForm] = useState<{ open: boolean; groupId: string | null }>({
    open: false,
    groupId: null,
  });
  const [deletingGroup, setDeletingGroup] = useState<string | null>(null);

  const load = useCallback((signal?: AbortSignal) => {
    return documentsApi
      .list(signal)
      .then((data) => {
        setItems(data.documents);
        setError("");
        setLoadSeq((seq) => seq + 1);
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
    setSearch("");
  }, [groupId]);

  useEffect(() => {
    setPage(1);
  }, [groupId, status, search]);

  const selected = groups.find((group) => group.id === groupId) ?? null;
  // Chỉ kết luận "không tìm thấy" khi danh sách nhóm đã tải xong và không lỗi.
  const groupMissing = groupId !== null && !selected && !groupsLoading && !groupsError;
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
    }),
    [scoped]
  );

  // Tìm áp dụng sau lọc trạng thái; chọn hàng loạt tính trên mọi dòng đang lọc, không chỉ trang hiện tại.
  const filtered = useMemo(() => {
    const needle = foldText(search.trim());
    return scoped.filter(
      (doc) =>
        (status === "all" || doc.status === status) &&
        (!needle || foldText(`${doc.title} ${doc.file_name} ${doc.source ?? ""}`).includes(needle))
    );
  }, [scoped, status, search]);
  const pageCount = Math.max(1, Math.ceil(filtered.length / PAGE_SIZE));
  const currentPage = Math.min(page, pageCount);
  const rows = useMemo(
    () => filtered.slice((currentPage - 1) * PAGE_SIZE, currentPage * PAGE_SIZE),
    [filtered, currentPage]
  );

  const selectedIds = useMemo(() => filtered.map((doc) => doc.id), [filtered]);
  const selection = useDocumentSelection(selectedIds, `${groupId ?? ""}:${status}:${search}:${loadSeq}`);

  const tabs: Array<{ key: TabFilter; label: string; count: number }> = [
    { key: "all", label: "Tất cả", count: counts.all },
    { key: "active", label: "Đang hiệu lực", count: counts.active },
    { key: "needs_review", label: "Chờ kiểm tra", count: counts.needs_review },
    { key: "superseded", label: "Đã bị thay thế", count: counts.superseded },
    ...(counts.processing > 0 ? [{ key: "processing" as const, label: "Chưa trích xuất", count: counts.processing }] : []),
  ];

  const open = (doc: DocumentItem) =>
    navigate(doc.status === "needs_review" ? paths.review(doc.id) : paths.document(doc.id));

  const openGroup = (id: string) => {
    navigate(paths.group(id), { view: "knowledge-group" });
  };

  const backToGroups = () => {
    goBack(paths.documents);
  };

  const finishGroupSave = (saved: DatasetItem, created: boolean) => {
    setGroupForm((prev) => ({ ...prev, open: false }));
    notify.success(created ? `Đã tạo nhóm “${saved.name}”` : `Đã lưu nhóm “${saved.name}”`);
    void reloadGroups();
  };

  const toggleGroup = async (group: KnowledgeGroup) => {
    const enabled = !group.is_enabled;
    try {
      await groupsApi.update(group.id, { enabled });
    } catch (err) {
      notify.error(enabled ? "Không bật được nhóm" : "Không tắt được nhóm", errorMessage(err));
      return;
    }
    notify.success(
      enabled ? `Đã bật nhóm “${group.name}”` : `Đã tắt nhóm “${group.name}”`,
      enabled ? undefined : "Sinh viên không nhận được câu trả lời từ tài liệu của nhóm."
    );
    void reloadGroups();
  };

  const finishGroupDelete = (result: DatasetDeleteResult, group: DatasetItem) => {
    setDeletingGroup(null);
    notify.success(`Đã xóa nhóm “${group.name}”`, `Đã xóa ${result.documents} tài liệu và ${result.chunks} đoạn.`);
    if (groupId === result.id) goBack(paths.documents);
    void reloadGroups();
    void load();
    notifyDocumentsChanged();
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

  /** Tài liệu của các hàng đang tích chọn, theo đúng thứ tự bảng. */
  const chosenDocs = () => filtered.filter((doc) => selection.isSelected(doc.id));

  const startBulkDelete = () => {
    const docs = chosenDocs();
    if (docs.length) setBulkDeleting(docs);
  };

  const finishBulkDelete = (result: BulkDeleteResult) => {
    setBulkDeleting(null);
    selection.clear();
    notify.success(
      `Đã xóa ${result.deleted.length} tài liệu`,
      result.skipped.length ? `${result.skipped.length} tài liệu được giữ lại.` : undefined
    );
    void load();
  };

  const startBulkParse = () => {
    const docs = chosenDocs();
    if (docs.length) setBulkParsing(docs);
  };

  const finishBulkParse = (started: number, skipped: number) => {
    setBulkParsing(null);
    selection.clear();
    notify.info(
      `Đã bắt đầu trích xuất ${started} tài liệu`,
      skipped ? `${skipped} tài liệu bị bỏ qua. Theo dõi tiến trình ở đầu danh sách.` : "Theo dõi tiến trình ở đầu danh sách."
    );
    void load();
  };

  const bulkEmbed = async () => {
    setBulkBusy(true);
    try {
      const { job, skipped } = await documentsApi.bulkEmbed(selection.selected);
      notify.info(
        "Đã bắt đầu nhúng lại",
        [
          job.file_name ? `${job.file_name}: theo dõi tiến trình ở đầu danh sách.` : "Theo dõi tiến trình ở đầu danh sách.",
          skipped.length ? `${skipped.length} tài liệu bị bỏ qua.` : "",
        ]
          .filter(Boolean)
          .join(" ")
      );
      selection.clear();
      void load();
    } catch (err) {
      notify.error("Không nhúng lại được", errorMessage(err));
    } finally {
      setBulkBusy(false);
    }
  };

  const bulkDownload = async (kind: BulkDownloadKind) => {
    setBulkBusy(true);
    try {
      const { blob, skipped } = await documentsApi.bulkDownload(selection.selected, kind);
      const url = URL.createObjectURL(blob);
      const link = document.createElement("a");
      link.href = url;
      link.download = kind === "markdown" ? "tai-lieu-markdown.zip" : "tai-lieu-goc.zip";
      link.click();
      URL.revokeObjectURL(url);
      notify.success(
        kind === "markdown" ? "Đã tải bản Markdown" : "Đã tải tệp gốc",
        skipped ? `${skipped} tài liệu bị bỏ qua vì thiếu tệp.` : undefined
      );
    } catch (err) {
      notify.error("Không tải được tệp ZIP", errorMessage(err));
    } finally {
      setBulkBusy(false);
    }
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
          {groupId && !selected && groupsLoading ? (
            <div aria-busy="true" aria-label="Đang tải nhóm tri thức">
              <div className="h-7 w-48 animate-pulse rounded-[var(--v2-radius-sm)] bg-[var(--muted)]" />
              <div className="mt-1.5 h-4 w-64 max-w-full animate-pulse rounded-[var(--v2-radius-sm)] bg-[var(--muted)]" />
            </div>
          ) : (
            <>
              <h1 className="text-[22px] font-semibold leading-7 tracking-[-0.02em] break-words">
                {groupId
                  ? selected?.name ?? (groupMissing ? "Không tìm thấy nhóm" : "Nhóm tri thức")
                  : "Tài liệu tri thức"}
              </h1>
              <p className="mt-1 text-[13px] leading-[19px] text-[var(--muted-foreground)]">
                {groupId
                  ? selected
                    ? [selected.department.trim() || "Chưa gán phòng ban", selected.contact].filter(Boolean).join(" · ")
                    : null
                  : "Mỗi nhóm tri thức gom văn bản dùng để trả lời sinh viên. Chọn một nhóm để xem tài liệu bên trong."}
              </p>
            </>
          )}
        </div>
        {groupId && !selected ? null : (
          <div className="flex flex-wrap items-center gap-2">
            {selected ? (
              <GroupActionsMenu
                groupName={selected.name}
                enabled={selected.is_enabled}
                isDefault={selected.is_default}
                onEdit={() => setGroupForm({ open: true, groupId: selected.id })}
                onToggle={() => void toggleGroup(selected)}
                onDelete={() => setDeletingGroup(selected.id)}
                className="size-9 border border-[var(--input)] bg-[var(--card)]"
              />
            ) : (
              <>
                <MaintenanceMenu onChanged={() => void load()} />
                <Button
                  type="button"
                  variant="outline"
                  onClick={() => setGroupForm({ open: true, groupId: null })}
                  className="h-9 rounded-[var(--v2-radius)] border-[var(--input)] px-3.5 text-sm font-medium"
                >
                  <Plus className="size-4" aria-hidden="true" />
                  Thêm nhóm
                </Button>
              </>
            )}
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
        )}
      </div>

      {error ? <ErrorAlert message={error} /> : null}
      {groupsError ? (
        <ErrorAlert
          message={`Không tải được danh sách nhóm tri thức. ${groupsError}`}
          guidance=""
          action={
            <Button type="button" variant="outline" size="sm" onClick={() => void reloadGroups()}>
              Thử lại
            </Button>
          }
        />
      ) : null}

      {groupMissing ? (
        <motion.div
          {...presets.riseSm}
          role="status"
          className="flex flex-col items-start gap-3 rounded-[var(--v2-radius-lg)] border border-dashed border-[var(--ui-border)] px-5 py-6"
        >
          <span className="grid size-9 place-items-center rounded-lg bg-[var(--muted)] text-[var(--muted-foreground)]">
            <FolderX className="size-[18px]" aria-hidden="true" />
          </span>
          <div>
            <p className="text-[15px] font-semibold text-[var(--foreground)]">Không tìm thấy nhóm tri thức</p>
            <p className="mt-1 text-[13px] leading-[19px] text-[var(--muted-foreground)]">
              Nhóm có thể đã bị xóa hoặc đường dẫn không đúng.
            </p>
          </div>
          <Button type="button" variant="outline" size="sm" onClick={() => navigate(paths.documents)}>
            <ChevronLeft className="size-4" aria-hidden="true" />
            Về danh sách nhóm
          </Button>
        </motion.div>
      ) : groupId ? (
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

          <div className="relative max-w-sm">
            <Search
              className="pointer-events-none absolute left-2.5 top-1/2 size-4 -translate-y-1/2 text-[var(--muted-foreground)]"
              aria-hidden="true"
            />
            <Input
              type="search"
              value={search}
              onChange={(event) => setSearch(event.target.value)}
              placeholder="Tìm theo tên văn bản, tên tệp, nguồn"
              aria-label="Tìm tài liệu"
              className="pl-8"
            />
          </div>

          <ExtractJobsPanel groupId={groupId} onFinished={() => void load()} />

          {selection.count > 0 ? (
            <BulkToolbar
              count={selection.count}
              onClear={selection.clear}
              onDelete={startBulkDelete}
              onParse={startBulkParse}
              onEmbed={() => void bulkEmbed()}
              onDownload={(kind) => void bulkDownload(kind)}
              busy={bulkBusy}
            />
          ) : null}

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
            selection={selection}
          />

          {filtered.length > PAGE_SIZE ? (
            <nav aria-label="Phân trang" className="flex items-center justify-between gap-3 text-[13px] text-[var(--muted-foreground)]">
              <span>
                Trang {currentPage} / {pageCount} · {filtered.length} tài liệu
              </span>
              <div className="flex gap-2">
                <Button type="button" variant="outline" size="sm" disabled={currentPage <= 1} onClick={() => setPage(currentPage - 1)}>
                  Trước
                </Button>
                <Button type="button" variant="outline" size="sm" disabled={currentPage >= pageCount} onClick={() => setPage(currentPage + 1)}>
                  Sau
                </Button>
              </div>
            </nav>
          ) : null}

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
      ) : groupsError && groups.length === 0 ? null : (
        <KnowledgeGroupCards
          groups={groups}
          loading={groupsLoading}
          documents={items}
          onOpen={openGroup}
          onEdit={(group) => setGroupForm({ open: true, groupId: group.id })}
          onToggle={(group) => void toggleGroup(group)}
          onDelete={(group) => setDeletingGroup(group.id)}
          onCreate={() => setGroupForm({ open: true, groupId: null })}
        />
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

      <GroupFormDialog
        open={groupForm.open}
        groupId={groupForm.groupId}
        groups={groups}
        onOpenChange={(next) => !next && setGroupForm((prev) => ({ ...prev, open: false }))}
        onSaved={finishGroupSave}
      />
      <DeleteGroupDialog
        groupId={deletingGroup}
        onOpenChange={(next) => !next && setDeletingGroup(null)}
        onDeleted={finishGroupDelete}
      />

      <BulkDeleteDialog docs={bulkDeleting} onClose={() => setBulkDeleting(null)} onDone={finishBulkDelete} />
      <BulkParseDialog docs={bulkParsing} onClose={() => setBulkParsing(null)} onDone={finishBulkParse} />
    </div>
  );
}
