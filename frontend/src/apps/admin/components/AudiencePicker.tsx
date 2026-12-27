import { cn } from "@/lib/utils";
import { Button } from "@/components/ui/button";
import { Label } from "@/components/ui/label";
import { ToggleGroup, ToggleGroupItem } from "@/components/ui/toggle-group";
import { recentCohorts, type AudienceValue } from "@/apps/admin/lib/ingest";
import { MajorPicker } from "./MajorPicker";

/** Chọn đối tượng áp dụng (UC07 b1): khóa (ToggleGroup) và ngành (Command multi-select), gửi mã lên CSDL. */
export function AudiencePicker({
  value,
  onChange,
  compact,
}: {
  value: AudienceValue;
  onChange: (v: AudienceValue) => void;
  compact?: boolean;
}) {
  const cohorts = [...new Set([...recentCohorts(), ...value.cohorts])].sort();
  return (
    <div className="space-y-3">
      <div className="space-y-1.5">
        <Label className="text-xs text-muted-foreground">{compact ? "Đối tượng áp dụng" : "Khóa tuyển sinh"}</Label>
        <div className="flex flex-wrap items-center gap-1.5">
          <Button
            type="button"
            size="sm"
            variant={value.cohorts.length === 0 ? "default" : "outline"}
            className="h-7 rounded-full px-3 text-xs font-normal"
            aria-pressed={value.cohorts.length === 0}
            onClick={() => onChange({ ...value, cohorts: [] })}
          >
            Tất cả khóa
          </Button>
          <ToggleGroup
            type="multiple"
            spacing={1}
            value={value.cohorts}
            onValueChange={(next) => onChange({ ...value, cohorts: next })}
            className="flex flex-wrap items-center gap-1.5"
          >
            {cohorts.map((cohort) => {
              const active = value.cohorts.includes(cohort);
              return (
                <ToggleGroupItem
                  key={cohort}
                  value={cohort}
                  variant="outline"
                  size="sm"
                  aria-pressed={active}
                  className={cn(
                    "h-7 rounded-full px-3 text-xs font-normal",
                    active && "border-primary bg-primary text-primary-foreground hover:bg-primary/90 hover:text-primary-foreground"
                  )}
                >
                  {cohort}
                </ToggleGroupItem>
              );
            })}
          </ToggleGroup>
          {compact ? <MajorPicker value={value} onChange={onChange} /> : null}
        </div>
      </div>
      {compact ? null : (
        <div className="space-y-1.5">
          <Label className="text-xs text-muted-foreground">Ngành học</Label>
          <div className="flex flex-wrap items-center gap-1.5">
            <MajorPicker value={value} onChange={onChange} />
          </div>
        </div>
      )}
    </div>
  );
}
