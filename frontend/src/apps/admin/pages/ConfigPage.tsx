import { useState } from "react";
import { motion } from "motion/react";
import { useMotionPresets } from "@/components/common";
import { cn } from "@/lib/utils";
import { CONFIG_TABS, navigate, paths, type ConfigTab } from "@/apps/admin/lib/nav";
import { ExperimentTab } from "@/apps/admin/pages/config/ExperimentTab";
import { ModelsTab } from "@/apps/admin/pages/config/ModelsTab";
import { RetrievalTestTab } from "@/apps/admin/pages/config/RetrievalTestTab";
import { TuningTab } from "@/apps/admin/pages/config/TuningTab";

/** A8: màn Cấu hình, mỗi tab một đường dẫn (mục 2.7.1, model_profiles). */
export function ConfigPage({ tab = "experiment" }: { tab?: ConfigTab }) {
  const presets = useMotionPresets();
  const [tuningOpened, setTuningOpened] = useState(tab === "tuning");
  if (tab === "tuning" && !tuningOpened) setTuningOpened(true);
  return (
    <motion.div {...presets.fade} className="space-y-5">
      <div>
        <h1 className="text-[22px] font-semibold tracking-[-0.02em] text-foreground">Cấu hình</h1>
        <p className="mt-1 text-sm text-muted-foreground">
          Cờ xử lý RAG, tham số và mô hình trên máy chủ thực nghiệm. Thay đổi áp dụng ngay cho toàn hệ thống, không ghi vào tệp .env.
        </p>
      </div>

      <nav aria-label="Mục cấu hình" className="flex gap-1 overflow-x-auto border-b border-[var(--ui-border)]">
        {CONFIG_TABS.map((item) => {
          const href = paths.configTab(item.tab);
          const active = item.tab === tab;
          return (
            <a
              key={item.tab}
              href={href}
              aria-current={active ? "page" : undefined}
              onClick={(event) => {
                event.preventDefault();
                if (!active) navigate(href);
              }}
              className={cn(
                "-mb-px inline-flex h-10 items-center border-b-2 px-3.5 text-sm transition-colors",
                active
                  ? "border-[var(--primary)] font-semibold text-foreground"
                  : "border-transparent font-medium text-muted-foreground hover:text-foreground"
              )}
            >
              {item.label}
            </a>
          );
        })}
      </nav>

      {/* Tab Chatbot luôn mounted (chỉ ẩn) để cờ chưa lưu không mất khi sang tab Mô hình. */}
      <div hidden={tab !== "experiment"}>
        <ExperimentTab active={tab === "experiment"} />
      </div>
      {tab === "models" ? <ModelsTab /> : null}
      {tab === "test" ? <RetrievalTestTab /> : null}
      {/* Tab Tham số mount từ lần mở đầu rồi chỉ ẩn, để ô đang sửa không mất khi đổi tab. */}
      {tuningOpened ? (
        <div hidden={tab !== "tuning"}>
          <TuningTab active={tab === "tuning"} />
        </div>
      ) : null}
    </motion.div>
  );
}
