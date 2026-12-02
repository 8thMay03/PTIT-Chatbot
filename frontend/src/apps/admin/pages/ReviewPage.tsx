import { useEffect, useState } from "react";
import { AlertCircle, Check, Loader2 } from "lucide-react";
import { motion } from "motion/react";
import { useMotionPresets } from "@/components/common";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardFooter, CardHeader, CardTitle } from "@/components/ui/card";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import { notify } from "@/lib/notify";
import { documents as documentsApi } from "@/api/admin";
import { errorMessage } from "@/api/errors";
import type { DocumentMarkdown, DocumentMetadata } from "@/api/types";
import { formatIndexFailure } from "@/apps/admin/lib/ingest";
import { navigate, paths } from "@/apps/admin/lib/nav";
import { Crumb } from "@/apps/admin/components/Crumb";
import { StatusTag } from "@/apps/admin/components/StatusTag";

/** A5: kiểm tra, sửa và xác nhận nội dung trích xuất trước khi chia đoạn (UC07 3a, bước C). */
export function ReviewPage({ id, replaces }: { id: string; replaces: string | null }) {
  const presets = useMotionPresets();
  const [meta, setMeta] = useState<DocumentMetadata | null>(null);
  const [markdown, setMarkdown] = useState<DocumentMarkdown | null>(null);
  const [text, setText] = useState("");
  const [error, setError] = useState("");
  const [confirmFailed, setConfirmFailed] = useState(false);
  const [chunkDone, setChunkDone] = useState(false);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    const controller = new AbortController();
    Promise.all([documentsApi.metadata(id, controller.signal), documentsApi.markdown(id, controller.signal)])
      .then(([m, md]) => {
        setMeta(m);
        if (m.status === "active") setChunkDone(true);
        setMarkdown(md);
        setText(md.text);
      })
      .catch((err) => {
        if (!controller.signal.aborted) setError(errorMessage(err));
      });
    return () => controller.abort();
  }, [id]);

  const isAlreadyChunked = chunkDone || meta?.status === "active";

  const confirm = async () => {
    if (!markdown) return;
    setBusy(true);
    setError("");
    try {
      if (!isAlreadyChunked) {
        if (text !== markdown.text) {
          const saved = await documentsApi.saveMarkdown(id, text, markdown.content_hash);
          if (saved) setMarkdown(saved);
        }
        const chunked = await documentsApi.chunk(id);
        setChunkDone(true);
        setMeta((prev) => (prev ? { ...prev, status: chunked?.status ?? "active" } : prev));
      }
      // Bản mới của UC08 cần kiểm tra: xác nhận xong mới thay bản cũ (bước 6).
      if (replaces) await documentsApi.supersede(replaces, id);
      notify.success("Đã xác nhận và lập chỉ mục tài liệu");
      navigate(paths.document(id));
    } catch (err) {
      const msg = errorMessage(err);
      setError(msg);
      setConfirmFailed(true);
      notify.error("Xác nhận nội dung thất bại", msg);
    } finally {
      setBusy(false);
    }
  };

  const title = meta?.title || meta?.file_name || "";
  const canConfirm = Boolean(markdown) && (meta?.status === "needs_review" || (Boolean(replaces) && isAlreadyChunked));
  return (
    <motion.div {...presets.fade} className="space-y-5">
      <div className="space-y-2">
        <Crumb items={[{ label: "Tài liệu tri thức", path: paths.documents }, { label: title || "Kiểm tra" }]} />
        <div className="flex flex-wrap items-center justify-between gap-4">
          <div className="flex flex-wrap items-center gap-3">
            <h1 className="text-[22px] font-semibold tracking-[-0.02em] text-foreground">Kiểm tra nội dung trích xuất</h1>
            {meta ? <StatusTag status={meta.status} /> : null}
          </div>
          <Button type="button" onClick={confirm} disabled={busy || !canConfirm}>
            {busy ? <Loader2 className="size-4 animate-spin" aria-hidden="true" /> : <Check className="size-4" aria-hidden="true" />}
            {busy
              ? isAlreadyChunked
                ? "Đang thay thế bản cũ…"
                : "Đang chia đoạn và lập chỉ mục…"
              : confirmFailed
                ? "Thử lại"
                : "Xác nhận nội dung"}
          </Button>
        </div>
      </div>

      {busy ? (
        <div
          className="flex items-start gap-2.5 rounded-lg border border-amber-300/70 bg-amber-50 px-4 py-3 text-sm text-amber-950"
          role="status"
        >
          <Loader2 className="mt-0.5 size-4 shrink-0 animate-spin text-amber-700" aria-hidden="true" />
          <span>Có thể mất vài phút với tài liệu dài. Đừng đóng trang.</span>
        </div>
      ) : null}

      {error ? (
        <div
          className="flex items-start gap-2.5 rounded-lg border border-destructive/40 bg-destructive/5 px-4 py-3 text-sm text-destructive"
          role="alert"
        >
          <AlertCircle className="mt-0.5 size-4 shrink-0" aria-hidden="true" />
          <span>
            {confirmFailed
              ? isAlreadyChunked
                ? `${error} Tài liệu đã ở trạng thái Đang hiệu lực, chưa hoàn tất thay thế bản cũ.`
                : formatIndexFailure(error)
              : error}
          </span>
        </div>
      ) : null}

      <div className="grid grid-cols-1 gap-5 lg:grid-cols-2">
        <Card className="flex flex-col py-4">
          <CardHeader className="pb-3">
            <CardTitle className="text-sm font-medium">Bản scan</CardTitle>
          </CardHeader>
          <CardContent className="flex flex-1 flex-col">
            <iframe
              className="min-h-[500px] w-full flex-1 rounded-lg border bg-muted/20"
              title="Bản scan của tài liệu"
              src={documentsApi.fileUrl(id)}
            />
          </CardContent>
        </Card>

        <Card className="flex flex-col py-4">
          <CardHeader className="pb-3">
            <CardTitle className="text-sm font-medium">
              <Label htmlFor="review-text" className="text-sm font-medium">
                Nội dung trích xuất (sửa được)
              </Label>
            </CardTitle>
          </CardHeader>
          <CardContent className="flex flex-1 flex-col">
            <Textarea
              id="review-text"
              className="min-h-[460px] flex-1 resize-y font-mono text-[13px] leading-relaxed"
              value={text}
              onChange={(e) => setText(e.target.value)}
              disabled={busy || isAlreadyChunked}
              spellCheck={false}
            />
          </CardContent>
          <CardFooter className="pt-2 text-xs text-muted-foreground">
            Sau khi xác nhận, hệ thống chia đoạn và lập chỉ mục trên nội dung đã sửa.
          </CardFooter>
        </Card>
      </div>
    </motion.div>
  );
}
