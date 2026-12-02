import { ArrowRight } from "lucide-react";
import { Card, CardContent, CardDescription, CardFooter, CardHeader, CardTitle } from "@/components/ui/card";
import type { ModelRegistry } from "@/api/types";
import { MODEL_KINDS } from "@/apps/admin/lib/configRows";
import { activeLabel } from "@/apps/admin/lib/modelCatalog";
import { navigate, paths } from "@/apps/admin/lib/nav";

/** Thẻ "Mô hình" ở tab Thực nghiệm: chỉ hiển thị mô hình đang dùng; đổi ở tab Mô hình. */
export function ModelsCard({ registry }: { registry: ModelRegistry | null }) {
  const modelsPath = paths.configTab("models");
  return (
    <Card className="py-5">
      <CardHeader className="pb-3">
        <CardTitle className="text-sm font-medium">Mô hình đang dùng</CardTitle>
        <CardDescription className="text-xs">Áp dụng cho mọi lần đo trên máy chủ này</CardDescription>
      </CardHeader>
      <CardContent>
        <dl className="space-y-3">
          {MODEL_KINDS.map(({ kind, label }) => (
            <div key={kind} className="space-y-0.5">
              <dt className="text-xs text-muted-foreground">{label}</dt>
              <dd className="truncate text-sm font-medium">{registry ? activeLabel(registry, kind) : "—"}</dd>
            </div>
          ))}
        </dl>
      </CardContent>
      <CardFooter className="border-t pt-4">
        <a
          href={modelsPath}
          onClick={(event) => {
            event.preventDefault();
            navigate(modelsPath);
          }}
          className="inline-flex items-center gap-1.5 text-sm font-medium text-[var(--primary)] hover:underline"
        >
          Đổi mô hình ở tab Mô hình
          <ArrowRight className="size-3.5" aria-hidden="true" />
        </a>
      </CardFooter>
    </Card>
  );
}
