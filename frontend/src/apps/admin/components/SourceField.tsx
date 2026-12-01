import { useEffect, useId, useMemo, useRef, useState } from "react";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import type { KnowledgeGroup } from "@/api/types";

const OTHER_SOURCE = "__other__";
const SELECT_CLS =
  "flex h-9 w-full rounded-md border border-input bg-transparent px-3 py-1 text-sm shadow-xs transition-[color,box-shadow] outline-none focus-visible:border-ring focus-visible:ring-[3px] focus-visible:ring-ring/50 disabled:cursor-not-allowed disabled:opacity-50";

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
      <select
        id={selectId}
        className={SELECT_CLS}
        value={selectValue}
        onChange={(e) => {
          const picked = e.target.value;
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
        <option value="">Chọn đơn vị ban hành</option>
        {departments.map((dept) => (
          <option key={dept} value={dept}>
            {dept}
          </option>
        ))}
        <option value={OTHER_SOURCE}>Khác…</option>
      </select>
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
