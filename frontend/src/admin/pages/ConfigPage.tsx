import { useEffect, useState } from "react";
import { AlertTriangle, Loader2 } from "lucide-react";
import { AnimatePresence, motion } from "motion/react";
import { cn } from "cn";
import { EASE_OUT, ErrorAlert, useMotionPresets } from "@/components/app";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardFooter, CardHeader, CardTitle } from "@/components/ui/card";
import { Label } from "@/components/ui/label";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { Switch } from "@/components/ui/switch";
import { ToggleGroup, ToggleGroupItem } from "@/components/ui/toggle-group";
import { notify } from "@/lib/notify";
import { experiment as experimentApi, models as modelsApi } from "../../api/adminApi";
import { errorMessage } from "../../api/http";
import type { ExperimentConfig, ModelRegistry } from "../../api/types";

type FlagKey = "normalization_enabled" | "follow_up_rewrite_enabled" | "reranker_enabled" | "cache_enabled";
type ChoiceKey = "retrieval_mode" | "chunk_strategy";

const DEFAULT_MODEL = "__default__";

// Bảng 2.25: cờ, giá trị, thành phần chịu tác động.
const ROWS: Array<
  | { kind: "flag"; key: FlagKey; label: string; name: string; component: string; note?: string }
  | {
      kind: "choice";
      key: ChoiceKey;
      label: string;
      name: string;
      component: string;
      note?: string;
      options: Array<{ value: string; label: string }>;
    }
> = [
  { kind: "flag", key: "normalization_enabled", label: "Xử lý câu không dấu, viết tắt", name: "NORMALIZATION_ENABLED", component: "bộ chuẩn hóa" },
  { kind: "flag", key: "follow_up_rewrite_enabled", label: "Viết lại câu hỏi nối tiếp", name: "FOLLOW_UP_REWRITE_ENABLED", component: "bộ viết lại câu hỏi" },
  {
    kind: "choice",
    key: "retrieval_mode",
    label: "Chế độ truy xuất",
    name: "RETRIEVAL_MODE",
    component: "bộ truy xuất lai",
    options: [
      { value: "vector", label: "Vector" },
      { value: "bm25", label: "BM25" },
      { value: "hybrid", label: "Lai" },
    ],
  },
  { kind: "flag", key: "reranker_enabled", label: "Xếp hạng lại", name: "RERANKER_ENABLED", component: "bộ xếp hạng lại" },
  { kind: "flag", key: "cache_enabled", label: "Bộ nhớ đệm", name: "CACHE_ENABLED", component: "bộ nhớ đệm" },
  {
    kind: "choice",
    key: "chunk_strategy",
    label: "Cách chia đoạn",
    name: "CHUNK_STRATEGY",
    component: "bộ đoạn được truy xuất",
    note: "Chưa có tác dụng — đang chờ bộ đoạn chia cố định",
    options: [
      { value: "fixed", label: "Cố định" },
      { value: "legal", label: "Theo Điều, Khoản" },
    ],
  },
];

const MODEL_KINDS = [
  { kind: "llm", label: "LLM" },
  { kind: "embedding", label: "Mô hình nhúng" },
  { kind: "reranker", label: "Xếp hạng lại" },
] as const;

/** A8: cấu hình thực nghiệm (mục 2.7.1, Bảng 2.25) và mô hình (model_profiles). */
export function ConfigPage() {
  const presets = useMotionPresets();
  const [config, setConfig] = useState<ExperimentConfig | null>(null);
  const [baselineConfig, setBaselineConfig] = useState<ExperimentConfig | null>(null);
  const [registry, setRegistry] = useState<ModelRegistry | null>(null);
  const [active, setActive] = useState<Record<string, string>>({});
  const [baselineActive, setBaselineActive] = useState<Record<string, string>>({});
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    const controller = new AbortController();
    experimentApi
      .get(controller.signal)
      .then((data) => {
        setConfig(data.experiment);
        setBaselineConfig(data.experiment);
      })
      .catch((err) => !controller.signal.aborted && setError(errorMessage(err)));
    modelsApi
      .registry(controller.signal)
      .then((data) => {
        const nextActive = {
          llm: data.active.llm ?? "",
          embedding: data.active.embedding ?? "",
          reranker: data.active.reranker ?? "",
        };
        setRegistry(data);
        setActive(nextActive);
        setBaselineActive(nextActive);
      })
      .catch(() => undefined);
    return () => controller.abort();
  }, []);

  const dirtyCount =
    (config && baselineConfig
      ? ROWS.filter((row) => config[row.key] !== baselineConfig[row.key]).length
      : 0) +
    MODEL_KINDS.filter(({ kind }) => (active[kind] ?? "") !== (baselineActive[kind] ?? "")).length;

  const revert = () => {
    if (baselineConfig) setConfig(baselineConfig);
    setActive(baselineActive);
    setError("");
  };

  const save = async () => {
    if (!config) return;
    setBusy(true);
    setError("");
    try {
      const saved = await experimentApi.save(config);
      setConfig(saved.experiment);
      setBaselineConfig(saved.experiment);
      let nextBaselineActive = { ...active };
      if (registry) {
        let currentRegistry = registry;
        for (const { kind } of MODEL_KINDS) {
          const next = active[kind] || null;
          if (next !== (currentRegistry.active[kind] ?? null)) {
            currentRegistry = await modelsApi.activate(kind, next);
            setRegistry(currentRegistry);
          }
        }
        nextBaselineActive = {
          llm: currentRegistry.active.llm ?? "",
          embedding: currentRegistry.active.embedding ?? "",
          reranker: currentRegistry.active.reranker ?? "",
        };
        setActive(nextBaselineActive);
      }
      setBaselineActive(nextBaselineActive);
      notify.success("Đã lưu cấu hình", "Bộ nhớ đệm câu trả lời đã được xóa để áp dụng cấu hình mới.");
    } catch (err) {
      const msg = errorMessage(err);
      setError(msg);
      notify.error("Không lưu được cấu hình", msg);
    } finally {
      setBusy(false);
    }
  };

  return (
    <motion.div {...presets.fade} className="space-y-6 pb-20">
      <div>
        <h1 className="text-[22px] font-semibold tracking-[-0.02em] text-foreground">Cấu hình thực nghiệm</h1>
        <p className="mt-1 text-sm text-muted-foreground">
          Điều chỉnh cờ xử lý RAG và mô hình trên máy chủ thực nghiệm
        </p>
      </div>

      <div
        className="flex items-start gap-2.5 rounded-xl border border-amber-300/70 bg-amber-50 px-4 py-3 text-sm text-amber-950"
        role="note"
      >
        <AlertTriangle className="mt-0.5 size-4 shrink-0 text-amber-700" aria-hidden="true" />
        <span>
          Mỗi lần đổi cấu hình, toàn bộ bộ nhớ đệm bị xóa. Chỉ đổi trên máy chủ thực nghiệm; hệ thống phục vụ sinh viên luôn giữ cấu hình đầy đủ. RAG cơ bản:
          chia cố định, chỉ vector, tắt các cờ còn lại.
        </span>
      </div>

      {error ? <ErrorAlert message={error} /> : null}

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-[minmax(0,1fr)_360px] lg:items-start">
        <Card className="py-5">
          <CardHeader className="pb-3">
            <CardTitle className="text-sm font-medium">Tham số pipeline RAG</CardTitle>
            <CardDescription className="text-xs">Áp dụng trực tiếp khi sinh viên đặt câu hỏi mới</CardDescription>
          </CardHeader>
          <CardContent className="grid grid-cols-1 gap-3 md:grid-cols-2">
            {config
              ? ROWS.map((row) => (
                  <div key={row.key} className="flex flex-col justify-between gap-3 rounded-xl border bg-background p-4">
                    <div className="flex items-start justify-between gap-3">
                      <div className="min-w-0">
                        <div className="text-[14px] font-medium leading-snug text-foreground">{row.label}</div>
                        <div className="mt-0.5 font-mono text-[11.5px] text-muted-foreground">{row.name}</div>
                      </div>
                      {row.kind === "flag" ? (
                        <Switch
                          checked={config[row.key]}
                          aria-label={row.label}
                          onCheckedChange={(checked) =>
                            setConfig((prev) => (prev ? { ...prev, [row.key]: checked } : prev))
                          }
                        />
                      ) : (
                        <ToggleGroup
                          type="single"
                          variant="outline"
                          spacing={0}
                          value={config[row.key]}
                          aria-label={row.label}
                          onValueChange={(next) => {
                            if (next) {
                              setConfig((prev) => (prev ? ({ ...prev, [row.key]: next } as ExperimentConfig) : prev));
                            }
                          }}
                        >
                          {row.options.map((option) => {
                            const selected = config[row.key] === option.value;
                            return (
                              <ToggleGroupItem
                                key={option.value}
                                value={option.value}
                                size="sm"
                                className={cn(
                                  "h-7 px-2.5 text-xs font-normal",
                                  selected && "border-primary bg-primary text-primary-foreground hover:bg-primary/90 hover:text-primary-foreground"
                                )}
                              >
                                {option.label}
                              </ToggleGroupItem>
                            );
                          })}
                        </ToggleGroup>
                      )}
                    </div>
                    {row.note ? <p className="text-xs text-muted-foreground">{row.note}</p> : null}
                    <div className="text-xs text-muted-foreground">Thành phần: {row.component}</div>
                  </div>
                ))
              : null}
          </CardContent>
        </Card>

        <Card className="py-5">
          <CardHeader className="pb-3">
            <CardTitle className="text-sm font-medium">Mô hình</CardTitle>
            <CardDescription className="text-xs">Chọn cấu hình mô hình đang kích hoạt</CardDescription>
          </CardHeader>
          <CardContent className="space-y-4">
            {MODEL_KINDS.map(({ kind, label }) => {
              const currentVal = active[kind] ? active[kind] : DEFAULT_MODEL;
              return (
                <div key={kind} className="space-y-1.5">
                  <Label className="text-xs text-muted-foreground">{label}</Label>
                  <Select
                    value={currentVal}
                    onValueChange={(val) =>
                      setActive((prev) => ({ ...prev, [kind]: val === DEFAULT_MODEL ? "" : val }))
                    }
                  >
                    <SelectTrigger aria-label={label} className="w-full">
                      <SelectValue />
                    </SelectTrigger>
                    <SelectContent>
                      <SelectItem value={DEFAULT_MODEL}>
                        {kind === "reranker" ? "Heuristic" : "Theo cấu hình .env"}
                      </SelectItem>
                      {(registry?.profiles ?? [])
                        .filter((profile) => profile.kind === kind)
                        .map((profile) => (
                          <SelectItem key={profile.id} value={profile.id}>
                            {profile.name}
                          </SelectItem>
                        ))}
                    </SelectContent>
                  </Select>
                </div>
              );
            })}
          </CardContent>
          <CardFooter className="border-t pt-4 text-xs text-muted-foreground">
            Khóa API được mã hóa khi lưu trong CSDL.
          </CardFooter>
        </Card>
      </div>

      <AnimatePresence>
        {dirtyCount > 0 ? (
          <motion.div
            key="dirty-bar"
            role="region"
            aria-label="Thay đổi chưa lưu"
            initial={presets.reduced ? { opacity: 0 } : { opacity: 0, y: 20 }}
            animate={presets.reduced ? { opacity: 1 } : { opacity: 1, y: 0 }}
            exit={presets.reduced ? { opacity: 0 } : { opacity: 0, y: 20 }}
            transition={presets.reduced ? { duration: 0.08 } : { duration: 0.3, ease: EASE_OUT }}
            className="fixed inset-x-0 bottom-5 z-30 flex justify-center px-4 pointer-events-none"
          >
            <div className="pointer-events-auto flex flex-wrap items-center gap-3 rounded-xl border border-white/10 bg-[#1c1b1a] px-4 py-2.5 text-sm text-[#fafaf8] shadow-xl">
              <span className="flex items-center gap-2 font-medium tabular-nums">
                <span className="size-2 rounded-full bg-amber-400" aria-hidden="true" />
                {dirtyCount} thay đổi chưa lưu
              </span>
              <div className="flex items-center gap-2">
                <Button
                  type="button"
                  variant="ghost"
                  size="sm"
                  className="h-8 text-[#fafaf8]/80 hover:bg-white/10 hover:text-white"
                  onClick={revert}
                  disabled={busy}
                >
                  Hoàn tác
                </Button>
                <Button type="button" size="sm" className="h-8" onClick={save} disabled={busy || !config}>
                  {busy ? <Loader2 className="size-3.5 animate-spin" aria-hidden="true" /> : null}
                  Lưu cấu hình
                </Button>
              </div>
            </div>
          </motion.div>
        ) : null}
      </AnimatePresence>
    </motion.div>
  );
}
