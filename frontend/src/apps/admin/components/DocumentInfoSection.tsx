import { useId } from "react";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { Switch } from "@/components/ui/switch";
import type { KnowledgeGroup } from "@/api/types";
import { DatePickerField } from "@/apps/admin/components/DatePickerField";
import { SourceField } from "@/apps/admin/components/SourceField";

export interface DocumentInfoValue {
  title: string;
  groupId: string;
  source: string;
  issued: string;
  expiry: string;
  official: boolean;
  /** None = để bước trích xuất tự nhận diện bản scan; true/false = quản trị viên đặt tay. */
  scanned: boolean | null;
}

interface Props {
  value: DocumentInfoValue;
  groups: KnowledgeGroup[];
  onChange: (patch: Partial<DocumentInfoValue>) => void;
  /** Tải nhiều tệp: tên văn bản lấy theo tên từng tệp nên ẩn ô nhập. */
  hideTitle?: boolean;
}

/** Mục "2. Thông tin văn bản" của form tải lên (A3, CN07). */
export function DocumentInfoSection({ value, groups, onChange, hideTitle = false }: Props) {
  const titleId = useId();
  const groupSelectId = useId();
  return (
    <section className="space-y-4 p-6">
      <h2 className="text-sm font-medium text-foreground">2. Thông tin văn bản</h2>
      {hideTitle ? (
        <p className="text-xs text-muted-foreground">Mỗi tệp lấy tên văn bản theo tên tệp.</p>
      ) : (
        <div className="space-y-1.5">
          <Label htmlFor={titleId}>Tên văn bản</Label>
          <Input
            id={titleId}
            placeholder="Ví dụ: Quy chế đào tạo trình độ đại học 2026"
            value={value.title}
            onChange={(e) => onChange({ title: e.target.value })}
            maxLength={500}
          />
        </div>
      )}
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
        <div className="space-y-1.5">
          <Label htmlFor={groupSelectId}>Nhóm tri thức</Label>
          <Select value={value.groupId} onValueChange={(groupId) => onChange({ groupId })}>
            <SelectTrigger id={groupSelectId} aria-label="Nhóm tri thức" className="w-full">
              <SelectValue placeholder="Chọn nhóm tri thức" />
            </SelectTrigger>
            <SelectContent>
              {groups.map((g) => (
                <SelectItem key={g.id} value={g.id}>
                  {g.name}
                </SelectItem>
              ))}
            </SelectContent>
          </Select>
        </div>
        <SourceField
          value={value.source}
          onChange={(source) => onChange({ source })}
          groups={groups}
          groupId={value.groupId}
        />
        <DatePickerField label="Ngày ban hành" value={value.issued} onChange={(issued) => onChange({ issued })} />
        <DatePickerField
          label="Ngày hết hạn"
          hint="(nếu có)"
          value={value.expiry}
          onChange={(expiry) => onChange({ expiry })}
          clearable
        />
      </div>
      <div className="flex items-center justify-between gap-4 rounded-lg border bg-muted/20 px-4 py-3">
        <div className="space-y-0.5">
          <div className="text-[13px] font-medium text-foreground">Văn bản chính thức</div>
          <div className="text-xs text-muted-foreground">Ưu tiên sử dụng làm căn cứ trả lời và trích dẫn</div>
        </div>
        <Switch
          checked={value.official}
          onCheckedChange={(official) => onChange({ official })}
          aria-label="Văn bản chính thức"
        />
      </div>
      <div className="flex items-center justify-between gap-4 rounded-lg border bg-muted/20 px-4 py-3">
        <div className="space-y-0.5">
          <div className="text-[13px] font-medium text-foreground">Bản scan (cần OCR)</div>
          <div className="text-xs text-muted-foreground">
            {value.scanned === null
              ? "Để trống thì hệ thống tự nhận diện khi trích xuất."
              : "Đặt tay: cờ này thắng kết quả tự nhận diện."}
          </div>
        </div>
        <div className="flex items-center gap-2">
          {value.scanned !== null ? (
            <button
              type="button"
              className="text-xs text-muted-foreground underline underline-offset-2 hover:text-foreground"
              onClick={() => onChange({ scanned: null })}
            >
              Tự nhận diện
            </button>
          ) : null}
          <Switch
            checked={value.scanned === true}
            onCheckedChange={(scanned) => onChange({ scanned })}
            aria-label="Bản scan (cần OCR)"
          />
        </div>
      </div>
    </section>
  );
}
