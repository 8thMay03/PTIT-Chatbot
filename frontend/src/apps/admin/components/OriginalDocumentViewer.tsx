import { useEffect, useRef, useState } from "react";
import { AlertTriangle, Download, FileText, Loader2 } from "lucide-react";
import { cn } from "@/lib/utils";
import { documents as documentsApi } from "@/api/admin";

/** Định dạng trình duyệt tự hiển thị được trong iframe. DOCX thì không: nó bị tải về. */
const VIEWABLE = new Set(["pdf", "docx", "md", "txt"]);
const TEXT_TYPES = new Set(["md", "txt"]);
// Tệp người dùng tải lên có thể chứa liên kết javascript: — chỉ giữ giao thức an toàn.
const SAFE_HREF = /^(https?:|mailto:|#)/i;

function extensionOf(fileName: string | null | undefined): string {
  return (fileName ?? "").split(".").pop()?.toLowerCase() ?? "";
}

function neutralizeUnsafeLinks(root: HTMLElement): void {
  root.querySelectorAll("a[href]").forEach((node) => {
    const link = node as HTMLAnchorElement;
    const href = link.getAttribute("href") ?? "";
    if (!SAFE_HREF.test(href.trim())) {
      link.removeAttribute("href");
    } else if (!href.startsWith("#")) {
      link.target = "_blank";
      link.rel = "noopener noreferrer";
    }
  });
}

/** Trang DOCX có bề rộng cố định (khổ giấy): thu nhỏ cho vừa cột thay vì cuộn ngang. */
function fitDocxToWidth(container: HTMLElement): void {
  const wrapper = container.querySelector<HTMLElement>(".docx-wrapper");
  if (!wrapper) return;
  wrapper.style.zoom = "";
  const pages = Array.from(wrapper.querySelectorAll<HTMLElement>("section.docx"));
  if (pages.length === 0) return;
  const style = getComputedStyle(wrapper);
  const natural =
    Math.max(...pages.map((page) => page.offsetWidth)) +
    parseFloat(style.paddingLeft || "0") +
    parseFloat(style.paddingRight || "0");
  const available = container.clientWidth;
  if (natural > available && available > 0) wrapper.style.zoom = String(available / natural);
}

/**
 * Hiển thị tệp gốc của tài liệu: PDF bằng trình xem của trình duyệt, DOCX render thành trang,
 * MD/TXT là văn bản thô. Nhúng DOCX vào iframe thì trình duyệt tải tệp về thay vì hiển thị,
 * nên phải render phía client.
 */
export function OriginalDocumentViewer({
  documentId,
  fileName,
  className,
}: {
  documentId: string;
  fileName: string | null;
  className?: string;
}) {
  const type = extensionOf(fileName);
  const supported = VIEWABLE.has(type);
  const [status, setStatus] = useState<"loading" | "ready" | "error">("loading");
  const [errorMessage, setErrorMessage] = useState("");
  const [text, setText] = useState<string | null>(null);
  const docxRef = useRef<HTMLDivElement>(null);

  const inlineUrl = documentsApi.fileUrl(documentId);

  useEffect(() => {
    if (!supported) return undefined;
    const controller = new AbortController();
    setStatus("loading");
    setErrorMessage("");
    setText(null);

    (async () => {
      const response = await fetch(inlineUrl, { signal: controller.signal, credentials: "include" });
      if (!response.ok) {
        throw new Error(
          response.status === 404
            ? "Tệp nguồn không còn trên máy chủ."
            : `Không tải được tệp gốc (mã ${response.status}).`
        );
      }

      if (type === "pdf") {
        // Chỉ cần biết tệp còn trên máy chủ; iframe tự tải và hiển thị.
        await response.body?.cancel();
      } else if (TEXT_TYPES.has(type)) {
        const content = await response.text();
        if (controller.signal.aborted) return;
        setText(content);
      } else {
        const data = await response.arrayBuffer();
        const { renderAsync } = await import("docx-preview");
        const container = docxRef.current;
        if (controller.signal.aborted || !container) return;
        // Render vào phần tử mới: lượt render cũ chưa xong chỉ ghi vào nút đã bị gỡ.
        const target = document.createElement("div");
        container.replaceChildren(target);
        await renderAsync(data, target, target, {
          // altChunk được render thành iframe srcdoc cùng origin, có thể chạy script trong tệp.
          renderAltChunks: false,
          breakPages: true,
        });
        if (controller.signal.aborted) return;
        neutralizeUnsafeLinks(target);
        fitDocxToWidth(container);
      }
      if (!controller.signal.aborted) setStatus("ready");
    })().catch((err: unknown) => {
      if (controller.signal.aborted) return;
      setErrorMessage(err instanceof Error && err.message ? err.message : "Không hiển thị được tệp gốc.");
      setStatus("error");
    });

    return () => controller.abort();
  }, [inlineUrl, type, supported]);

  // Cột co giãn theo cửa sổ: tính lại tỉ lệ thu nhỏ của trang DOCX khi bề rộng đổi.
  useEffect(() => {
    const container = docxRef.current;
    if (type !== "docx" || status !== "ready" || !container) return undefined;
    let lastWidth = container.clientWidth;
    const observer = new ResizeObserver(() => {
      if (container.clientWidth === lastWidth) return;
      lastWidth = container.clientWidth;
      fitDocxToWidth(container);
    });
    observer.observe(container);
    return () => observer.disconnect();
  }, [type, status]);

  if (!supported) {
    return (
      <div className="flex flex-col items-center gap-2 rounded-lg border border-dashed py-10 text-center">
        <FileText className="size-6 text-[var(--muted-foreground)]" aria-hidden="true" />
        <p className="text-sm font-medium">Chưa xem trực tiếp được định dạng này</p>
        <a
          href={documentsApi.downloadUrl(documentId)}
          className="inline-flex items-center gap-1.5 text-xs font-medium text-[var(--primary)] hover:underline"
        >
          <Download className="size-3.5" aria-hidden="true" />
          Tải xuống
        </a>
      </div>
    );
  }

  return (
    <div className={cn("relative flex min-h-[500px] flex-1 flex-col", className)}>
      {status === "loading" ? (
        <div
          aria-live="polite"
          data-testid="original-loading"
          className="absolute inset-0 grid place-items-center gap-2 rounded-lg border bg-muted/20 text-sm text-[var(--muted-foreground)]"
        >
          <span className="flex items-center gap-2">
            <Loader2 className="size-4 animate-spin" aria-hidden="true" />
            Đang tải bản gốc…
          </span>
        </div>
      ) : null}

      {status === "error" ? (
        <div className="flex min-h-[500px] flex-1 flex-col items-center justify-center gap-2 rounded-lg border border-destructive/30 bg-destructive/5 px-6 text-center">
          <AlertTriangle className="size-6 text-destructive" aria-hidden="true" />
          <p className="text-sm font-medium">Không mở được bản gốc</p>
          <p className="max-w-sm text-xs text-[var(--muted-foreground)]">{errorMessage}</p>
          <a
            href={documentsApi.downloadUrl(documentId)}
            className="inline-flex items-center gap-1.5 text-xs font-medium text-[var(--primary)] hover:underline"
          >
            <Download className="size-3.5" aria-hidden="true" />
            Tải xuống
          </a>
        </div>
      ) : null}

      {type === "pdf" && status === "ready" ? (
        <iframe
          className="min-h-[500px] w-full flex-1 rounded-lg border bg-muted/20"
          title="Bản gốc của tài liệu"
          src={inlineUrl}
        />
      ) : null}

      {text !== null && status === "ready" ? (
        <pre className="min-h-[500px] max-h-[70vh] flex-1 overflow-auto rounded-lg border bg-muted/20 p-4 text-[13px] leading-relaxed whitespace-pre-wrap">
          {text}
        </pre>
      ) : null}

      {type === "docx" ? (
        <div
          ref={docxRef}
          className="min-h-[500px] max-h-[70vh] flex-1 overflow-auto rounded-lg border bg-muted/20 p-2"
          hidden={status === "error"}
        />
      ) : null}
    </div>
  );
}
