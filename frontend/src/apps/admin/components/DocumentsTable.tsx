import { useEffect, useRef, useState } from "react";
import {
  Check,
  Download,
  Eye,
  FileDown,
  FilePen,
  FileScan,
  FolderInput,
  Loader2,
  MoreHorizontal,
  Pencil,
  RefreshCw,
  Trash2,
  Upload,
  X,
} from "lucide-react";
import { AnimatePresence, motion } from "motion/react";
import { cn } from "@/lib/utils";
import { notify } from "@/lib/notify";
import { EmptyState, GroupBadge, StatusBadge, useMotionPresets } from "@/components/common";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";
import { Input } from "@/components/ui/input";
import { Skeleton } from "@/components/ui/skeleton";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { documents as documentsApi } from "@/api/admin";
import { errorMessage } from "@/api/errors";
import type { DocumentItem } from "@/api/types";
import { audienceText, formatDay, markdownFileName } from "@/apps/admin/lib/format";
import { navigate, paths } from "@/apps/admin/lib/nav";
import type { DocumentSelection } from "@/apps/admin/hooks/useDocumentSelection";

export interface InlineEdit {
  title: string;
  issued: string;
}

/** Tài liệu còn sửa/xóa được: bản đã bị thay thế và bản chưa trích xuất chỉ xem, parse hoặc xóa. */
const canEdit = (doc: DocumentItem) => doc.status === "active" || doc.status === "needs_review";

/** Còn parse được: bản đã xóa hoặc đã bị thay thế thì không. */
const canParse = (doc: DocumentItem) => doc.status !== "superseded";

/** Ô tích của bảng; `mixed` vẽ dấu gạch ngang cho trạng thái chọn một phần. */
function SelectionCheckbox({
  checked,
  mixed = false,
  disabled = false,
  label,
  onChange,
}: {
  checked: boolean;
  mixed?: boolean;
  disabled?: boolean;
  label: string;
  onChange: () => void;
}) {
  return (
    <input
      type="checkbox"
      aria-label={label}
      aria-checked={mixed ? "mixed" : checked}
      checked={checked}
      disabled={disabled}
      ref={(node) => {
        if (node) node.indeterminate = mixed;
      }}
      onClick={(event) => event.stopPropagation()}
      onChange={onChange}
      className="size-4 cursor-pointer rounded border-[var(--input)] accent-[var(--primary)] disabled:cursor-not-allowed disabled:opacity-50"
    />
  );
}

export function DocumentsTable({
  items,
  rows,
  status,
  group,
  groupName,
  error,
  onOpen,
  onEdit,
  onVersion,
  onDelete,
  onMove,
  onInlineSave,
  onUpload,
  onParse,
  selection,
}: {
  items: DocumentItem[] | null;
  rows: DocumentItem[];
  status: string;
  group: string;
  groupName: Map<string, string>;
  error: string;
  onOpen: (doc: DocumentItem) => void;
  /** Mở sheet sửa đầy đủ (nguồn, đối tượng áp dụng, ngày hết hạn…). */
  onEdit: (doc: DocumentItem) => void;
  onVersion: (doc: DocumentItem) => void;
  onDelete: (doc: DocumentItem) => void;
  /** Thiếu khi nhóm hiện tại là nhóm duy nhất. */
  onMove?: (doc: DocumentItem) => void;
  /** Lưu nhanh tên văn bản và ngày ban hành; ném lỗi để hàng ở lại chế độ sửa. */
  onInlineSave: (doc: DocumentItem, value: InlineEdit) => Promise<void>;
  /** Nút tải lên trong khung rỗng, để nhóm mới chưa có tài liệu vẫn nạp được. */
  onUpload?: () => void;
  /** Mở hộp thoại chọn bộ trích xuất cho tài liệu chưa parse. */
  onParse: (doc: DocumentItem) => void;
  /** Lựa chọn hàng loạt theo các hàng đang hiển thị (đã lọc). */
  selection: DocumentSelection;
}) {
  const presets = useMotionPresets();
  const [editingId, setEditingId] = useState<string | null>(null);
  const [draft, setDraft] = useState<InlineEdit>({ title: "", issued: "" });
  const [saving, setSaving] = useState(false);
  const [inlineError, setInlineError] = useState("");
  const titleRef = useRef<HTMLInputElement>(null);

  useEffect(() => {
    if (editingId) titleRef.current?.focus();
  }, [editingId]);

  // Danh sách đổi (đổi lọc, tải lại) thì bỏ bản nháp đang sửa.
  useEffect(() => {
    setEditingId(null);
    setInlineError("");
  }, [status, group]);

  const startEdit = (doc: DocumentItem) => {
    setEditingId(doc.id);
    setDraft({ title: doc.title || doc.file_name, issued: doc.issued_date ?? "" });
    setInlineError("");
  };

  const save = async (doc: DocumentItem) => {
    if (!draft.title.trim()) {
      setInlineError("Tên văn bản không được để trống");
      return;
    }
    if (!draft.issued) {
      setInlineError("Chọn ngày ban hành");
      return;
    }
    setSaving(true);
    setInlineError("");
    try {
      await onInlineSave(doc, { title: draft.title.trim(), issued: draft.issued });
      setEditingId(null);
    } catch (err) {
      setInlineError(err instanceof Error ? err.message : "Không lưu được thay đổi");
    } finally {
      setSaving(false);
    }
  };

  /**
   * Tải tệp của tài liệu về máy. Dùng blob + object URL thay vì link trực tiếp để lỗi 409/404
   * hiện thành thông báo thay vì mở một tab trắng.
   */
  const downloadFile = async (doc: DocumentItem, kind: "original" | "markdown") => {
    try {
      const blob = kind === "markdown" ? await documentsApi.markdownFile(doc.id) : await documentsApi.fileBlob(doc.id);
      const url = URL.createObjectURL(blob);
      const link = document.createElement("a");
      link.href = url;
      link.download = kind === "markdown" ? markdownFileName(doc) : doc.file_name || `${doc.id}.bin`;
      link.click();
      URL.revokeObjectURL(url);
    } catch (err) {
      notify.error(
        kind === "markdown" ? "Không tải được bản Markdown" : "Không tải được tệp gốc",
        errorMessage(err)
      );
    }
  };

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
                <TableHead className="w-10 px-4">
                  <SelectionCheckbox
                    label="Chọn tất cả tài liệu đang hiển thị"
                    checked={selection.headerState === "all"}
                    mixed={selection.headerState === "some"}
                    disabled={!selection.canSelectAll}
                    onChange={selection.toggleAll}
                  />
                </TableHead>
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
                    <TableCell colSpan={9} className="px-4 py-3">
                      <Skeleton className="h-5 w-full" />
                    </TableCell>
                  </TableRow>
                ))
              ) : rows.length > 0 ? (
                rows.map((doc, index) => {
                  const subInfo =
                    doc.is_scanned && doc.status === "needs_review"
                      ? `${doc.file_name} · bản scan`
                      : !doc.parsed_at
                        ? `${doc.file_name} · chưa trích xuất`
                        : doc.is_scanned
                          ? `${doc.file_name} · bản scan · ${doc.chunk_count} đoạn`
                          : `${doc.file_name} · ${doc.chunk_count} đoạn`;
                  const editing = editingId === doc.id;
                  const checked = selection.isSelected(doc.id);
                  return (
                    <motion.tr
                      key={doc.id}
                      initial={presets.reduced ? { opacity: 0 } : { opacity: 0, y: 6 }}
                      animate={{ opacity: 1, y: 0 }}
                      transition={{
                        duration: presets.reduced ? 0.08 : 0.22,
                        delay: presets.reduced ? 0 : Math.min(index, 10) * 0.07,
                      }}
                      onClick={() => !editing && onOpen(doc)}
                      className={cn(
                        "border-b border-[var(--border-subtle)] transition-colors last:border-b-0 hover:bg-[var(--background)]",
                        !editing && "cursor-pointer",
                        checked && "bg-[var(--muted)]/50",
                        doc.status === "superseded" && "opacity-75"
                      )}
                    >
                      <TableCell className="px-4 py-3">
                        <SelectionCheckbox
                          label={`Chọn tài liệu ${doc.title || doc.file_name}`}
                          checked={checked}
                          onChange={() => selection.toggle(doc.id)}
                        />
                      </TableCell>
                      <TableCell className="px-4 py-3">
                        {editing ? (
                          <div className="space-y-1">
                            <Input
                              ref={titleRef}
                              value={draft.title}
                              maxLength={500}
                              aria-label="Tên văn bản"
                              disabled={saving}
                              onClick={(event) => event.stopPropagation()}
                              onChange={(event) => setDraft((prev) => ({ ...prev, title: event.target.value }))}
                              onKeyDown={(event) => {
                                if (event.key === "Escape") setEditingId(null);
                                if (event.key === "Enter") void save(doc);
                              }}
                              className="h-8 text-[13px]"
                            />
                            <div className="text-xs leading-4 text-[var(--muted-foreground)]">{doc.file_name}</div>
                            {inlineError ? (
                              <p className="text-xs text-destructive" role="alert">
                                {inlineError}
                              </p>
                            ) : null}
                          </div>
                        ) : (
                          <>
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
                          </>
                        )}
                      </TableCell>
                      <TableCell className="px-4 py-3">
                        <GroupBadge name={doc.dataset_id ? groupName.get(doc.dataset_id) : null} />
                      </TableCell>
                      <TableCell className="px-4 py-3 text-sm text-[var(--muted-foreground)]">
                        {editing ? (
                          <Input
                            type="date"
                            value={draft.issued}
                            aria-label="Ngày ban hành"
                            disabled={saving}
                            onClick={(event) => event.stopPropagation()}
                            onChange={(event) => setDraft((prev) => ({ ...prev, issued: event.target.value }))}
                            className="h-8 w-[136px] text-[13px]"
                          />
                        ) : (
                          formatDay(doc.issued_date)
                        )}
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
                        {editing ? (
                          <div className="flex items-center justify-end gap-1">
                            <Button
                              type="button"
                              size="icon-sm"
                              variant="ghost"
                              aria-label="Lưu thay đổi"
                              disabled={saving}
                              onClick={() => void save(doc)}
                            >
                              {saving ? (
                                <Loader2 className="size-4 animate-spin" aria-hidden="true" />
                              ) : (
                                <Check className="size-4" aria-hidden="true" />
                              )}
                            </Button>
                            <Button
                              type="button"
                              size="icon-sm"
                              variant="ghost"
                              aria-label="Hủy sửa"
                              disabled={saving}
                              onClick={() => setEditingId(null)}
                            >
                              <X className="size-4" aria-hidden="true" />
                            </Button>
                          </div>
                        ) : (
                          <div className="flex items-center justify-end gap-1">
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
                            ) : null}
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
                                <DropdownMenuItem onClick={() => onOpen(doc)}>
                                  <Eye className="size-4" aria-hidden="true" />
                                  Xem chi tiết
                                </DropdownMenuItem>
                                {canParse(doc) ? (
                                  <DropdownMenuItem onClick={() => onParse(doc)}>
                                    <FileScan className="size-4" aria-hidden="true" />
                                    Trích xuất tài liệu
                                  </DropdownMenuItem>
                                ) : null}
                                <DropdownMenuItem
                                  disabled={!doc.parsed_at}
                                  title={doc.parsed_at ? "Tải bản Markdown đã trích xuất (.md)" : "Chưa có bản Markdown; hãy trích xuất lại tài liệu trước."}
                                  onClick={() => void downloadFile(doc, "markdown")}
                                >
                                  <FileDown className="size-4" aria-hidden="true" />
                                  Tải Markdown
                                </DropdownMenuItem>
                                <DropdownMenuItem
                                  title="Tải tệp gốc đã tải lên"
                                  onClick={() => void downloadFile(doc, "original")}
                                >
                                  <Download className="size-4" aria-hidden="true" />
                                  Tải tài liệu gốc
                                </DropdownMenuItem>
                                {canEdit(doc) ? (
                                  <>
                                    <DropdownMenuItem onClick={() => startEdit(doc)}>
                                      <Pencil className="size-4" aria-hidden="true" />
                                      Sửa nhanh
                                    </DropdownMenuItem>
                                    <DropdownMenuItem onClick={() => onEdit(doc)}>
                                      <FilePen className="size-4" aria-hidden="true" />
                                      Sửa thông tin…
                                    </DropdownMenuItem>
                                    {onMove ? (
                                      <DropdownMenuItem onClick={() => onMove(doc)}>
                                        <FolderInput className="size-4" aria-hidden="true" />
                                        Chuyển nhóm…
                                      </DropdownMenuItem>
                                    ) : null}
                                    <DropdownMenuItem onClick={() => onVersion(doc)}>
                                      <RefreshCw className="size-4" aria-hidden="true" />
                                      Cập nhật phiên bản…
                                    </DropdownMenuItem>
                                  </>
                                ) : null}
                                {doc.status !== "superseded" ? (
                                  <>
                                    <DropdownMenuSeparator />
                                    <DropdownMenuItem variant="destructive" onClick={() => onDelete(doc)}>
                                      <Trash2 className="size-4" aria-hidden="true" />
                                      Xóa tài liệu…
                                    </DropdownMenuItem>
                                  </>
                                ) : null}
                              </DropdownMenuContent>
                            </DropdownMenu>
                          </div>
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
          title={status === "all" ? "Chưa có tài liệu" : "Không có tài liệu ở trạng thái này"}
          description={
            status === "all"
              ? "Hãy tải lên tài liệu tri thức cho nhóm này."
              : "Thử chọn bộ lọc khác để xem tài liệu của nhóm."
          }
          action={
            status === "all" && onUpload ? (
              <Button type="button" size="sm" variant="outline" onClick={onUpload}>
                <Upload className="size-4" aria-hidden="true" />
                Tải lên tài liệu
              </Button>
            ) : undefined
          }
          className="border-0 bg-transparent"
        />
      ) : null}
    </Card>
  );
}
