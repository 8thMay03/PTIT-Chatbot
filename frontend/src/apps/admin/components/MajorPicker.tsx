import { useState } from "react";
import { Check, Plus } from "lucide-react";
import { cn } from "@/lib/utils";
import { Button, buttonVariants } from "@/components/ui/button";
import {
  Command,
  CommandEmpty,
  CommandGroup,
  CommandInput,
  CommandItem,
  CommandList,
} from "@/components/ui/command";
import { Popover, PopoverContent, PopoverTrigger } from "@/components/ui/popover";
import type { AudienceValue } from "@/apps/admin/lib/ingest";
import { MAJORS, majorName } from "@/lib/majors";

function toggle(list: string[], item: string): string[] {
  return list.includes(item) ? list.filter((x) => x !== item) : [...list, item];
}

export function MajorPicker({ value, onChange }: { value: AudienceValue; onChange: (v: AudienceValue) => void }) {
  const [open, setOpen] = useState(false);
  const selected = new Set(value.majors);
  const available = MAJORS.filter((item) => !selected.has(item.code));

  return (
    <>
      <Button
        type="button"
        size="sm"
        variant={value.majors.length === 0 ? "default" : "outline"}
        className="h-7 rounded-full px-3 text-xs font-normal"
        aria-pressed={value.majors.length === 0}
        onClick={() => onChange({ ...value, majors: [] })}
      >
        Tất cả ngành
      </Button>
      {value.majors.map((major) => (
        <Button
          key={major}
          type="button"
          size="sm"
          variant="default"
          className="h-7 rounded-full px-3 text-xs font-normal"
          aria-pressed="true"
          onClick={() => onChange({ ...value, majors: toggle(value.majors, major) })}
        >
          {majorName(major)} ×
        </Button>
      ))}
      <Popover open={open} onOpenChange={setOpen}>
        <PopoverTrigger
          type="button"
          aria-label="Thêm ngành"
          disabled={available.length === 0}
          className={cn(buttonVariants({ variant: "outline", size: "sm" }), "h-7 rounded-full px-3 text-xs font-normal")}
        >
          <Plus className="size-3" aria-hidden="true" />
          Thêm ngành…
        </PopoverTrigger>
        <PopoverContent className="w-72 p-0" align="start">
          <Command>
            <CommandInput placeholder="Tìm ngành theo tên hoặc mã..." />
            <CommandList>
              <CommandEmpty>Không tìm thấy ngành.</CommandEmpty>
              <CommandGroup>
                {MAJORS.map((item) => {
                  const isPicked = selected.has(item.code);
                  return (
                    <CommandItem
                      key={item.code}
                      value={`${item.name} ${item.code}`}
                      onSelect={() => {
                        onChange({ ...value, majors: toggle(value.majors, item.code) });
                      }}
                    >
                      <Check className={cn("size-3.5 text-primary", isPicked ? "opacity-100" : "opacity-0")} aria-hidden="true" />
                      <span className="truncate">{item.name} ({item.code})</span>
                    </CommandItem>
                  );
                })}
              </CommandGroup>
            </CommandList>
          </Command>
        </PopoverContent>
      </Popover>
    </>
  );
}
