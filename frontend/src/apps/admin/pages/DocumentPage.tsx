import { useCallback, useEffect, useState } from "react";
import { AlertCircle, FileScan } from "lucide-react";
import { AnimatePresence, motion } from "motion/react";
import { ErrorAlert, GroupBadge, useMotionPresets } from "@/components/common";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Tabs, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { documents as documentsApi } from "@/api/admin";
import { errorMessage } from "@/api/errors";
import type { ChunkStrategy, DocumentChunks, DocumentMetadata } from "@/api/types";
import { ChunkRow } from "@/apps/admin/components/ChunkRow";
import { Crumb } from "@/apps/admin/components/Crumb";
import { DocumentMarkdownPane } from "@/apps/admin/components/DocumentMarkdownPane";
import { ExtractJobsPanel } from "@/apps/admin/components/ExtractJobsPanel";
import { OriginalDocumentViewer } from "@/apps/admin/components/OriginalDocumentViewer";
import { ParseDocumentDialog } from "@/apps/admin/components/ParseDocumentDialog";
import { StatusTag } from "@/apps/admin/components/StatusTag";
import { useGroups } from "@/apps/admin/hooks/useGroups";
import { audienceText, formatDay } from "@/apps/admin/lib/format";
import { paths } from "@/apps/admin/lib/nav";

/** Nội dung nửa trái: tệp gốc như trình duyệt hiển thị, hoặc bản Markdown đã trích xuất. */
type SourceView = "original" | "markdown";

function MetaItem({ label, value }: { label: string; value: string }) {
  return (
    <div className="min-w-0 space-y-1">
      <div className="text-xs text-muted-foreground">{label}</div>
      <div className="truncate text-sm font-medium text-foreground" title={value}>
        {value}
      </div>
    </div>
  );
}

/** A6: chi tiết tài liệu — bản gốc và các đoạn đã chia (UC07 b7). Thao tác sửa/xóa/nâng phiên bản nằm ở menu từng hàng trong danh sách. */
export function DocumentPage({ id }: { id: string }) {
  const { groups } = useGroups();
  const presets = useMotionPresets();
  const [meta, setMeta] = useState<DocumentMetadata | null>(null);
  const [chunks, setChunks] = useState<DocumentChunks | null>(null);
  // Số đoạn theo từng bộ: giữ từ lần tải trước để nhãn tab không về 0 khi đang tải bộ khác.
  const [counts, setCounts] = useState<Record<string, number>>({});
  const [strategy, setStrategy] = useState<ChunkStrategy>("legal");
  const [sourceView, setSourceView] = useState<SourceView>("original");
  const [hoveredChunkId, setHoveredChunkId] = useState<string | null>(null);
  const [error, setError] = useState("");
  const [parsing, setParsing] = useState(false);
  const [reloadKey, setReloadKey] = useState(0);
  const canParse = meta != null && meta.status !== "superseded";

  const load = useCallback(() => setReloadKey((key) => key + 1), []);

  useEffect(() => {
    const controller = new AbortController();
    documentsApi
      .metadata(id, controller.signal)
      .then(setMeta)
      .catch((err) => !controller.signal.aborted && setError(errorMessage(err)));
    return () => controller.abort();
  }, [id, reloadKey]);

  // Mỗi tab tải đúng bộ đoạn của nó (phân trang phía server), không lọc trên một trang trộn lẫn.
  useEffect(() => {
    const controller = new AbortController();
    setChunks(null);
    setHoveredChunkId(null);
    documentsApi
      .chunks(id, strategy, controller.signal)
      .then((result) => {
        setChunks(result);
        setCounts(result.strategy_counts);
      })
      .catch((err) => !controller.signal.aborted && setError(errorMessage(err)));
    return () => controller.abort();
  }, [id, strategy, reloadKey]);

  // Bộ fixed là tùy chọn thực nghiệm (FIXED_CHUNKS_ENABLED): chỉ hiện tab khi tài liệu còn đoạn fixed.
  const hasFixed = (counts.fixed ?? 0) > 0;
  // Chia lại khi cờ tắt xóa bộ fixed: đang ở tab đó thì quay về bộ legal.
  useEffect(() => {
    if (chunks !== null && strategy === "fixed" && !hasFixed) setStrategy("legal");
  }, [chunks, strategy, hasFixed]);

  const group = groups.find((g) => g.id === meta?.group_id);
  const shown = chunks?.chunks ?? [];
  // Chỉ đánh dấu khi nửa trái đang hiện bản Markdown; đoạn đang trỏ không thuộc
  // chiến lược đang xem (hoặc bị ẩn khi chuyển tab) thì bỏ dấu.
  const hoveredChunk = shown.find((c) => c.id === hoveredChunkId) ?? null;
  const highlightText = sourceView === "markdown" ? hoveredChunk?.text ?? null : null;

  return (
    <motion.div {...presets.fade} className="space-y-6">
      <div className="space-y-3">
        <Crumb
          items={[
            { label: "Tài liệu tri thức", path: paths.documents },
            ...(group ? [{ label: group.name, path: paths.group(group.id) }] : []),
            { label: "Chi tiết" },
          ]}
        />
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div className="min-w-0 space-y-2">
            <h1 className="text-[22px] font-semibold tracking-[-0.02em] text-foreground">
              {meta?.title || meta?.file_name || "Đang tải tài liệu…"}
            </h1>
            {meta ? (
              <div className="flex flex-wrap items-center gap-2 text-xs text-muted-foreground">
                <StatusTag status={meta.status} />
                {group ? <GroupBadge name={group.name} /> : null}
                <span>
                  {meta.file_name} · v{meta.version}
                </span>
              </div>
            ) : null}
          </div>
          {canParse && meta ? (
            <Button type="button" variant="outline" onClick={() => setParsing(true)}>
              <FileScan className="size-4" aria-hidden="true" />
              Trích xuất tài liệu
            </Button>
          ) : null}
        </div>
      </div>

      {error ? <ErrorAlert message={error} /> : null}

      {meta ? <ExtractJobsPanel groupId={meta.group_id} onFinished={load} /> : null}

      {meta ? (
        <Card className="py-5">
          <CardContent className="meta-grid grid grid-cols-2 gap-4 sm:grid-cols-3 lg:grid-cols-6">
            <MetaItem label="Nguồn" value={meta.source || "Chưa có"} />
            <MetaItem label="Văn bản chính thức" value={meta.is_official ? "Có" : "Không"} />
            <MetaItem label="Ban hành" value={formatDay(meta.issued_date)} />
            <MetaItem label="Hết hạn" value={formatDay(meta.expiry_date, "Không thời hạn")} />
            <MetaItem label="Đối tượng áp dụng" value={audienceText(meta.audiences, true)} />
            <MetaItem label="Phiên bản" value={`v${meta.version}`} />
          </CardContent>
        </Card>
      ) : null}

      {meta?.is_scanned ? (
        <div
          className="flex items-start gap-2.5 rounded-lg border border-amber-300/70 bg-amber-50 px-4 py-3 text-sm text-amber-950"
          role="status"
        >
          <AlertCircle className="mt-0.5 size-4 shrink-0 text-amber-700" aria-hidden="true" />
          <span>
            Nội dung do OCR sinh ra, có thể sai chữ hoặc mất dấu, và có thể sửa ngay tại trang này.
          </span>
        </div>
      ) : null}

      {/* Bản gốc/Markdown bên trái, các đoạn đã chia bên phải: đối chiếu nội dung trích xuất với tệp gốc. */}
      <div className="grid grid-cols-1 gap-5 xl:grid-cols-2" onMouseLeave={() => setHoveredChunkId(null)}>
        <Card className="flex min-h-0 flex-col py-4">
          <CardHeader className="pb-3">
            <div className="flex flex-wrap items-center justify-between gap-3">
              <CardTitle className="text-sm font-medium">
                {sourceView === "original" ? "Bản gốc" : "Markdown trích xuất"}
              </CardTitle>
              <Tabs value={sourceView} onValueChange={(next) => setSourceView(next as SourceView)}>
                <TabsList aria-label="Chọn cách xem nội dung nguồn">
                  <TabsTrigger value="original">Bản gốc</TabsTrigger>
                  <TabsTrigger value="markdown">Markdown</TabsTrigger>
                </TabsList>
              </Tabs>
            </div>
          </CardHeader>
          <CardContent className="flex min-h-0 flex-1 flex-col">
            {!meta ? (
              <div className="grid min-h-[500px] flex-1 place-items-center rounded-lg border border-dashed text-sm text-muted-foreground">
                Đang tải nội dung…
              </div>
            ) : sourceView === "markdown" ? (
              <DocumentMarkdownPane
                documentId={id}
                highlightText={highlightText}
                editable={meta.status === "active" || meta.status === "needs_review"}
                onIndexed={load}
              />
            ) : (
              <OriginalDocumentViewer documentId={id} fileName={meta.file_name} />
            )}
          </CardContent>
        </Card>

        <Card className="flex min-h-0 flex-col py-4">
          <CardHeader className="pb-3">
            <Tabs value={strategy} onValueChange={(next) => setStrategy(next as ChunkStrategy)}>
              <TabsList>
                <TabsTrigger value="legal">Theo Điều, Khoản ({counts.legal ?? 0})</TabsTrigger>
                {hasFixed ? <TabsTrigger value="fixed">Chia cố định ({counts.fixed})</TabsTrigger> : null}
              </TabsList>
            </Tabs>
          </CardHeader>
          <CardContent className="min-h-0 max-h-[70vh] flex-1 overflow-y-auto">
            {sourceView === "original" && shown.length > 0 ? (
              <p className="mb-3 rounded-lg border border-dashed px-3 py-2 text-xs text-muted-foreground">
                Chuyển nửa trái sang tab Markdown để trỏ vào một đoạn và thấy đoạn đó được tô trong bản trích xuất.
              </p>
            ) : null}
            <AnimatePresence mode="wait">
              <motion.div key={strategy} {...presets.fade} className="space-y-3">
                {chunks === null ? (
                  <div className="rounded-lg border border-dashed py-8 text-center text-sm text-muted-foreground">
                    Đang tải các đoạn…
                  </div>
                ) : shown.length === 0 ? (
                  <div className="rounded-lg border border-dashed py-8 text-center text-sm text-muted-foreground">
                    Chưa có đoạn nào theo chiến lược này.
                  </div>
                ) : (
                  shown.map((chunk, index) => (
                    <ChunkRow
                      key={chunk.id}
                      chunk={chunk}
                      index={index}
                      active={sourceView === "markdown" && chunk.id === hoveredChunkId}
                      onHoverChange={setHoveredChunkId}
                    />
                  ))
                )}
              </motion.div>
            </AnimatePresence>
          </CardContent>
        </Card>
      </div>

      <ParseDocumentDialog
        doc={parsing && meta ? { id, title: meta.title, file_name: meta.file_name } : null}
        onOpenChange={(next) => !next && setParsing(false)}
        onStarted={() => {
          setParsing(false);
          load();
        }}
      />
    </motion.div>
  );
}
