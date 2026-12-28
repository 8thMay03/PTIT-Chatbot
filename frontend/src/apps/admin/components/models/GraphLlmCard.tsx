import { useId } from "react";
import { Loader2 } from "lucide-react";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Label } from "@/components/ui/label";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import type { ModelRegistry } from "@/api/types";

// Radix Select không cho SelectItem value rỗng.
const NONE_VALUE = "__none__";

/**
 * Thẻ "Mô hình trích quan hệ quy chế": hồ sơ LLM đọc Sổ tay sinh viên để dựng đồ thị quy chế. Khác thẻ
 * xử lý truy vấn, chưa chọn thì không có mô hình thay thế, vì trích cả sổ tay có thể tốn tiền.
 */
export function GraphLlmCard({
  registry,
  saving,
  onChange,
}: {
  registry: ModelRegistry;
  saving: boolean;
  onChange: (profileId: string | null) => void;
}) {
  const uid = useId();
  const profiles = registry.profiles.filter((item) => item.kind === "llm");

  return (
    <Card className="gap-4 py-5" role="region" aria-labelledby={`${uid}-title`}>
      <CardHeader>
        <CardTitle id={`${uid}-title`} className="flex items-center gap-2 text-[15px] font-semibold">
          Mô hình trích quan hệ quy chế
          {saving ? <Loader2 className="size-4 animate-spin text-muted-foreground" aria-label="Đang lưu" /> : null}
        </CardTitle>
        <CardDescription className="text-[13px]">
          Đọc từng đoạn của Sổ tay sinh viên để dựng đồ thị quy chế, chạy một lần khi dựng và khi tài liệu đổi. Không
          dùng khi sinh viên hỏi. Mỗi đoạn là một lượt gọi nên mô hình trả phí sẽ tốn tiền.
        </CardDescription>
      </CardHeader>
      <CardContent className="grid gap-4 sm:grid-cols-2">
        <div className="grid content-start gap-1.5">
          <Label htmlFor={`${uid}-profile`}>Hồ sơ LLM</Label>
          <Select
            value={registry.graph_llm?.profile_id ?? NONE_VALUE}
            disabled={saving}
            onValueChange={(value) => onChange(value === NONE_VALUE ? null : value)}
          >
            <SelectTrigger id={`${uid}-profile`} aria-label="Hồ sơ LLM" className="w-full">
              <SelectValue />
            </SelectTrigger>
            <SelectContent>
              <SelectItem value={NONE_VALUE}>Chưa chọn (không trích)</SelectItem>
              {profiles.map((profile) => (
                <SelectItem key={profile.id} value={profile.id}>
                  {profile.model ? `${profile.name} · ${profile.model}` : profile.name}
                </SelectItem>
              ))}
            </SelectContent>
          </Select>
        </div>
      </CardContent>
    </Card>
  );
}
