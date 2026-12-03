import { AlertCircle, Clock, Layers } from "lucide-react";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import type { EmbeddingRuntime, ModelKind, ModelRegistry } from "@/api/types";
import { KIND_LABELS, runningEmbeddingDim, runningModel, runningProviderLabel } from "@/apps/admin/lib/modelCatalog";
import { Tag } from "@/apps/admin/components/models/ProfileList";
import { ProviderLogo } from "@/apps/admin/components/models/ProviderLogo";

const KINDS: ModelKind[] = ["llm", "embedding", "reranker"];

// Chỉ báo khi embedder không dùng được; "Sẵn sàng" là mặc định nên không cần nhãn.
const EMBEDDING_STATUS: Partial<Record<EmbeddingRuntime["status"], string>> = {
  not_configured: "Chưa cấu hình",
  error: "Lỗi khi nạp",
};

/**
 * Mô hình backend đang phục vụ cho cả ba loại (LLM, embedding, reranker), khác với hồ sơ
 * đang chọn: embedding chỉ đổi mô hình đã nạp sau khi khởi động lại backend.
 */
export function ModelRuntimeCard({ registry }: { registry: ModelRegistry }) {
  const runtime = registry.embedding_runtime;
  const runningDim = runningEmbeddingDim(registry);
  const embeddingStatus = runtime ? EMBEDDING_STATUS[runtime.status] : undefined;

  return (
    <Card className="gap-4 py-5" role="region" aria-labelledby="model-runtime-title">
      <CardHeader>
        <CardTitle id="model-runtime-title" className="flex items-center gap-2 text-[15px] font-semibold">
          <Layers className="size-4 text-muted-foreground" aria-hidden="true" />
          Mô hình đang chạy
        </CardTitle>
        <CardDescription className="text-[13px]">
          Mô hình backend dùng cho câu trả lời, truy xuất và xếp hạng lại. Đổi hồ sơ ở từng mục bên dưới.
        </CardDescription>
      </CardHeader>
      <CardContent>
        <ul className="divide-y divide-[var(--ui-border)]">
          {KINDS.map((kind) => {
            const running = runningModel(registry, kind);
            return (
              <li
                key={kind}
                data-model-runtime={kind}
                className="flex flex-wrap items-center gap-x-4 gap-y-2 py-3 first:pt-0 last:pb-0"
              >
                <div className="flex min-w-0 flex-[1_1_260px] items-start gap-3">
                  <ProviderLogo provider={running.provider} />
                  <div className="min-w-0 space-y-0.5">
                    <p className="text-sm font-semibold">
                      {KIND_LABELS[kind]} · {runningProviderLabel(kind, running.provider)}
                    </p>
                    <p className="font-mono text-[13px] break-all text-foreground [overflow-wrap:anywhere]">
                      {running.model || "—"}
                    </p>
                    <p className="text-xs leading-[18px] break-words text-muted-foreground [overflow-wrap:anywhere]">
                      {running.source}
                      {kind === "embedding" && runtime
                        ? ` · ${runningDim != null ? `${runningDim} chiều` : "không rõ số chiều mô hình"} · kho ${runtime.vector_dim} chiều`
                        : null}
                    </p>
                  </div>
                </div>
                <div className="ml-auto flex flex-wrap items-center justify-end gap-1.5">
                  {kind === "embedding" && embeddingStatus ? (
                    <Tag tone="warning" icon={<AlertCircle className="size-3" aria-hidden="true" />}>
                      {embeddingStatus}
                    </Tag>
                  ) : null}
                  {running.pendingRestart ? (
                    <Tag tone="warning" icon={<Clock className="size-3" aria-hidden="true" />}>
                      Chờ khởi động lại
                    </Tag>
                  ) : null}
                  {kind === "reranker" && running.provider === "heuristic" ? <Tag>Mặc định</Tag> : null}
                </div>
              </li>
            );
          })}
        </ul>
        {runtime?.load_error ? (
          <p role="alert" className="mt-3 rounded-lg border border-amber-200 bg-amber-50 px-3 py-2 text-[13px] text-amber-950">
            {runtime.load_error}
          </p>
        ) : null}
      </CardContent>
    </Card>
  );
}
