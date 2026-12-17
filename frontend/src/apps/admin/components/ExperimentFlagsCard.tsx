import type { Dispatch, SetStateAction } from "react";
import { cn } from "@/lib/utils";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Switch } from "@/components/ui/switch";
import { ToggleGroup, ToggleGroupItem } from "@/components/ui/toggle-group";
import type { ExperimentConfig } from "@/api/types";
import { CONFIG_ROWS, visibleOptions, resetChoicesMissingFlag } from "@/apps/admin/lib/configRows";

interface Props {
  config: ExperimentConfig | null;
  onChange: Dispatch<SetStateAction<ExperimentConfig | null>>;
}

/** Thẻ "Tham số pipeline RAG": 6 cờ Bảng 2.25 (A8). */
export function ExperimentFlagsCard({ config, onChange }: Props) {
  return (
    <Card className="py-5">
      <CardHeader className="pb-3">
        <CardTitle className="text-sm font-medium">Tham số pipeline RAG</CardTitle>
        <CardDescription className="text-xs">Áp dụng trực tiếp khi sinh viên đặt câu hỏi mới</CardDescription>
      </CardHeader>
      <CardContent className="grid grid-cols-1 gap-3 md:grid-cols-2">
        {config
          ? CONFIG_ROWS.map((row) => (
              <div key={row.key} className="flex flex-col justify-between gap-3 rounded-xl border bg-background p-4">
                <div className="flex items-start justify-between gap-3">
                  <div className="min-w-0">
                    <div className="text-[14px] font-medium leading-snug text-foreground">{row.label}</div>
                    <div className="mt-0.5 text-[11.5px] text-muted-foreground">{row.name}</div>
                  </div>
                  {row.kind === "flag" ? (
                    <Switch
                      checked={config[row.key]}
                      aria-label={row.label}
                      onCheckedChange={(checked) =>
                        onChange((prev) => (prev ? resetChoicesMissingFlag({ ...prev, [row.key]: checked }) : prev))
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
                          onChange((prev) => (prev ? ({ ...prev, [row.key]: next } as ExperimentConfig) : prev));
                        }
                      }}
                    >
                      {visibleOptions(row.options, config).map((option) => {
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
  );
}
