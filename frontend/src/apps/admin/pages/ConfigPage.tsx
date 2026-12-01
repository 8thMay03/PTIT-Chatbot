import { useEffect, useState } from "react";
import { AlertTriangle } from "lucide-react";
import { motion } from "motion/react";
import { ErrorAlert, useMotionPresets } from "@/components/common";
import { notify } from "@/lib/notify";
import { experiment as experimentApi, models as modelsApi } from "@/api/admin";
import { errorMessage } from "@/api/errors";
import type { ExperimentConfig, ModelRegistry } from "@/api/types";
import { ExperimentFlagsCard } from "@/apps/admin/components/ExperimentFlagsCard";
import { ModelsCard } from "@/apps/admin/components/ModelsCard";
import { UnsavedChangesBar } from "@/apps/admin/components/UnsavedChangesBar";
import { CONFIG_ROWS, MODEL_KINDS } from "@/apps/admin/lib/configRows";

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
      ? CONFIG_ROWS.filter((row) => config[row.key] !== baselineConfig[row.key]).length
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
        <ExperimentFlagsCard config={config} onChange={setConfig} />
        <ModelsCard registry={registry} active={active} onChange={setActive} />
      </div>

      <UnsavedChangesBar count={dirtyCount} busy={busy} canSave={Boolean(config)} onRevert={revert} onSave={save} />
    </motion.div>
  );
}
