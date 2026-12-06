import { useId } from "react";
import { Loader2 } from "lucide-react";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Label } from "@/components/ui/label";
import type { ModelRegistry, QueryReasoningEffort } from "@/api/types";
import { runningModel } from "@/apps/admin/lib/modelCatalog";

// Giá trị rỗng của <select>: profile → dùng model trả lời; mức suy luận → không gửi.
const NONE_VALUE = "";

const EFFORT_OPTIONS: { value: QueryReasoningEffort | typeof NONE_VALUE; label: string }[] = [
  { value: "none", label: "Tắt suy luận (khuyến nghị)" },
  { value: "low", label: "Thấp" },
  { value: "medium", label: "Trung bình" },
  { value: "high", label: "Cao" },
  { value: NONE_VALUE, label: "Để mô hình tự quyết" },
];

const SELECT_CLASS =
  "h-9 w-full rounded-md border border-input bg-transparent px-3 text-sm shadow-xs outline-none focus-visible:border-ring focus-visible:ring-[3px] focus-visible:ring-ring/50 disabled:opacity-60";

/**
 * Thẻ "Mô hình xử lý truy vấn": hồ sơ LLM và mức suy luận cho sửa câu, viết lại truy vấn, phân rã câu
 * hỏi và multi-query. Đổi ô nào là lưu ngay, như nút "Dùng hồ sơ này".
 */
export function QueryLlmCard({
  registry,
  saving,
  onChange,
}: {
  registry: ModelRegistry;
  saving: boolean;
  onChange: (profileId: string | null, reasoningEffort: QueryReasoningEffort | null) => void;
}) {
  const uid = useId();
  const profiles = registry.profiles.filter((item) => item.kind === "llm");
  const selection = registry.query_llm ?? { profile_id: null, reasoning_effort: "none" };
  const chat = runningModel(registry, "llm");
  const chatLabel = chat.model ? `Dùng mô hình trả lời (${chat.model})` : "Dùng mô hình trả lời";

  return (
    <Card className="gap-4 py-5" role="region" aria-labelledby={`${uid}-title`}>
      <CardHeader>
        <CardTitle id={`${uid}-title`} className="flex items-center gap-2 text-[15px] font-semibold">
          Mô hình xử lý truy vấn
          {saving ? <Loader2 className="size-4 animate-spin text-muted-foreground" aria-label="Đang lưu" /> : null}
        </CardTitle>
        <CardDescription className="text-[13px]">
          Dùng cho sửa chính tả, viết lại truy vấn, phân rã câu hỏi và multi-query trước khi tìm kiếm. Nên chọn mô
          hình nhỏ, nhanh, không suy luận: các bước này giới hạn số token thấp nên mô hình suy luận dễ trả rỗng.
          Bật/tắt từng bước ở tab Chatbot.
        </CardDescription>
      </CardHeader>
      <CardContent className="grid gap-4 sm:grid-cols-2">
        <div className="grid content-start gap-1.5">
          <Label htmlFor={`${uid}-profile`}>Hồ sơ LLM</Label>
          <select
            id={`${uid}-profile`}
            className={SELECT_CLASS}
            value={selection.profile_id ?? NONE_VALUE}
            disabled={saving}
            onChange={(e) => onChange(e.target.value || null, selection.reasoning_effort)}
          >
            <option value={NONE_VALUE}>{chatLabel}</option>
            {profiles.map((profile) => (
              <option key={profile.id} value={profile.id}>
                {profile.model ? `${profile.name} · ${profile.model}` : profile.name}
              </option>
            ))}
          </select>
        </div>
        <div className="grid content-start gap-1.5">
          <Label htmlFor={`${uid}-effort`}>Mức suy luận</Label>
          <select
            id={`${uid}-effort`}
            className={SELECT_CLASS}
            value={selection.reasoning_effort ?? NONE_VALUE}
            disabled={saving}
            aria-describedby={`${uid}-effort-hint`}
            onChange={(e) => onChange(selection.profile_id, (e.target.value || null) as QueryReasoningEffort | null)}
          >
            {EFFORT_OPTIONS.map((option) => (
              <option key={option.value || "auto"} value={option.value}>
                {option.label}
              </option>
            ))}
          </select>
          <p id={`${uid}-effort-hint`} className="text-xs text-muted-foreground">
            Mô hình không hỗ trợ tham số này thì tự gọi lại không kèm nó.
          </p>
        </div>
      </CardContent>
    </Card>
  );
}
