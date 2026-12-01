import type { Dispatch, SetStateAction } from "react";
import { Card, CardContent, CardDescription, CardFooter, CardHeader, CardTitle } from "@/components/ui/card";
import { Label } from "@/components/ui/label";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import type { ModelRegistry } from "@/api/types";
import { DEFAULT_MODEL, MODEL_KINDS } from "@/apps/admin/lib/configRows";

interface Props {
  registry: ModelRegistry | null;
  active: Record<string, string>;
  onChange: Dispatch<SetStateAction<Record<string, string>>>;
}

/** Thẻ "Mô hình": chọn cấu hình LLM / nhúng / xếp hạng lại đang kích hoạt (A8). */
export function ModelsCard({ registry, active, onChange }: Props) {
  return (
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
                onValueChange={(val) => onChange((prev) => ({ ...prev, [kind]: val === DEFAULT_MODEL ? "" : val }))}
              >
                <SelectTrigger aria-label={label} className="w-full">
                  <SelectValue />
                </SelectTrigger>
                <SelectContent>
                  <SelectItem value={DEFAULT_MODEL}>{kind === "reranker" ? "Heuristic" : "Theo cấu hình .env"}</SelectItem>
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
  );
}
