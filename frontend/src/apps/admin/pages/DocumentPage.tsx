import { useCallback, useEffect, useState } from "react";
import { AnimatePresence, motion } from "motion/react";
import { ErrorAlert, GroupBadge, useMotionPresets } from "@/components/common";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Tabs, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { documents as documentsApi } from "@/api/admin";
import { errorMessage } from "@/api/errors";
import type { DocumentChunks, DocumentMetadata } from "@/api/types";
import { ChunkRow } from "@/apps/admin/components/ChunkRow";
import { Crumb } from "@/apps/admin/components/Crumb";
import { DocumentMarkdownPane } from "@/apps/admin/components/DocumentMarkdownPane";
import { OriginalDocumentViewer } from "@/apps/admin/components/OriginalDocumentViewer";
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
  const groups = useGroups();
  const presets = useMotionPresets();
  const [meta, setMeta] = useState<DocumentMetadata | null>(null);
  const [chunks, setChunks] = useState<DocumentChunks | null>(null);
  const [strategy, setStrategy] = useState<"legal" | "fixed">("legal");
  const [sourceView, setSourceView] = useState<SourceView>("original");
  const [hoveredChunkId, setHoveredChunkId] = useState<string | null>(null);
  const [error, setError] = useState("");

  const load = useCallback(() => {
    const controller = new AbortController();
    Promise.all([documentsApi.metadata(id, controller.signal), documentsApi.chunks(id, controller.signal)])
      .then(([m, c]) => {
        setMeta(m);
        setChunks(c);
      })
      .catch((err) => !controller.signal.aborted && setError(errorMessage(err)));
    return () => controller.abort();
  }, [id]);

  useEffect(() => load(), [load]);

  const group = groups.find((g) => g.id === meta?.group_id);
  const counts = chunks?.strategy_counts ?? {};
  const shown = (chunks?.chunks ?? []).filter((c) => (c.chunk_strategy ?? "legal") === strategy);
  // Chỉ đánh dấu khi nửa trái đang hiện bản Markdown; đoạn đang trỏ không thuộc
  // chiến lược đang xem (hoặc bị ẩn khi chuyển tab) thì bỏ dấu.
  const hoveredChunk = shown.find((c) => c.id === hoveredChunkId) ?? null;
  const highlightText = sourceView === "markdown" ? hoveredChunk?.text ?? null : null;

  return (
    <motion.div {...presets.fade} className="space-y-6">
      <div className="space-y-3">
        <Crumb items={[{ label: "Tài liệu tri thức", path: paths.documents }, { label: "Chi tiết" }]} />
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
      </div>

      {error ? <ErrorAlert message={error} /> : null}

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
              <DocumentMarkdownPane documentId={id} highlightText={highlightText} />
            ) : (
              <OriginalDocumentViewer documentId={id} fileName={meta.file_name} />
            )}
          </CardContent>
        </Card>

        <Card className="flex min-h-0 flex-col py-4">
          <CardHeader className="pb-3">
            <Tabs value={strategy} onValueChange={(next) => setStrategy(next as "legal" | "fixed")}>
              <TabsList>
                <TabsTrigger value="legal">Theo Điều, Khoản ({counts.legal ?? 0})</TabsTrigger>
                <TabsTrigger value="fixed">Chia cố định ({counts.fixed ?? 0})</TabsTrigger>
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
    </motion.div>
  );
}
