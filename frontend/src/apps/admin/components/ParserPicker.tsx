import { useId } from "react";
import { Label } from "@/components/ui/label";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import type { ParserOption } from "@/api/types";
import { defaultSelection, splitSelection } from "@/apps/admin/lib/parsers";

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

/** Bốn mức của LlamaParse (app/parsers/llamaparse.py), rẻ nhất trước. */
const TIER_COPY: Record<string, { label: string; hint: string }> = {
  fast: { label: "Nhanh", hint: "1 credit/trang. Phù hợp tệp có sẵn lớp chữ, cần kết quả nhanh." },
  cost_effective: { label: "Tiết kiệm", hint: "3 credit/trang. Cân bằng tốc độ và chất lượng." },
  agentic: { label: "Agentic", hint: "10 credit/trang. Đọc bảng và bố cục phức tạp tốt hơn." },
  agentic_plus: { label: "Agentic Plus", hint: "45 credit/trang. Chất lượng cao nhất cho bản scan khó." },
};

function copyFor(name: string) {
  return PARSER_COPY[name] ?? { label: name, hint: "" };
}

function tierCopyFor(variant: string) {
  return TIER_COPY[variant] ?? { label: variant, hint: "" };
}

interface Props {
  options: ParserOption[];
  /** Lựa chọn đầy đủ, có chế độ thì dạng `"llamaparse:agentic"`. */
  value: string;
  disabled: boolean;
  onChange: (value: string) => void;
}

/** Chọn bộ trích xuất và chế độ (CN10); hiện khi có từ hai bộ hoặc bộ đang chọn có chế độ. */
export function ParserPicker({ options, value, disabled, onChange }: Props) {
  const parserId = useId();
  const tierId = useId();
  const { name, variant } = splitSelection(value);
  const option = options.find((item) => item.name === name);
  const variants = option?.variants ?? [];
  const soloWithVariants = options.length === 1 && variants.length > 0;
  if (options.length < 2 && !soloWithVariants) return null;

  const parserHint = copyFor(name).hint;
  const tierHint = variant ? tierCopyFor(variant).hint : "";

  return (
    <div className="space-y-3">
      {options.length >= 2 ? (
        <div className="space-y-1.5">
          <Label htmlFor={parserId}>Bộ trích xuất</Label>
          <Select
            value={name}
            disabled={disabled}
            onValueChange={(next) => {
              const picked = options.find((item) => item.name === next);
              onChange(picked ? defaultSelection(picked) : next);
            }}
          >
            <SelectTrigger id={parserId} aria-label="Bộ trích xuất" className="w-full sm:w-72">
              <SelectValue />
            </SelectTrigger>
            <SelectContent>
              {options.map((item) => (
                <SelectItem key={item.name} value={item.name}>
                  {copyFor(item.name).label}
                  {item.is_default ? " (mặc định)" : ""}
                </SelectItem>
              ))}
            </SelectContent>
          </Select>
          {parserHint ? <p className="text-xs text-muted-foreground">{parserHint}</p> : null}
        </div>
      ) : null}

      {variants.length > 0 ? (
        <div className="space-y-1.5">
          <Label htmlFor={tierId}>Chế độ trích xuất</Label>
          <Select
            value={variant || variants[0]}
            disabled={disabled}
            onValueChange={(next) => onChange(`${name}:${next}`)}
          >
            <SelectTrigger id={tierId} aria-label="Chế độ trích xuất" className="w-full sm:w-72">
              <SelectValue />
            </SelectTrigger>
            <SelectContent>
              {variants.map((item) => (
                <SelectItem key={item} value={item}>
                  {tierCopyFor(item).label}
                  {item === option?.default_variant ? " (mặc định)" : ""}
                </SelectItem>
              ))}
            </SelectContent>
          </Select>
          {tierHint ? <p className="text-xs text-muted-foreground">{tierHint}</p> : null}
        </div>
      ) : null}
    </div>
  );
}
