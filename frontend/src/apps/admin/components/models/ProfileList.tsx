import type { ReactNode } from "react";
import { AlertTriangle, Check, Clock, Cpu, KeyRound, Loader2, Pencil, Plus, Search, Trash2 } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Card, CardAction, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { cn } from "@/lib/utils";
import type { ModelKind, ModelProfile, ModelRegistry } from "@/api/types";
import { KIND_LABELS, embeddingDimIssue, keyStatus, providerLabel } from "@/apps/admin/lib/modelCatalog";
import { ProviderLogo } from "@/apps/admin/components/models/ProviderLogo";

type Tone = "neutral" | "success" | "warning";

const TONES: Record<Tone, string> = {
  neutral: "border-[var(--ui-border)] bg-[var(--muted)] text-[var(--muted-foreground)]",
  success: "border-teal-200 bg-teal-50 text-teal-800",
  warning: "border-amber-200 bg-amber-50 text-amber-900",
};

export function Tag({ tone = "neutral", icon, children }: { tone?: Tone; icon?: ReactNode; children: ReactNode }) {
  return (
    <span className={cn("inline-flex h-6 items-center gap-1 rounded-md border px-2 text-xs font-medium whitespace-nowrap", TONES[tone])}>
      {icon}
      {children}
    </span>
  );
}

const KIND_INFO: Record<ModelKind, { title: string; description: string }> = {
  llm: { title: "Sinh câu trả lời (LLM)", description: "Mô hình viết câu trả lời từ các đoạn truy xuất được." },
  embedding: {
    title: "Nhúng văn bản (Embedding)",
    description: "Biến câu hỏi và đoạn tài liệu thành vector. Đổi hồ sơ cần khởi động lại backend và nhúng lại toàn kho.",
  },
  reranker: { title: "Xếp hạng lại (Reranker)", description: "Sắp xếp lại các đoạn ứng viên trước khi đưa vào LLM." },
};

const EMPTY_HINT: Record<ModelKind, string> = {
  llm: "Thêm hồ sơ OpenAI, Gemini, Azure OpenAI, Ollama cục bộ hoặc máy chủ tương thích OpenAI (vLLM…).",
  embedding: "Thêm hồ sơ OpenAI, Gemini, Cohere, Voyage, Jina, Sentence-Transformers, Ollama cục bộ hoặc máy chủ tương thích OpenAI.",
  reranker: "Thêm hồ sơ Cohere, Jina, Voyage, Pinecone, Qwen, TEI, Rerank API hoặc cross-encoder chạy cục bộ để xếp hạng lại bằng mô hình.",
};

function MetaLine({ children }: { children: ReactNode }) {
  return <p className="text-xs leading-[18px] break-words text-muted-foreground [overflow-wrap:anywhere]">{children}</p>;
}

function Mono({ children }: { children: ReactNode }) {
  return <span className="font-mono">{children}</span>;
}

/** Thẻ một loại mô hình: các hồ sơ, kích hoạt/sửa/xóa tại chỗ. */
export function KindCard({
  kind,
  registry,
  activating,
  onAdd,
  onActivate,
  onEdit,
  onDelete,
}: {
  kind: ModelKind;
  registry: ModelRegistry;
  /** Khoá `${kind}:${id}` của thao tác kích hoạt đang chạy. */
  activating: string | null;
  onAdd: () => void;
  onActivate: (profile: ModelProfile) => void;
  onEdit: (profile: ModelProfile) => void;
  onDelete: (profile: ModelProfile) => void;
}) {
  const profiles = registry.profiles.filter((item) => item.kind === kind);
  const activeId = registry.active[kind];
  const runtime = kind === "embedding" ? registry.embedding_runtime : undefined;
  const busy = activating !== null;
  const titleId = `models-${kind}-title`;

  return (
    <Card className="gap-4 py-5" role="region" aria-labelledby={titleId}>
      <CardHeader>
        <CardTitle id={titleId} className="text-[15px] font-semibold">
          {KIND_INFO[kind].title}
        </CardTitle>
        <CardDescription className="text-[13px]">{KIND_INFO[kind].description}</CardDescription>
        <CardAction>
          <Button type="button" variant="outline" size="sm" onClick={onAdd}>
            <Plus aria-hidden="true" />
            Thêm hồ sơ
          </Button>
        </CardAction>
      </CardHeader>
      <CardContent>
        {profiles.length ? (
        <ul aria-label={`Hồ sơ ${KIND_INFO[kind].title}`} className="divide-y divide-[var(--ui-border)]">
          {profiles.map((profile) => {
            const isActive = profile.id === activeId;
            const isQueryLlm = kind === "llm" && registry.query_llm?.profile_id === profile.id;
            const deleteBlocked = isActive || isQueryLlm;
            const isRunning = runtime ? runtime.profile_id === profile.id : false;
            const pendingRestart = isActive && Boolean(runtime?.restart_required) && !isRunning;
            const dimIssue = kind === "embedding" ? embeddingDimIssue(registry, profile.dimension) : null;
            const key = keyStatus(profile);
            return (
              <Row
                key={profile.id}
                logo={<ProviderLogo provider={profile.provider} />}
                name={profile.name}
                meta={
                  <MetaLine>
                    {providerLabel(kind, profile.provider)}
                    {profile.model ? (
                      <>
                        {" · "}
                        <Mono>{profile.model}</Mono>
                      </>
                    ) : null}
                    {profile.deployment_name ? (
                      <>
                        {" · "}
                        <Mono>{profile.deployment_name}</Mono>
                      </>
                    ) : null}
                    {profile.dimension != null ? <> · {profile.dimension} chiều</> : null}
                    {profile.base_url || profile.endpoint ? (
                      <>
                        {" · "}
                        <Mono>{profile.base_url || profile.endpoint}</Mono>
                      </>
                    ) : null}
                  </MetaLine>
                }
                badges={
                  <>
                    {pendingRestart ? (
                      <Tag tone="warning" icon={<Clock className="size-3" aria-hidden="true" />}>
                        Đã chọn · chờ khởi động lại
                      </Tag>
                    ) : isActive ? (
                      <Tag tone="success" icon={<Check className="size-3" aria-hidden="true" />}>
                        Đang dùng
                      </Tag>
                    ) : null}
                    {isRunning && !isActive ? <Tag icon={<Cpu className="size-3" aria-hidden="true" />}>Đang chạy</Tag> : null}
                    {isQueryLlm ? (
                      <Tag tone="success" icon={<Search className="size-3" aria-hidden="true" />}>
                        Xử lý truy vấn
                      </Tag>
                    ) : null}
                    {dimIssue ? (
                      <Tag tone="warning" icon={<AlertTriangle className="size-3" aria-hidden="true" />}>
                        {dimIssue.type === "over_store" ? `Vượt cỡ kho ${dimIssue.storeDim} chiều` : "Khác số chiều đang chạy"}
                      </Tag>
                    ) : null}
                    <Tag tone={key.tone} icon={key.label === "Có khoá" ? <KeyRound className="size-3" aria-hidden="true" /> : undefined}>
                      {key.label}
                    </Tag>
                  </>
                }
                actions={
                  <>
                    {!isActive ? (
                      <Button type="button" variant="outline" size="sm" disabled={busy} onClick={() => onActivate(profile)}>
                        {activating === `${kind}:${profile.id}` ? <Loader2 className="animate-spin" aria-hidden="true" /> : null}
                        Dùng hồ sơ này
                      </Button>
                    ) : null}
                    <Button type="button" variant="ghost" size="icon-sm" aria-label={`Sửa ${profile.name}`} onClick={() => onEdit(profile)}>
                      <Pencil aria-hidden="true" />
                    </Button>
                    <Button
                      type="button"
                      variant="ghost"
                      size="icon-sm"
                      className="text-destructive hover:bg-destructive/10 hover:text-destructive"
                      aria-label={deleteBlocked ? `Không xóa được ${profile.name}: hồ sơ đang dùng` : `Xóa ${profile.name}`}
                      disabled={deleteBlocked}
                      onClick={() => onDelete(profile)}
                    >
                      <Trash2 aria-hidden="true" />
                    </Button>
                  </>
                }
              />
            );
          })}
        </ul>
        ) : (
          <div className="rounded-lg border border-dashed border-[var(--ui-border)] px-4 py-5 text-center">
            <p className="text-sm font-medium">Chưa có hồ sơ {KIND_LABELS[kind]}</p>
            <p className="mx-auto mt-1 max-w-md text-[13px] text-muted-foreground">{EMPTY_HINT[kind]}</p>
          </div>
        )}
      </CardContent>
    </Card>
  );
}

function Row({
  logo,
  name,
  meta,
  badges,
  actions,
}: {
  logo: ReactNode;
  name: string;
  meta: ReactNode;
  badges?: ReactNode;
  actions?: ReactNode;
}) {
  return (
    <li className="flex flex-wrap items-center gap-x-4 gap-y-2 py-3 first:pt-0 last:pb-0">
      <div className="flex min-w-0 flex-[1_1_260px] items-start gap-3">
        {logo}
        <div className="min-w-0 space-y-0.5">
          <p className="text-sm font-semibold">{name}</p>
          {meta}
        </div>
      </div>
      {badges ? <div className="flex flex-wrap items-center gap-1.5">{badges}</div> : null}
      {actions ? <div className="ml-auto flex items-center gap-1">{actions}</div> : null}
    </li>
  );
}
