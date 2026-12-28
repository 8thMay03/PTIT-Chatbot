import { Fragment, useCallback, useEffect, useState } from "react";
import { AlertTriangle } from "lucide-react";
import { ErrorAlert } from "@/components/common";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import { notify } from "@/lib/notify";
import { models as modelsApi } from "@/api/admin";
import { errorMessage } from "@/api/errors";
import type { ModelKind, ModelProfile, ModelRegistry, QueryReasoningEffort } from "@/api/types";
import { ModelRuntimeCard } from "@/apps/admin/components/models/ModelRuntimeCard";
import { DeleteProfileDialog, DimensionWarningDialog } from "@/apps/admin/components/models/ProfileConfirmDialogs";
import { ProfileDialog } from "@/apps/admin/components/models/ProfileDialog";
import { KindCard } from "@/apps/admin/components/models/ProfileList";
import { GraphLlmCard } from "@/apps/admin/components/models/GraphLlmCard";
import { QueryLlmCard } from "@/apps/admin/components/models/QueryLlmCard";
import { KIND_LABELS, embeddingDimIssue, runningEmbeddingDim } from "@/apps/admin/lib/modelCatalog";

const KINDS: ModelKind[] = ["llm", "embedding", "reranker"];

type EditorState = { kind: ModelKind; profile: ModelProfile | null; key: number };
type DimWarning = { profile: ModelProfile; runningDim: number };

/** Tab "Mô hình": quản lý hồ sơ model_profiles và chọn hồ sơ đang dùng (nơi kích hoạt duy nhất). */
export function ModelsTab() {
  const [registry, setRegistry] = useState<ModelRegistry | null>(null);
  const [loadError, setLoadError] = useState("");
  const [editor, setEditor] = useState<EditorState | null>(null);
  const [deleting, setDeleting] = useState<ModelProfile | null>(null);
  const [dimWarning, setDimWarning] = useState<DimWarning | null>(null);
  const [activating, setActivating] = useState<string | null>(null);
  const [savingQueryLlm, setSavingQueryLlm] = useState(false);
  const [savingGraphLlm, setSavingGraphLlm] = useState(false);

  const load = useCallback((signal?: AbortSignal) => {
    setLoadError("");
    modelsApi
      .registry(signal)
      .then(setRegistry)
      .catch((err) => !signal?.aborted && setLoadError(errorMessage(err)));
  }, []);

  useEffect(() => {
    const controller = new AbortController();
    load(controller.signal);
    return () => controller.abort();
  }, [load]);

  if (!registry) {
    if (loadError) {
      return (
        <ErrorAlert
          message={loadError}
          guidance="Chưa tải được danh sách hồ sơ mô hình."
          action={
            <Button type="button" variant="outline" size="sm" onClick={() => load()}>
              Thử lại
            </Button>
          }
        />
      );
    }
    return (
      <div className="space-y-4" role="status" aria-label="Đang tải hồ sơ mô hình">
        <Skeleton className="h-28 w-full rounded-xl" />
        <Skeleton className="h-44 w-full rounded-xl" />
        <Skeleton className="h-44 w-full rounded-xl" />
      </div>
    );
  }

  const runtime = registry.embedding_runtime;
  const runningDim = runningEmbeddingDim(registry);

  const activate = async (kind: ModelKind, profile: ModelProfile) => {
    setActivating(`${kind}:${profile.id}`);
    try {
      const next = await modelsApi.activate(kind, profile.id);
      setRegistry(next);
      const restart = kind === "embedding" && next.embedding_runtime?.restart_required;
      notify.success(
        `Đã chuyển ${KIND_LABELS[kind]} sang “${profile.name}”`,
        restart ? "Khởi động lại backend để áp dụng, rồi nhúng lại toàn kho." : undefined
      );
    } catch (err) {
      notify.error("Không đổi được mô hình", errorMessage(err));
    } finally {
      setActivating(null);
    }
  };

  const requestActivate = (kind: ModelKind, profile: ModelProfile) => {
    // Vượt cỡ kho thì để backend từ chối và báo lỗi; chỉ hỏi lại khi phải nhúng lại toàn kho.
    const issue = kind === "embedding" ? embeddingDimIssue(registry, profile.dimension) : null;
    if (issue?.type === "differs") {
      setDimWarning({ profile, runningDim: issue.runningDim });
      return;
    }
    void activate(kind, profile);
  };

  const changeQueryLlm = async (profileId: string | null, reasoningEffort: QueryReasoningEffort | null) => {
    setSavingQueryLlm(true);
    try {
      setRegistry(await modelsApi.setQueryLlm(profileId, reasoningEffort));
      notify.success("Đã cập nhật mô hình xử lý truy vấn");
    } catch (err) {
      notify.error("Không đổi được mô hình xử lý truy vấn", errorMessage(err));
    } finally {
      setSavingQueryLlm(false);
    }
  };

  const changeGraphLlm = async (profileId: string | null) => {
    setSavingGraphLlm(true);
    try {
      setRegistry(await modelsApi.setGraphLlm(profileId));
      notify.success("Đã cập nhật mô hình trích quan hệ quy chế");
    } catch (err) {
      notify.error("Không đổi được mô hình trích quan hệ quy chế", errorMessage(err));
    } finally {
      setSavingGraphLlm(false);
    }
  };

  const confirmDelete = async () => {
    if (!deleting) return;
    const next = await modelsApi.remove(deleting.id);
    setRegistry(next);
    notify.success("Đã xóa hồ sơ", deleting.name);
    setDeleting(null);
  };

  return (
    <div className="space-y-5 pb-10">
      {runtime?.restart_required ? (
        <div role="status" className="flex items-start gap-2.5 rounded-xl border border-amber-300/70 bg-amber-50 px-4 py-3 text-sm text-amber-950">
          <AlertTriangle className="mt-0.5 size-4 shrink-0 text-amber-700" aria-hidden="true" />
          <span>
            <strong className="font-semibold">Cần khởi động lại backend.</strong> Hồ sơ embedding đã chọn khác mô hình đang chạy ({runtime.model}
            {runningDim != null ? `, ${runningDim} chiều` : ""}). Khởi động lại backend để áp dụng, rồi nhúng lại toàn kho.
          </span>
        </div>
      ) : null}

      <ModelRuntimeCard registry={registry} />

      {KINDS.map((kind) => (
        <Fragment key={kind}>
          <KindCard
            kind={kind}
            registry={registry}
            activating={activating}
            onAdd={() => setEditor({ kind, profile: null, key: Date.now() })}
            onActivate={(profile) => requestActivate(kind, profile)}
            onEdit={(profile) => setEditor({ kind, profile, key: Date.now() })}
            onDelete={setDeleting}
          />
          {kind === "llm" ? (
            <>
              <QueryLlmCard registry={registry} saving={savingQueryLlm} onChange={changeQueryLlm} />
              <GraphLlmCard registry={registry} saving={savingGraphLlm} onChange={changeGraphLlm} />
            </>
          ) : null}
        </Fragment>
      ))}

      {editor ? (
        <ProfileDialog
          key={editor.key}
          open
          kind={editor.kind}
          profile={editor.profile}
          registry={registry}
          onOpenChange={(open) => !open && setEditor(null)}
          onSaved={(next) => {
            setRegistry(next);
            setEditor(null);
          }}
        />
      ) : null}

      {deleting ? (
        <DeleteProfileDialog profile={deleting} onOpenChange={(open) => !open && setDeleting(null)} onConfirm={confirmDelete} />
      ) : null}

      {dimWarning ? (
        <DimensionWarningDialog
          profile={dimWarning.profile}
          runningDim={dimWarning.runningDim}
          onOpenChange={(open) => !open && setDimWarning(null)}
          onConfirm={async () => {
            const { profile } = dimWarning;
            setDimWarning(null);
            await activate("embedding", profile);
          }}
        />
      ) : null}
    </div>
  );
}
