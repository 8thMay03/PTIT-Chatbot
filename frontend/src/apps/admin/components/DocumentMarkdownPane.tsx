import { useEffect, useMemo, useState } from "react";
import { AlertTriangle, Download, Loader2 } from "lucide-react";
import { renderMarkdownHtml } from "@/lib/markdown";
import { documents as documentsApi } from "@/api/admin";
import { errorMessage } from "@/api/errors";
import type { DocumentMarkdown } from "@/api/types";

/** Skeleton tối thiểu của `documentsApi.markdown`: chỉ trường dùng ở đây để giữ nguyên hợp đồng API. */
type MarkdownState = Pick<DocumentMarkdown, "text" | "content_hash">;

/**
 * Bản Markdown đã trích xuất của tài liệu, render chứ không phải text thô.
 * Đây chính là nội dung bước chia đoạn đọc (`parsed_text`), nên dùng để đối chiếu với bản gốc.
 */
export function DocumentMarkdownPane({ documentId }: { documentId: string }) {
  const [markdown, setMarkdown] = useState<MarkdownState | null>(null);
  const [status, setStatus] = useState<"loading" | "ready" | "error">("loading");
  const [error, setError] = useState("");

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
      <div className="max-h-[70vh] flex-1 overflow-auto px-4 py-3">
        <div
          className="prose text-[13px] leading-relaxed text-foreground/90"
          data-testid="markdown-body"
          dangerouslySetInnerHTML={{ __html: html }}
        />
      </div>
      <div className="flex flex-wrap items-center justify-between gap-2 border-t px-4 py-2">
        <p className="text-xs text-[var(--muted-foreground)]">
          Markdown đã trích xuất từ tệp gốc — đây là nội dung bước chia đoạn đọc.
        </p>
        <a
          href={documentsApi.markdownDownloadUrl(documentId)}
          download
          className="inline-flex shrink-0 items-center gap-1.5 text-xs font-medium text-[var(--primary)] hover:underline"
        >
          <Download className="size-3.5" aria-hidden="true" />
          Tải Markdown
        </a>
      </div>
    </div>
  );
}
