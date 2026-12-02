import { AlertCircle, Check, Cpu } from "lucide-react";
import { Card, CardAction, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import type { EmbeddingRuntime, ModelRegistry } from "@/api/types";
import { providerLabel, runningEmbeddingDim } from "@/apps/admin/lib/modelCatalog";
import { Tag } from "@/apps/admin/components/models/ProfileList";
import { ProviderLogo } from "@/apps/admin/components/models/ProviderLogo";

const STATUS: Record<EmbeddingRuntime["status"], { label: string; tone: "success" | "warning" }> = {
  ready: { label: "Sẵn sàng", tone: "success" },
  not_configured: { label: "Chưa cấu hình", tone: "warning" },
  error: { label: "Lỗi khi nạp", tone: "warning" },
};

/** Embedder backend đã nạp lúc khởi động (embedding_runtime), khác với hồ sơ đang chọn. */
export function EmbeddingRuntimeCard({ runtime, registry }: { runtime: EmbeddingRuntime; registry: ModelRegistry }) {
  const status = STATUS[runtime.status] ?? STATUS.error;
  const source = runtime.profile_id
    ? `Hồ sơ “${registry.profiles.find((item) => item.id === runtime.profile_id)?.name ?? runtime.profile_id}”`
    : "Tệp .env";
  // Nạp từ .env thì registry không có số chiều mô hình; không suy ra từ cỡ cột kho.
  const runningDim = runningEmbeddingDim(registry);
  const items: Array<{ label: string; value: string; mono?: boolean; logo?: boolean; hint?: string }> = [
    { label: "Nhà cung cấp", value: providerLabel("embedding", runtime.provider), logo: true },
    { label: "Mô hình", value: runtime.model, mono: true },
    {
      label: "Số chiều mô hình",
      value: runningDim != null ? `${runningDim} chiều` : "Không rõ",
      hint: runtime.profile_id ? undefined : "Nạp từ .env nên không có số chiều",
    },
    { label: "Cỡ kho vector", value: `${runtime.vector_dim} chiều`, hint: "VECTOR_DIM; vector ngắn hơn được đệm 0" },
    { label: "Nguồn", value: source },
  ];
  return (
    <Card className="gap-4 py-5" role="region" aria-labelledby="embedding-runtime-title">
      <CardHeader>
        <CardTitle id="embedding-runtime-title" className="flex items-center gap-2 text-[15px] font-semibold">
          <Cpu className="size-4 text-muted-foreground" aria-hidden="true" />
          Embedding đang chạy
        </CardTitle>
        <CardDescription className="text-[13px]">
          Mô hình backend đã nạp lúc khởi động. Truy xuất dùng mô hình này cho tới lần khởi động lại sau.
        </CardDescription>
        <CardAction>
          <Tag
            tone={status.tone}
            icon={
              status.tone === "success" ? <Check className="size-3" aria-hidden="true" /> : <AlertCircle className="size-3" aria-hidden="true" />
            }
          >
            {status.label}
          </Tag>
        </CardAction>
      </CardHeader>
      <CardContent className="space-y-3">
        <dl className="grid grid-cols-[repeat(auto-fit,minmax(160px,1fr))] gap-4">
          {items.map((item) => (
            <div key={item.label} className="min-w-0 space-y-0.5">
              <dt className="text-xs text-muted-foreground">{item.label}</dt>
              <dd className={item.mono ? "font-mono text-[13px] break-all" : "flex items-start gap-2 text-sm font-medium"}>
                {item.logo ? <ProviderLogo provider={runtime.provider} size={22} className="mt-px" /> : null}
                <span>{item.value || "—"}</span>
              </dd>
              {item.hint ? <dd className="text-xs text-muted-foreground">{item.hint}</dd> : null}
            </div>
          ))}
        </dl>
        {runtime.load_error ? (
          <p role="alert" className="rounded-lg border border-amber-200 bg-amber-50 px-3 py-2 text-[13px] text-amber-950">
            {runtime.load_error}
          </p>
        ) : null}
      </CardContent>
    </Card>
  );
}
