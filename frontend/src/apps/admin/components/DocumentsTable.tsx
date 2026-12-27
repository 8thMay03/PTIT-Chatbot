import { Fragment, useEffect, useRef, useState } from "react";
import {
  Check,
  Download,
  FileDown,
  FilePen,
  FileScan,
  FileUp,
  FolderInput,
  Loader2,
  MoreHorizontal,
  Pencil,
  Trash2,
  Upload,
  X,
  type LucideIcon,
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
import { Tooltip, TooltipContent, TooltipTrigger } from "@/components/ui/tooltip";
import { documents as documentsApi } from "@/api/admin";
import { errorMessage } from "@/api/errors";
import type { DocumentItem } from "@/api/types";
import { audienceText, formatDay, markdownFileName } from "@/apps/admin/lib/format";
import { navigate, paths } from "@/apps/admin/lib/nav";
import type { DocumentSelection } from "@/apps/admin/hooks/useDocumentSelection";
import { useMediaQuery } from "@/apps/admin/hooks/useMediaQuery";

export interface InlineEdit {
  title: string;
  issued: string;
}

/** Tài liệu còn sửa/xóa được: bản đã bị thay thế và bản chưa trích xuất chỉ xem, parse hoặc xóa. */
const canEdit = (doc: DocumentItem) => doc.status === "active" || doc.status === "needs_review";

/** Còn trích xuất được: bản đã bị thay thế thì không. */
const canParse = (doc: DocumentItem) => doc.status !== "superseded";

const SUPERSEDED_REASON = "Tài liệu đã bị thay thế; chỉ xem được.";

/** Lý do không sửa được tài liệu (sửa nhanh, sửa thông tin, phiên bản, chuyển nhóm); `null` khi sửa được. */
const editLock = (doc: DocumentItem) =>
  canEdit(doc) ? null : doc.status === "superseded" ? SUPERSEDED_REASON : "Tài liệu chưa trích xuất xong; chưa sửa được.";

/**
 * Có chuột và đủ rộng: thao tác hay dùng nổi đè lên mép phải hàng khi rê chuột. Màn cảm ứng hoặc hẹp
 * thì gộp vào menu ⋯.
 */
const HOVER_QUERY = "(hover: hover) and (min-width: 1024px)";

/** ✎ cạnh tên chỉ hiện khi rê chuột hoặc focus trong hàng; màn cảm ứng (không có hover) luôn hiện. */
const REVEAL =
  "opacity-0 transition-opacity group-hover/row:opacity-100 group-focus-within/row:opacity-100 [@media(hover:none)]:opacity-100";

/**
 * Dải nút nổi: không chiếm bề rộng cột, đè tạm lên cột Trạng thái khi rê chuột; nền và bóng trùng màu hàng
 * đang rê. Ẩn thì bỏ cả pointer-events để không chặn bấm vào nội dung bên dưới.
 */
const HOVER_BAR =
  "pointer-events-none absolute top-1/2 right-[52px] flex -translate-y-1/2 items-center rounded-[var(--v2-radius)] bg-[var(--background)] pl-1 opacity-0 shadow-[-20px_0_12px_-6px_var(--background)] transition-opacity group-hover/row:pointer-events-auto group-hover/row:opacity-100 group-focus-within/row:pointer-events-auto group-focus-within/row:opacity-100";

interface RowAction {
  /** Nhãn của nút (aria-label, tooltip) và của mục menu. */
  label: string;
  icon: LucideIcon;
  run: () => void;
  /** Mở hộp thoại: mục menu thêm dấu "…". */
  dialog?: boolean;
  /** Lý do không dùng được; có thì nút làm mờ và tooltip nói lý do. */
  blocked?: string | null;
  destructive?: boolean;
}

/** Nút biểu tượng kèm tooltip. Bị chặn thì vẫn focus và rê chuột được để đọc lý do, nhưng bấm không làm gì. */
function IconAction({ action, className }: { action: RowAction; className?: string }) {
  const Icon = action.icon;
  const blocked = Boolean(action.blocked);
  return (
    <Tooltip>
      <TooltipTrigger asChild>
        <button
          type="button"
          aria-label={action.label}
          aria-disabled={blocked || undefined}
          onClick={(event) => {
            event.stopPropagation();
            if (!blocked) action.run();
          }}
          className={cn(
            "grid size-8 shrink-0 place-items-center rounded-[var(--v2-radius)] text-[var(--muted-foreground)] outline-none hover:bg-[var(--muted)] hover:text-[var(--foreground)] focus-visible:ring-[3px] focus-visible:ring-ring/50",
            action.destructive && "hover:bg-destructive/10 hover:text-destructive",
            "aria-disabled:cursor-not-allowed aria-disabled:opacity-40 aria-disabled:hover:bg-transparent aria-disabled:hover:text-[var(--muted-foreground)]",
            className
          )}
        >
          <Icon className="size-4" aria-hidden="true" />
        </button>
      </TooltipTrigger>
      <TooltipContent>{action.blocked ?? action.label}</TooltipContent>
    </Tooltip>
  );
}

function ActionMenuItem({ action }: { action: RowAction }) {
  const Icon = action.icon;
  return (
    <DropdownMenuItem
      variant={action.destructive ? "destructive" : "default"}
      disabled={Boolean(action.blocked)}
      title={action.blocked ?? undefined}
      onClick={action.run}
    >
      <Icon className="size-4" aria-hidden="true" />
      {action.dialog ? `${action.label}…` : action.label}
    </DropdownMenuItem>
  );
}

/** Các nhóm mục menu, ngăn bằng vạch kẻ; nhóm rỗng bị bỏ. */
function ActionMenuGroups({ groups }: { groups: RowAction[][] }) {
  return groups
    .filter((group) => group.length > 0)
    .map((group, index) => (
      <Fragment key={index}>
        {index > 0 ? <DropdownMenuSeparator /> : null}
        {group.map((action) => (
          <ActionMenuItem key={action.label} action={action} />
        ))}
      </Fragment>
    ));
}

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
  const hoverBar = useMediaQuery(HOVER_QUERY);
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

  /** Thao tác của một hàng: hay dùng (dải nút nổi khi rê chuột) và ít dùng (luôn ở menu ⋯). */
  const rowActions = (doc: DocumentItem) => {
    const locked = editLock(doc);
    const edit: RowAction = { label: "Sửa thông tin", icon: FilePen, run: () => onEdit(doc), dialog: true, blocked: locked };
    const version: RowAction = {
      label: "Cập nhật phiên bản",
      icon: FileUp,
      run: () => onVersion(doc),
      dialog: true,
      blocked: locked,
    };
    const original: RowAction = { label: "Tải tài liệu gốc", icon: Download, run: () => void downloadFile(doc, "original") };
    const markdown: RowAction = {
      label: "Tải Markdown",
      icon: FileDown,
      run: () => void downloadFile(doc, "markdown"),
      blocked: doc.parsed_at ? null : "Chưa có bản Markdown; hãy trích xuất tài liệu trước.",
    };
    const remove: RowAction = {
      label: "Xóa tài liệu",
      icon: Trash2,
      run: () => onDelete(doc),
      dialog: true,
      blocked: doc.status === "superseded" ? SUPERSEDED_REASON : null,
      destructive: true,
    };
    const move: RowAction | null = onMove
      ? { label: "Chuyển nhóm", icon: FolderInput, run: () => onMove(doc), dialog: true, blocked: locked }
      : null;
    // Bản chưa trích xuất đã có nút chính [Trích xuất] trên hàng.
    const reparse: RowAction | null = doc.parsed_at
      ? {
          label: "Trích xuất lại",
          icon: FileScan,
          run: () => onParse(doc),
          dialog: true,
          blocked: canParse(doc) ? null : SUPERSEDED_REASON,
        }
      : null;
    return {
      inline: [[edit, version], [original, markdown], [remove]],
      extra: [move, reparse].filter((action): action is RowAction => action !== null),
    };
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
                <TableHead className="w-px px-4">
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
                  const actions = rowActions(doc);
                  const menuGroups = hoverBar ? [actions.extra] : [...actions.inline.slice(0, 2), actions.extra, actions.inline[2]];
                  const menuEmpty = menuGroups.every((group) => group.every((action) => action.blocked));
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
                        "group/row border-b border-[var(--border-subtle)] transition-colors last:border-b-0 focus-within:bg-[var(--background)] hover:bg-[var(--background)]",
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
                            <div className="flex items-center gap-1">
                              <a
                                href={doc.status === "needs_review" ? paths.review(doc.id) : paths.document(doc.id)}
                                onClick={(event) => {
                                  event.preventDefault();
                                  event.stopPropagation();
                                  onOpen(doc);
                                }}
                                className="min-w-0 font-medium text-[var(--foreground)] hover:underline"
                              >
                                {doc.title || doc.file_name}
                              </a>
                              <IconAction
                                action={{ label: "Sửa nhanh", icon: Pencil, run: () => startEdit(doc), blocked: editLock(doc) }}
                                className={cn(REVEAL, "size-6 [&_svg]:size-3.5")}
                              />
                            </div>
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
                      <TableCell className="relative px-4 py-3 text-right" onClick={(e) => e.stopPropagation()}>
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
                            ) : !doc.parsed_at && canParse(doc) ? (
                              <Button
                                type="button"
                                variant="outline"
                                size="sm"
                                onClick={() => onParse(doc)}
                                className="h-8 rounded-[var(--v2-radius)] border-[var(--input)] text-[13px]"
                              >
                                Trích xuất
                              </Button>
                            ) : null}
                            {hoverBar ? (
                              <div className={HOVER_BAR}>
                                {actions.inline.map((group, index) => (
                                  <Fragment key={index}>
                                    {index > 0 ? (
                                      <span className="mx-1 h-4 w-px bg-[var(--border-subtle)]" aria-hidden="true" />
                                    ) : null}
                                    {group.map((action) => (
                                      <IconAction key={action.label} action={action} />
                                    ))}
                                  </Fragment>
                                ))}
                              </div>
                            ) : null}
                            {menuEmpty ? (
                              <IconAction
                                action={{
                                  label: "Thao tác",
                                  icon: MoreHorizontal,
                                  run: () => undefined,
                                  blocked: "Không còn thao tác nào khác cho tài liệu này.",
                                }}
                              />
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
                                  <ActionMenuGroups groups={menuGroups} />
                                </DropdownMenuContent>
                              </DropdownMenu>
                            )}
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
