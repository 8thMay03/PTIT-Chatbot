import { useEffect, useId, useMemo, useRef, useState } from "react";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import type { KnowledgeGroup } from "@/api/types";

const OTHER_SOURCE = "__other__";

/** Chọn đơn vị ban hành theo phòng ban của nhóm tri thức, hoặc nhập tay khi chọn Khác. */
export function SourceField({
  value,
  onChange,
  groups,
  groupId,
}: {
  value: string;
  onChange: (value: string) => void;
  groups: KnowledgeGroup[];
  groupId: string;
}) {
  const selectId = useId();
  const [manualOther, setManualOther] = useState(false);
  // Chỉ tự điền phòng ban mặc định khi quản trị viên chưa sửa ô nguồn.
  const autoRef = useRef(value === "");
  const departments = useMemo(() => [...new Set(groups.map((g) => g.department.trim()).filter(Boolean))], [groups]);
  const selectedDept = groups.find((g) => g.id === groupId)?.department.trim() ?? "";

  useEffect(() => {
    if (!autoRef.current || manualOther) return;
    if (selectedDept && value !== selectedDept) {
      onChange(selectedDept);
    } else if (!selectedDept && value !== "" && departments.includes(value)) {
      onChange("");
    }
  }, [groupId, selectedDept, manualOther, value, onChange, departments]);

  const trimmed = value.trim();
  const isCustom = manualOther || (trimmed !== "" && groups.length > 0 && !departments.includes(trimmed));
  const selectValue = isCustom ? OTHER_SOURCE : departments.includes(trimmed) ? trimmed : "";

  return (
    <div className="space-y-1.5">
      <Label htmlFor={selectId}>Nguồn ban hành</Label>
      <Select
        value={selectValue}
        onValueChange={(picked) => {
          autoRef.current = false;
          if (picked === OTHER_SOURCE) {
            setManualOther(true);
            if (departments.includes(value.trim())) onChange("");
          } else {
            setManualOther(false);
            onChange(picked);
          }
        }}
      >
        <SelectTrigger id={selectId} aria-label="Nguồn ban hành" className="w-full">
          <SelectValue placeholder="Chọn đơn vị ban hành" />
        </SelectTrigger>
        <SelectContent>
          {departments.map((dept) => (
            <SelectItem key={dept} value={dept}>
              {dept}
            </SelectItem>
          ))}
          <SelectItem value={OTHER_SOURCE}>Khác…</SelectItem>
        </SelectContent>
      </Select>
      {isCustom ? (
        <Input
          aria-label="Nguồn ban hành khác"
          placeholder="Nhập tên đơn vị ban hành"
          value={value}
          maxLength={255}
          onChange={(e) => {
            autoRef.current = false;
            onChange(e.target.value);
          }}
        />
      ) : null}
      <p className="text-xs text-muted-foreground">Đơn vị ban hành hoặc nơi lấy văn bản</p>
    </div>
  );
}
