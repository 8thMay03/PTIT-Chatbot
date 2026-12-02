import { useId } from "react";
import { Label } from "@/components/ui/label";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import type { ParserOption } from "@/api/types";

const PARSER_COPY: Record<string, { label: string; hint: string }> = {
  docling: {
    label: "Docling",
    hint: "Chạy trên máy chủ, miễn phí. Phù hợp tệp DOCX và PDF có sẵn lớp chữ.",
  },
  llamaparse: {
    label: "LlamaParse",
    hint: "Gửi tệp lên LlamaCloud, tính phí theo số trang. Đọc bảng và bản scan tốt hơn.",
  },
  text: { label: "Văn bản thuần", hint: "Đọc trực tiếp nội dung chữ của tệp." },
};

function copyFor(name: string) {
  return PARSER_COPY[name] ?? { label: name, hint: "" };
}

interface Props {
  options: ParserOption[];
  value: string;
  disabled: boolean;
  onChange: (name: string) => void;
}

/** Chọn bộ trích xuất cho tệp tải lên (CN10); chỉ hiện khi có từ hai lựa chọn trở lên. */
export function ParserPicker({ options, value, disabled, onChange }: Props) {
  const selectId = useId();
  if (options.length < 2) return null;
  const hint = copyFor(value).hint;
  return (
    <div className="space-y-1.5">
      <Label htmlFor={selectId}>Bộ trích xuất</Label>
      <Select value={value} onValueChange={onChange} disabled={disabled}>
        <SelectTrigger id={selectId} aria-label="Bộ trích xuất" className="w-full sm:w-72">
          <SelectValue />
        </SelectTrigger>
        <SelectContent>
          {options.map((option) => (
            <SelectItem key={option.name} value={option.name}>
              {copyFor(option.name).label}
              {option.is_default ? " (mặc định)" : ""}
            </SelectItem>
          ))}
        </SelectContent>
      </Select>
      {hint ? <p className="text-xs text-muted-foreground">{hint}</p> : null}
    </div>
  );
}
