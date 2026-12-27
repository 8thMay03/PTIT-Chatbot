import { useId, useState } from "react";
import { Calendar as CalendarIcon } from "lucide-react";
import { cn } from "@/lib/utils";
import { Button, buttonVariants } from "@/components/ui/button";
import { Calendar } from "@/components/ui/calendar";
import { Label } from "@/components/ui/label";
import { Popover, PopoverContent, PopoverTrigger } from "@/components/ui/popover";

function parseIsoDate(iso: string): Date | undefined {
  const match = /^(\d{4})-(\d{2})-(\d{2})$/.exec(iso);
  if (!match) return undefined;
  return new Date(Number(match[1]), Number(match[2]) - 1, Number(match[3]));
}

function toIsoDate(date: Date): string {
  const y = date.getFullYear();
  const m = String(date.getMonth() + 1).padStart(2, "0");
  const d = String(date.getDate()).padStart(2, "0");
  return `${y}-${m}-${d}`;
}

function formatDisplayDate(iso: string): string {
  const match = /^(\d{4})-(\d{2})-(\d{2})$/.exec(iso);
  return match ? `${match[3]}/${match[2]}/${match[1]}` : iso;
}

/** Trường chọn ngày dạng Calendar popover, trả ISO YYYY-MM-DD. */
export function DatePickerField({
  label,
  hint,
  value,
  onChange,
  placeholder = "Chọn ngày",
  clearable = false,
}: {
  label: string;
  hint?: string;
  value: string;
  onChange: (iso: string) => void;
  placeholder?: string;
  clearable?: boolean;
}) {
  const id = useId();
  const [open, setOpen] = useState(false);
  const selected = parseIsoDate(value);

  return (
    <div className="space-y-1.5">
      <Label htmlFor={id}>
        {label}
        {hint ? <span className="font-normal text-muted-foreground"> {hint}</span> : null}
      </Label>
      <Popover open={open} onOpenChange={setOpen}>
        <PopoverTrigger
          id={id}
          type="button"
          aria-label={label}
          className={cn(
            buttonVariants({ variant: "outline" }),
            "h-9 w-full justify-between px-3 font-normal",
            !value && "text-muted-foreground"
          )}
        >
          <span>{value ? formatDisplayDate(value) : placeholder}</span>
          <CalendarIcon className="size-4 opacity-60" aria-hidden="true" />
        </PopoverTrigger>
        <PopoverContent className="w-auto p-0" align="start">
          <Calendar
            mode="single"
            selected={selected}
            defaultMonth={selected}
            captionLayout="dropdown"
            onSelect={(date) => {
              onChange(date ? toIsoDate(date) : "");
              setOpen(false);
            }}
          />
          {clearable && value ? (
            <div className="border-t p-2 text-right">
              <Button
                type="button"
                variant="ghost"
                size="sm"
                className="h-7 text-xs"
                onClick={() => {
                  onChange("");
                  setOpen(false);
                }}
              >
                Xóa ngày
              </Button>
            </div>
          ) : null}
        </PopoverContent>
      </Popover>
    </div>
  );
}
