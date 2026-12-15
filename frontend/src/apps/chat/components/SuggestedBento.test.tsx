import { act } from "react";
import { createRoot, type Root } from "react-dom/client";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import type { SuggestedQuestion } from "@/api/types";
import { SuggestedBento } from "./SuggestedBento";

const SAMPLE_ITEMS: SuggestedQuestion[] = [
  { id: "q1", question: "Học phí mỗi tín chỉ khóa D24 là bao nhiêu?", group_id: "g1", group_name: "Học phí", source: "seed", ask_count: 10, is_active: true },
  { id: "q2", question: "Một học kỳ được đăng ký tối đa bao nhiêu tín chỉ?", group_id: "g2", group_name: "Quy chế", source: "seed", ask_count: 8, is_active: true },
  { id: "q3", question: "Khi nào bị cảnh báo học tập?", group_id: "g3", group_name: "Học vụ", source: "seed", ask_count: 7, is_active: true },
  { id: "q4", question: "Làm giấy xác nhận sinh viên ở đâu?", group_id: "g4", group_name: "Đời sống sinh viên", source: "seed", ask_count: 6, is_active: true },
  { id: "q5", question: "Ốm đúng ngày thi thì hoãn thi thế nào?", group_id: "g5", group_name: "Lịch thi", source: "seed", ask_count: 5, is_active: true },
];

describe("C2 SuggestedBento", () => {
  let container: HTMLDivElement;
  let root: Root;

  beforeEach(() => {
    container = document.createElement("div");
    document.body.appendChild(container);
    root = createRoot(container);
  });

  afterEach(() => {
    act(() => {
      root.unmount();
    });
    container.remove();
  });

  it("hiển thị đủ 5 ô bento kèm nhãn nhóm và gửi đúng câu khi bấm", () => {
    const onPick = vi.fn();
    act(() => {
      root.render(<SuggestedBento items={SAMPLE_ITEMS} onPick={onPick} />);
    });

    const buttons = container.querySelectorAll("button");
    expect(buttons).toHaveLength(5);
    expect(container.textContent).toContain("Học phí");
    expect(container.textContent).toContain("Đời sống sinh viên");
    expect(container.textContent).toContain("Ốm đúng ngày thi thì hoãn thi thế nào?");

    act(() => {
      buttons[3].click();
    });
    expect(onPick).toHaveBeenCalledTimes(1);
    expect(onPick).toHaveBeenCalledWith(SAMPLE_ITEMS[3]);
  });

  it("tô màu theo vị trí ô cho câu chưa gắn nhóm, giữ màu nhóm cho câu đã gắn", () => {
    const ungrouped = SAMPLE_ITEMS.map((item) => ({ ...item, group_id: null, group_name: null }));
    const mixed = [{ ...ungrouped[0] }, { ...SAMPLE_ITEMS[2] }, ...ungrouped.slice(2)];
    act(() => {
      root.render(<SuggestedBento items={ungrouped} onPick={vi.fn()} />);
    });
    const backgrounds = () =>
      Array.from(container.querySelectorAll("button")).map((button) => button.style.backgroundColor);
    expect(backgrounds()).toEqual([
      "var(--g-hocphi)",
      "var(--g-lichthi)",
      "var(--g-quyche)",
      "var(--g-hocvu)",
      "var(--g-doisong)",
    ]);

    act(() => {
      root.render(<SuggestedBento items={mixed} onPick={vi.fn()} />);
    });
    expect(backgrounds()[1]).toBe("var(--g-hocvu)");
  });

  it("khóa bấm ô khi disabled và không render khi danh sách rỗng", () => {
    const onPick = vi.fn();
    act(() => {
      root.render(<SuggestedBento items={SAMPLE_ITEMS} onPick={onPick} disabled />);
    });

    const buttons = container.querySelectorAll("button");
    expect(buttons[0].disabled).toBe(true);
    act(() => {
      buttons[0].click();
    });
    expect(onPick).not.toHaveBeenCalled();

    act(() => {
      root.render(<SuggestedBento items={[]} onPick={onPick} />);
    });
    expect(container.innerHTML).toBe("");
  });
});
