import { useCallback, useEffect, useState } from "react";
import { Pencil, RefreshCw, Trash2 } from "lucide-react";
import { AnimatePresence, motion } from "motion/react";
import { ErrorAlert, GroupBadge, useMotionPresets } from "@/components/common";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader } from "@/components/ui/card";
import { Tabs, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { documents as documentsApi } from "@/api/admin";
import { errorMessage } from "@/api/errors";
import type { DocumentChunks, DocumentMetadata } from "@/api/types";
import { ChunkRow } from "@/apps/admin/components/ChunkRow";
import { Crumb } from "@/apps/admin/components/Crumb";
import { DeleteDocumentDialog } from "@/apps/admin/components/DeleteDocumentDialog";
import { EditMetadataSheet } from "@/apps/admin/components/EditMetadataSheet";
import { StatusTag } from "@/apps/admin/components/StatusTag";
import { VersionDialog } from "@/apps/admin/components/VersionDialog";
import { useGroups } from "@/apps/admin/hooks/useGroups";
import { audienceText, formatDay } from "@/apps/admin/lib/format";
import { paths } from "@/apps/admin/lib/nav";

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

/** A6: chi tiết tài liệu và các đoạn đã chia (UC07 b7); sửa metadata (Sheet), xóa mềm, cập nhật phiên bản (UC08). */
export function DocumentPage({ id }: { id: string }) {
  const groups = useGroups();
  const presets = useMotionPresets();
  const [meta, setMeta] = useState<DocumentMetadata | null>(null);
  const [chunks, setChunks] = useState<DocumentChunks | null>(null);
  const [strategy, setStrategy] = useState<"legal" | "fixed">("legal");
  const [error, setError] = useState("");
  const [modal, setModal] = useState<"" | "edit" | "delete" | "version">("");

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
  const editable = meta?.status === "active";

  return (
    <motion.div {...presets.fade} className="space-y-6">
      <div className="space-y-3">
        <Crumb items={[{ label: "Tài liệu tri thức", path: paths.documents }, { label: "Chi tiết" }]} />
        <div className="flex flex-wrap items-start justify-between gap-4">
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
          {editable ? (
            <div className="flex flex-wrap items-center gap-2">
              <Button variant="outline" size="sm" type="button" onClick={() => setModal("edit")}>
                <Pencil className="size-3.5" aria-hidden="true" />
                Sửa thông tin
              </Button>
              <Button size="sm" type="button" onClick={() => setModal("version")}>
                <RefreshCw className="size-3.5" aria-hidden="true" />
                Cập nhật phiên bản
              </Button>
              <Button
                variant="outline"
                size="icon-sm"
                type="button"
                aria-label="Xóa tài liệu"
                className="text-destructive hover:bg-destructive/10 hover:text-destructive"
                onClick={() => setModal("delete")}
              >
                <Trash2 className="size-4" aria-hidden="true" />
              </Button>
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

      <Card className="py-5">
        <CardHeader className="pb-4">
          <Tabs value={strategy} onValueChange={(next) => setStrategy(next as "legal" | "fixed")}>
            <TabsList>
              <TabsTrigger value="legal">Theo Điều, Khoản ({counts.legal ?? 0})</TabsTrigger>
              <TabsTrigger value="fixed">Chia cố định ({counts.fixed ?? 0})</TabsTrigger>
            </TabsList>
          </Tabs>
        </CardHeader>
        <CardContent>
          <AnimatePresence mode="wait">
            <motion.div key={strategy} {...presets.fade} className="space-y-3">
              {shown.length === 0 ? (
                <div className="rounded-lg border border-dashed py-8 text-center text-sm text-muted-foreground">
                  Chưa có đoạn nào theo chiến lược này.
                </div>
              ) : (
                shown.map((chunk, index) => <ChunkRow key={chunk.id} chunk={chunk} index={index} />)
              )}
            </motion.div>
          </AnimatePresence>
        </CardContent>
      </Card>

      {meta ? (
        <EditMetadataSheet
          open={modal === "edit"}
          meta={meta}
          groups={groups}
          onOpenChange={(open) => !open && setModal("")}
          onSaved={() => {
            setModal("");
            load();
          }}
        />
      ) : null}

      {meta ? (
        <DeleteDocumentDialog
          open={modal === "delete"}
          meta={meta}
          groupName={group?.name ?? ""}
          onOpenChange={(open) => !open && setModal("")}
          onDone={() => {
            setModal("");
            load();
          }}
        />
      ) : null}

      {meta ? (
        <VersionDialog
          open={modal === "version"}
          meta={meta}
          groups={groups}
          onOpenChange={(open) => !open && setModal("")}
        />
      ) : null}
    </motion.div>
  );
}
