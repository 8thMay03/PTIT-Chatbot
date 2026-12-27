import { useEffect, useState } from "react";
import { AlertTriangle } from "lucide-react";
import { ErrorAlert } from "@/components/common";
import { notify } from "@/lib/notify";
import { experiment as experimentApi, models as modelsApi } from "@/api/admin";
import { errorMessage } from "@/api/errors";
import type { ExperimentConfig, ModelRegistry } from "@/api/types";
import { ExperimentFlagsCard } from "@/apps/admin/components/ExperimentFlagsCard";
import { ModelsCard } from "@/apps/admin/components/ModelsCard";
import { UnsavedChangesBar } from "@/apps/admin/components/UnsavedChangesBar";
import { CONFIG_ROWS } from "@/apps/admin/lib/configRows";

/**
 * Tab "Chatbot" (mã `experiment`): cờ Bảng 2.25 (mục 2.7.1). Mô hình chỉ hiển thị; đổi ở tab Mô hình.
 * Vẫn mounted khi ẩn; mỗi lần hiện lại thì tải lại registry vì tab Mô hình có thể đã đổi hồ sơ.
 */
export function ExperimentTab({ active = true }: { active?: boolean }) {
  const [config, setConfig] = useState<ExperimentConfig | null>(null);
  const [baselineConfig, setBaselineConfig] = useState<ExperimentConfig | null>(null);
  const [registry, setRegistry] = useState<ModelRegistry | null>(null);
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
    return () => controller.abort();
  }, []);

  useEffect(() => {
    if (!active) return;
    const controller = new AbortController();
    modelsApi
      .registry(controller.signal)
      .then(setRegistry)
      .catch(() => undefined);
    return () => controller.abort();
  }, [active]);

  const dirtyCount =
    config && baselineConfig ? CONFIG_ROWS.filter((row) => config[row.key] !== baselineConfig[row.key]).length : 0;

  const revert = () => {
    if (baselineConfig) setConfig(baselineConfig);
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
    <div className="space-y-6 pb-20">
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
        <ModelsCard registry={registry} />
      </div>

      <UnsavedChangesBar count={dirtyCount} busy={busy} canSave={Boolean(config)} onRevert={revert} onSave={save} />
    </div>
  );
}
