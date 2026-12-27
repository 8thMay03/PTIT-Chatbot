import { describe, expect, it } from "vitest";
import { rowId, TUNING_ROWS, TUNING_SECTIONS } from "./tuningRows";

describe("TUNING_SECTIONS", () => {
  it("ngưỡng chọn nhóm tham chiếu ô ngưỡng căn cứ cosine có bảng hiệu chỉnh", () => {
    const group = TUNING_ROWS.find((row) => row.label === "Ngưỡng chọn nhóm");
    expect(group?.kind === "number" && group.belowRow).toBe("guardrails.min_vector_score");
  });

  it("mọi tham chiếu belowRow trỏ tới một ô ngưỡng số có thật", () => {
    for (const row of TUNING_ROWS) {
      if (row.kind !== "number" || !row.belowRow) continue;
      const target = TUNING_ROWS.find((other) => rowId(other) === row.belowRow);
      expect(target?.kind, `${rowId(row)} → ${row.belowRow}`).toBe("number");
    }
  });

  it("chip mô hình và danh sách chia đoạn chỉ đọc là thuộc tính của nhóm", () => {
    expect(TUNING_SECTIONS.filter((section) => section.providerChip).map((section) => section.title)).toEqual(["Xếp hạng lại"]);
    expect(TUNING_SECTIONS.filter((section) => section.readOnlyChunking).map((section) => section.title)).toEqual(["Nạp tài liệu"]);
  });
});
