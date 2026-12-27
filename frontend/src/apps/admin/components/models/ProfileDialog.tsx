import { useEffect, useId, useRef, useState, type FormEvent } from "react";
import { AlertTriangle, CheckCircle2, Loader2, Plug, RefreshCw, XCircle } from "lucide-react";
import { ErrorAlert } from "@/components/common";
import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { cn } from "@/lib/utils";
import { notify } from "@/lib/notify";
import { models as modelsApi } from "@/api/admin";
import { ProviderLogo } from "@/apps/admin/components/models/ProviderLogo";
import { errorMessage, isAbortError } from "@/api/errors";
import type { ConnectionTestResult, ModelKind, ModelProfile, ModelRegistry } from "@/api/types";
import {
  FIELD_LABELS,
  KIND_LABELS,
  PROVIDERS,
  autoListsModels,
  buildProfilePayload,
  buildTestPayload,
  canTestConnection,
  embeddingDimIssue,
  initialForm,
  providerFields,
  providerSpec,
  switchProvider,
  type EmbeddingDimIssue,
  type ProfileField,
  type ProfileForm,
} from "@/apps/admin/lib/modelCatalog";

const PLACEHOLDERS: Partial<Record<ProfileField, string>> = {
  base_url: "http://ollama:11434/v1",
  endpoint: "https://<tên-resource>.openai.azure.com",
  api_version: "2024-10-21",
  dimension: "1024",
};

type ModelList = { models: string[]; message: string; failed: boolean };

/** Hộp thoại thêm/sửa hồ sơ mô hình: form theo nhà cung cấp, lấy danh sách mô hình, kiểm tra kết nối. */
export function ProfileDialog({
  open,
  kind,
  profile,
  registry,
  onOpenChange,
  onSaved,
}: {
  open: boolean;
  kind: ModelKind;
  /** null = thêm mới. */
  profile: ModelProfile | null;
  registry: ModelRegistry;
  onOpenChange: (open: boolean) => void;
  onSaved: (registry: ModelRegistry) => void;
}) {
  const uid = useId();
  const editing = profile !== null;
  const [form, setForm] = useState<ProfileForm>(() => initialForm(kind, profile));
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [testing, setTesting] = useState(false);
  const [testResult, setTestResult] = useState<ConnectionTestResult | null>(null);
  const [listing, setListing] = useState(false);
  const [modelList, setModelList] = useState<ModelList | null>(null);
  const pending = useRef<AbortController | null>(null);

  // Đóng hộp thoại thì huỷ request kiểm tra/lấy danh sách đang chạy.
  useEffect(() => () => pending.current?.abort(), []);

  const spec = providerSpec(kind, form.provider);
  const fields = providerFields(kind, form.provider);
  const keyMode = spec?.key ?? "optional";
  // Khoá đã lưu chỉ dùng lại khi giữ nguyên nhà cung cấp, để không gửi khoá tới máy chủ khác.
  const hasStoredKey = Boolean(profile?.has_api_key) && profile?.provider === form.provider;
  const keyProfileId = hasStoredKey && profile ? profile.id : null;
  const newKey = form.apiKey.trim();
  // Backend từ chối lưu khoá khi chưa đặt CONFIG_ENCRYPTION_KEY (422).
  const keyBlocked = Boolean(newKey) && !registry.secret_encryption_enabled;
  const storeDim = registry.embedding_runtime?.vector_dim;
  const dimIssue = kind === "embedding" && form.dimension.trim() !== "" ? embeddingDimIssue(registry, Number(form.dimension)) : null;
  const testable = canTestConnection(kind, form.provider);
  // Kiểm tra/lấy danh sách chỉ dùng khoá đã lưu khi thực sự gửi `profile_id` (xem buildTestPayload).
  const usesStoredKey = Boolean(keyProfileId) && !newKey && !form.clearKey;

  const update = (patch: Partial<ProfileForm>) => {
    setForm((prev) => ({ ...prev, ...patch }));
    setTestResult(null);
  };
  const updateField = (field: ProfileField, value: string) => {
    setForm((prev) => ({ ...prev, [field]: value }));
    setTestResult(null);
  };

  const changeProvider = (provider: string) => {
    const next = switchProvider(kind, form, provider);
    setForm(next);
    setModelList(null);
    setTestResult(null);
    if (autoListsModels(kind, provider)) void fetchModels(next);
    // Đổi sang hãng khác thì huỷ lượt tải tự động còn dở, để danh sách cũ không hiện lại.
    else pending.current?.abort();
  };

  // Mở hộp thoại sửa hồ sơ Ollama: tải sẵn danh sách mô hình như khi vừa chọn nhà cung cấp.
  useEffect(() => {
    if (autoListsModels(kind, form.provider)) void fetchModels();
    // Chỉ chạy lúc mở hộp thoại; đổi nhà cung cấp đã tự tải trong changeProvider.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const startRequest = () => {
    pending.current?.abort();
    const controller = new AbortController();
    pending.current = controller;
    return controller;
  };

  const fetchModels = async (current: ProfileForm = form) => {
    const controller = startRequest();
    setListing(true);
    try {
      const testPayload = buildTestPayload(kind, current, keyProfileId);
      const result = await modelsApi.listProviderModels(
        {
          kind,
          provider: current.provider,
          base_url: testPayload.base_url,
          api_key: testPayload.api_key,
          profile_id: testPayload.profile_id,
        },
        controller.signal
      );
      setModelList({
        models: result.models,
        message: result.message ?? (result.models.length ? `Nhà cung cấp trả về ${result.models.length} mô hình.` : ""),
        failed: !result.success,
      });
    } catch (err) {
      if (!isAbortError(err)) setModelList({ models: [], message: errorMessage(err), failed: true });
    } finally {
      setListing(false);
    }
  };

  const runTest = async () => {
    const controller = startRequest();
    setTesting(true);
    setTestResult(null);
    try {
      setTestResult(await modelsApi.test(kind, buildTestPayload(kind, form, keyProfileId), controller.signal));
    } catch (err) {
      if (!isAbortError(err)) setTestResult({ success: false, message: errorMessage(err) });
    } finally {
      setTesting(false);
    }
  };

  const submit = async (event: FormEvent) => {
    event.preventDefault();
    if (keyBlocked) return;
    setBusy(true);
    setError("");
    try {
      const payload = buildProfilePayload(kind, form, editing);
      const next = editing ? await modelsApi.update(profile.id, payload) : await modelsApi.create(kind, payload);
      notify.success(editing ? "Đã lưu hồ sơ" : "Đã thêm hồ sơ", payload.name);
      onSaved(next);
    } catch (err) {
      setError(errorMessage(err));
      setBusy(false);
    }
  };

  const title = `${editing ? "Sửa" : "Thêm"} hồ sơ ${KIND_LABELS[kind]}`;

  return (
    <Dialog open={open} onOpenChange={(next) => !busy && onOpenChange(next)}>
      <DialogContent className="max-h-[90dvh] overflow-y-auto sm:max-w-xl">
        <form onSubmit={submit} className="grid gap-5">
          <DialogHeader>
            <DialogTitle>{title}</DialogTitle>
            <DialogDescription>
              {editing
                ? "Lưu xong áp dụng ngay nếu hồ sơ đang được dùng. Không ghi vào tệp .env."
                : "Lưu không tự kích hoạt hồ sơ. Không ghi vào tệp .env."}
            </DialogDescription>
          </DialogHeader>

          <div className="grid gap-1.5">
            <Label htmlFor={`${uid}-name`}>
              Tên hiển thị <RequiredMark />
            </Label>
            <Input
              id={`${uid}-name`}
              value={form.name}
              onChange={(e) => update({ name: e.target.value })}
              maxLength={100}
              required
              aria-required="true"
              placeholder="Ví dụ: Qwen3 8B · Ollama"
            />
          </div>

          <div className="grid gap-1.5">
            <Label htmlFor={`${uid}-provider`}>Nhà cung cấp</Label>
            <div className="flex items-center gap-2">
            <ProviderLogo provider={form.provider} size={36} />
            <Select value={form.provider} onValueChange={changeProvider}>
              <SelectTrigger
                id={`${uid}-provider`}
                aria-label="Nhà cung cấp"
                aria-describedby={`${uid}-provider-hint`}
                className="w-full"
              >
                <SelectValue />
              </SelectTrigger>
              <SelectContent>
                {PROVIDERS[kind].map((item) => (
                  <SelectItem key={item.id} value={item.id}>
                    {item.label}
                  </SelectItem>
                ))}
              </SelectContent>
            </Select>
            </div>
            <p id={`${uid}-provider-hint`} className="text-xs text-muted-foreground">
              Đổi nhà cung cấp sẽ bỏ giá trị của các trường không còn dùng.
            </p>
          </div>

          {fields.map(({ field, required }) => {
            const inputId = `${uid}-${field}`;
            const hintId = `${inputId}-hint`;
            const isModel = field === "model";
            const serverUrl = Boolean(spec?.serverUrl);
            const canList = isModel && (spec?.listModels !== undefined || serverUrl);
            const hint =
              field === "dimension"
                ? dimensionHint(dimIssue, storeDim)
                : isModel && serverUrl
                  ? "Mô hình đã tải trên máy chủ Ollama của backend (OLLAMA_BASE_URL); không cần Base URL hay API key."
                  : isModel && canList
                    ? "Chọn từ danh sách nhà cung cấp trả về, hoặc gõ tên mô hình."
                    : "";
            return (
              <div key={field} className="grid gap-1.5">
                <Label htmlFor={inputId}>
                  {FIELD_LABELS[field]} {required ? <RequiredMark /> : <span className="font-normal text-muted-foreground">(không bắt buộc)</span>}
                </Label>
                <div className="flex gap-2">
                  <Input
                    id={inputId}
                    value={form[field]}
                    onChange={(e) => updateField(field, e.target.value)}
                    required={required}
                    aria-required={required ? "true" : undefined}
                    aria-describedby={hint ? hintId : undefined}
                    type={field === "dimension" ? "number" : field === "base_url" || field === "endpoint" ? "url" : "text"}
                    min={field === "dimension" ? 1 : undefined}
                    inputMode={field === "dimension" ? "numeric" : undefined}
                    placeholder={spec?.placeholders?.[field] ?? PLACEHOLDERS[field]}
                    className={cn(isModel || field === "base_url" ? "text-[13px]" : undefined)}
                  />
                  {canList ? (
                    <Button
                      type="button"
                      variant="outline"
                      onClick={() => void fetchModels()}
                      disabled={listing || (spec?.listModels === "required" && !form.base_url.trim())}
                    >
                      {listing ? <Loader2 className="animate-spin" aria-hidden="true" /> : <RefreshCw aria-hidden="true" />}
                      {serverUrl && modelList ? "Tải lại" : "Lấy danh sách"}
                    </Button>
                  ) : null}
                </div>
                {hint ? (
                  <p id={hintId} className={cn("text-xs", dimIssue && field === "dimension" ? "text-amber-800" : "text-muted-foreground")}>
                    {hint}
                  </p>
                ) : null}
                {isModel && modelList ? <ModelChoices list={modelList} value={form.model} onPick={(model) => update({ model })} /> : null}
              </div>
            );
          })}

          {keyMode !== "none" ? (
            <div className="grid gap-1.5">
              <Label htmlFor={`${uid}-key`}>
                API key {keyMode === "required" && !hasStoredKey ? <RequiredMark /> : null}
              </Label>
              <Input
                id={`${uid}-key`}
                type="password"
                autoComplete="off"
                value={form.apiKey}
                onChange={(e) => update({ apiKey: e.target.value, clearKey: false })}
                disabled={form.clearKey}
                placeholder={hasStoredKey ? "•••• đã lưu trên máy chủ" : undefined}
                aria-describedby={`${uid}-key-hint`}
              />
              <p id={`${uid}-key-hint`} className="text-xs text-muted-foreground">
                {hasStoredKey
                  ? "Để trống để giữ khoá hiện tại. Khoá không bao giờ hiển thị lại."
                  : keyHint(kind, form.provider, keyMode)}
              </p>
              {hasStoredKey ? (
                <label className="inline-flex min-h-8 cursor-pointer items-center gap-2 text-sm text-muted-foreground">
                  <input
                    type="checkbox"
                    checked={form.clearKey}
                    onChange={(e) => update({ clearKey: e.target.checked, apiKey: "" })}
                    className="size-4 accent-[var(--primary)]"
                  />
                  Xóa khoá đã lưu khi lưu hồ sơ
                </label>
              ) : null}
              {keyBlocked ? (
                <div role="alert" className="flex items-start gap-2.5 rounded-lg border border-amber-300/70 bg-amber-50 px-3 py-2.5 text-[13px] text-amber-950">
                  <AlertTriangle className="mt-0.5 size-4 shrink-0 text-amber-700" aria-hidden="true" />
                  <span>
                    Máy chủ chưa đặt <code>CONFIG_ENCRYPTION_KEY</code> nên không lưu được khoá. Khoá vừa nhập chỉ dùng để kiểm tra kết
                    nối; xóa khoá hoặc đặt biến này trước khi lưu.
                  </span>
                </div>
              ) : null}
            </div>
          ) : null}

          <section aria-labelledby={`${uid}-test`} className="grid gap-3 rounded-xl border bg-muted/40 p-4">
            <div className="flex flex-wrap items-center gap-x-3 gap-y-2">
              <div className="min-w-[220px] flex-1">
                <h3 id={`${uid}-test`} className="text-sm font-semibold">
                  Kiểm tra kết nối
                </h3>
                <p className="text-xs text-muted-foreground">
                  {testable
                    ? `Gửi một yêu cầu thử với giá trị đang nhập, không lưu gì.${usesStoredKey ? " Ô khoá trống nên dùng khoá đã lưu." : ""}`
                    : "Mô hình chạy ngay trong backend nên không kiểm tra kết nối qua API được."}
                </p>
              </div>
              {testable ? (
                <Button type="button" variant="outline" size="sm" onClick={runTest} disabled={testing}>
                  {testing ? <Loader2 className="animate-spin" aria-hidden="true" /> : <Plug aria-hidden="true" />}
                  Kiểm tra kết nối
                </Button>
              ) : null}
            </div>
            {testResult ? <TestResult result={testResult} /> : null}
          </section>

          {error ? <ErrorAlert message={error} guidance="" /> : null}

          <DialogFooter>
            <Button type="button" variant="outline" onClick={() => onOpenChange(false)} disabled={busy}>
              Hủy
            </Button>
            <Button type="submit" disabled={busy || keyBlocked}>
              {busy ? <Loader2 className="animate-spin" aria-hidden="true" /> : null}
              {editing ? "Lưu thay đổi" : "Thêm hồ sơ"}
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  );
}

function RequiredMark() {
  return (
    <span className="text-destructive" aria-hidden="true">
      *
    </span>
  );
}

function dimensionHint(issue: EmbeddingDimIssue, storeDim: number | undefined): string {
  if (issue?.type === "over_store")
    return `Kho vector chỉ có ${issue.storeDim} chiều (VECTOR_DIM): backend sẽ từ chối kích hoạt hồ sơ này. Chọn số chiều nhỏ hơn nếu mô hình hỗ trợ.`;
  if (issue?.type === "differs")
    return `Mô hình đang chạy tạo ${issue.runningDim} chiều: kích hoạt hồ sơ này cần nhúng lại toàn kho.`;
  if (storeDim) return `Phải đúng số chiều mô hình trả về, tối đa ${storeDim} (cỡ kho vector); nhỏ hơn thì được đệm 0.`;
  return "Phải đúng số chiều mô hình trả về.";
}

function keyHint(kind: ModelKind, provider: string, mode: "optional" | "required"): string {
  if (mode === "required") return "Bắt buộc với nhà cung cấp này. Khoá không bao giờ hiển thị lại.";
  if (kind === "llm" && provider !== "openai_compatible") return "Để trống thì dùng khoá trong tệp .env.";
  return "Để trống nếu máy chủ không yêu cầu khoá.";
}

function ModelChoices({ list, value, onPick }: { list: ModelList; value: string; onPick: (model: string) => void }) {
  return (
    <div className="grid gap-2">
      {list.message ? (
        <p role={list.failed ? "alert" : "status"} className={cn("text-xs", list.failed ? "text-destructive" : "text-muted-foreground")}>
          {list.message}
        </p>
      ) : null}
      {list.models.length ? (
        <div role="group" aria-label="Mô hình nhà cung cấp trả về" className="flex max-h-40 flex-wrap gap-1.5 overflow-y-auto">
          {list.models.map((model) => {
            const picked = model === value;
            return (
              <button
                key={model}
                type="button"
                aria-pressed={picked}
                onClick={() => onPick(model)}
                className={cn(
                  "min-h-8 rounded-md border px-2.5 text-xs transition-colors",
                  picked
                    ? "border-[var(--primary)] bg-[var(--primary-soft)] text-[var(--primary)]"
                    : "border-input bg-background hover:bg-muted"
                )}
              >
                {model}
              </button>
            );
          })}
        </div>
      ) : null}
    </div>
  );
}

function TestResult({ result }: { result: ConnectionTestResult }) {
  const Icon = result.success ? CheckCircle2 : XCircle;
  const latency = result.latency_ms != null ? ` · ${Math.round(result.latency_ms)} ms` : "";
  return (
    <div
      role={result.success ? "status" : "alert"}
      className={cn(
        "flex items-start gap-2.5 rounded-lg border px-3 py-2.5 text-[13px]",
        result.success ? "border-teal-300/70 bg-teal-50 text-teal-950" : "border-[#f5cdc8] bg-[var(--destructive-soft)] text-[#7a1a12]"
      )}
    >
      <Icon className={cn("mt-0.5 size-4 shrink-0", result.success ? "text-teal-700" : undefined)} aria-hidden="true" />
      <div className="min-w-0 space-y-1">
        <p className="font-medium">
          {result.success ? "Kết nối được" : "Không kết nối được"}
          {latency}
        </p>
        {result.message ? <p>{result.message}</p> : null}
        {result.sample_output ? (
          <p className="break-words text-xs opacity-80">Mẫu: {result.sample_output}</p>
        ) : null}
      </div>
    </div>
  );
}
