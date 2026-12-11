import { useEffect, useLayoutEffect, useMemo, useRef, useState } from "react";
import { AlertTriangle, Loader2, Pencil } from "lucide-react";
import { ErrorAlert, useMotionPresets } from "@/components/common";
import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { Textarea } from "@/components/ui/textarea";
import { notify } from "@/lib/notify";
import { renderMarkdownHtml } from "@/lib/markdown";
import { documents as documentsApi } from "@/api/admin";
import { errorMessage, errorStatus } from "@/api/errors";
import type { DocumentMarkdown } from "@/api/types";
import { clearChunkHighlight, highlightChunkText, scrollMarkIntoView } from "@/apps/admin/lib/chunkHighlight";

/** Skeleton tối thiểu của `documentsApi.markdown`: chỉ trường dùng ở đây để giữ nguyên hợp đồng API. */
type MarkdownState = Pick<DocumentMarkdown, "text" | "content_hash">;

/**
 * Bản Markdown đã trích xuất của tài liệu, render chứ không phải text thô.
 * Đây chính là nội dung bước chia đoạn đọc (`parsed_text`), nên dùng để đối chiếu với bản gốc.
 *
 * `highlightText` là văn bản của đoạn đang được trỏ ở nửa phải: pane tô vùng văn bản
 * tương ứng trong bản render rồi cuộn tới đó. Bỏ trỏ hoặc đổi đoạn thì dấu cũ được gỡ.
 */
export function DocumentMarkdownPane({
  documentId,
  highlightText,
  editable = false,
  onIndexed,
}: {
  documentId: string;
  highlightText?: string | null;
  /** Cho phép sửa nội dung rồi lập chỉ mục lại (tài liệu chưa bị thay thế). */
  editable?: boolean;
  /** Gọi sau khi lưu và chia đoạn lại xong để trang tải lại trạng thái, danh sách đoạn. */
  onIndexed?: () => void;
}) {
  const presets = useMotionPresets();
  const [markdown, setMarkdown] = useState<MarkdownState | null>(null);
  const [status, setStatus] = useState<"loading" | "ready" | "error">("loading");
  const [error, setError] = useState("");
  const [notFound, setNotFound] = useState(false);
  const [editing, setEditing] = useState(false);
  const [draft, setDraft] = useState("");
  const [confirming, setConfirming] = useState(false);
  const [saving, setSaving] = useState(false);
  const [saveError, setSaveError] = useState("");
  // Đã lưu nội dung mới nhưng chia đoạn lỗi: các đoạn cũ vẫn phục vụ sinh viên.
  const [unindexed, setUnindexed] = useState("");
  const scrollRef = useRef<HTMLDivElement | null>(null);
  const bodyRef = useRef<HTMLDivElement | null>(null);

  useEffect(() => {
    const controller = new AbortController();
    setStatus("loading");
    setError("");
    documentsApi
      .markdown(documentId, controller.signal)
      .then((data) => {
        if (controller.signal.aborted) return;
        setMarkdown({ text: data.text, content_hash: data.content_hash });
        setStatus("ready");
      })
      .catch((err: unknown) => {
        if (controller.signal.aborted) return;
        setError(errorMessage(err));
        setStatus("error");
      });
    return () => controller.abort();
  }, [documentId]);

  const html = useMemo(() => renderMarkdownHtml(markdown?.text ?? ""), [markdown]);

  const startEdit = () => {
    setDraft(markdown?.text ?? "");
    setSaveError("");
    setEditing(true);
  };

  const finishIndexed = () => {
    setEditing(false);
    setConfirming(false);
    setUnindexed("");
    notify.success("Đã lưu và lập chỉ mục lại tài liệu");
    onIndexed?.();
  };

  const reindex = async () => {
    setSaving(true);
    try {
      await documentsApi.chunk(documentId);
      finishIndexed();
    } catch (err) {
      setUnindexed(errorMessage(err));
    } finally {
      setSaving(false);
    }
  };

  const saveAndIndex = async () => {
    if (!markdown) return;
    setSaving(true);
    setSaveError("");
    let saved: DocumentMarkdown;
    try {
      saved = await documentsApi.saveMarkdown(documentId, draft, markdown.content_hash);
    } catch (err) {
      setConfirming(false);
      setSaveError(errorStatus(err) === 409 ? `${errorMessage(err)} Hãy tải lại trang rồi sửa lại.` : errorMessage(err));
      setSaving(false);
      return;
    }
    setMarkdown({ text: saved.text, content_hash: saved.content_hash });
    setConfirming(false);
    setEditing(false);
    try {
      await documentsApi.chunk(documentId);
      finishIndexed();
    } catch (err) {
      setUnindexed(errorMessage(err));
    } finally {
      setSaving(false);
    }
  };

  // Chạy sau khi DOM đã có bản render mới và trước khi trình duyệt vẽ, nên không
  // nháy vị trí cũ; cuộn là cuộn khung bên trong, không đẩy trang.
  useLayoutEffect(() => {
    const body = bodyRef.current;
    if (!body) return;
    clearChunkHighlight(body);
    setNotFound(false);
    if (!highlightText) return;

    const mark = highlightChunkText(body, highlightText);
    if (!mark) {
      setNotFound(true);
      return;
    }
    if (scrollRef.current) scrollMarkIntoView(scrollRef.current, mark, !presets.reduced);
  }, [highlightText, html, presets.reduced]);

  if (status === "error") {
    return (
      <div className="flex min-h-[500px] flex-1 flex-col items-center justify-center gap-2 rounded-lg border border-destructive/30 bg-destructive/5 px-6 text-center">
        <AlertTriangle className="size-6 text-destructive" aria-hidden="true" />
        <p className="text-sm font-medium">Không tải được bản Markdown</p>
        <p className="max-w-sm text-xs text-[var(--muted-foreground)]">{error}</p>
      </div>
    );
  }

  if (status === "loading" || !markdown) {
    return (
      <div
        aria-live="polite"
        data-testid="markdown-loading"
        className="grid min-h-[500px] flex-1 place-items-center gap-2 rounded-lg border bg-muted/20 text-sm text-[var(--muted-foreground)]"
      >
        <span className="flex items-center gap-2">
          <Loader2 className="size-4 animate-spin" aria-hidden="true" />
          Đang tải bản Markdown…
        </span>
      </div>
    );
  }

  return (
    <div className="flex min-h-[500px] flex-1 flex-col overflow-hidden rounded-lg border bg-muted/20">
      {editable ? (
        <div className="flex items-center justify-end gap-2 border-b px-4 py-2">
          {editing ? (
            <>
              <Button type="button" variant="outline" size="sm" disabled={saving} onClick={() => setEditing(false)}>
                Hủy
              </Button>
              <Button type="button" size="sm" disabled={saving || draft === markdown.text} onClick={() => setConfirming(true)}>
                Lưu và lập chỉ mục lại
              </Button>
            </>
          ) : (
            <Button type="button" variant="outline" size="sm" disabled={saving} onClick={startEdit}>
              <Pencil className="size-3.5" aria-hidden="true" />
              Sửa nội dung
            </Button>
          )}
        </div>
      ) : null}
      {saveError ? (
        <div className="border-b px-4 py-2">
          <ErrorAlert message={saveError} />
        </div>
      ) : null}
      {unindexed ? (
        <div className="space-y-2 border-b px-4 py-2" role="alert">
          <ErrorAlert
            message={`Đã lưu nội dung nhưng chưa lập chỉ mục; tài liệu ở trạng thái Chờ kiểm tra, các đoạn cũ vẫn đang dùng. ${unindexed}`}
          />
          <Button type="button" size="sm" disabled={saving} onClick={() => void reindex()}>
            {saving ? <Loader2 className="size-3.5 animate-spin" aria-hidden="true" /> : null}
            Thử lập chỉ mục
          </Button>
        </div>
      ) : null}
      {editing ? (
        <Textarea
          aria-label="Nội dung Markdown"
          value={draft}
          onChange={(event) => setDraft(event.target.value)}
          disabled={saving}
          spellCheck={false}
          className="min-h-[420px] flex-1 resize-y rounded-none border-0 font-mono text-[13px] leading-relaxed shadow-none focus-visible:ring-0"
        />
      ) : (
        <div ref={scrollRef} className="max-h-[70vh] flex-1 overflow-auto px-4 py-3">
          <div
            ref={bodyRef}
            className="prose text-[13px] leading-relaxed text-foreground/90"
            data-testid="markdown-body"
            dangerouslySetInnerHTML={{ __html: html }}
          />
        </div>
      )}
      <p className="border-t px-4 py-2 text-xs text-[var(--muted-foreground)]">
        {notFound
          ? "Không tìm thấy đoạn này trong bản trích xuất — tài liệu có thể đã đổi sau lần chia đoạn gần nhất."
          : "Markdown đã trích xuất từ tệp gốc — đây là nội dung bước chia đoạn đọc."}
      </p>

      <Dialog open={confirming} onOpenChange={(next) => !saving && setConfirming(next)}>
        <DialogContent>
          <DialogHeader>
            <DialogTitle>Lưu và lập chỉ mục lại?</DialogTitle>
            <DialogDescription>
              Tài liệu chuyển sang Chờ kiểm tra; các đoạn cũ vẫn phục vụ sinh viên cho tới khi chia đoạn lại xong. Chia
              đoạn lại nhúng lại toàn bộ đoạn của tài liệu nên có thể mất vài phút. Câu trả lời đệm của cả nhóm tri thức bị
              hủy.
            </DialogDescription>
          </DialogHeader>
          <DialogFooter>
            <Button type="button" variant="outline" disabled={saving} onClick={() => setConfirming(false)}>
              Hủy
            </Button>
            <Button type="button" disabled={saving} onClick={() => void saveAndIndex()}>
              {saving ? <Loader2 className="size-4 animate-spin" aria-hidden="true" /> : null}
              Lưu và lập chỉ mục lại
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </div>
  );
}
