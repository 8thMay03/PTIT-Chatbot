import { act } from "react";
import { createRoot, type Root } from "react-dom/client";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import type { SuggestedQuestion } from "@/api/types";
import { SuggestedBento } from "./SuggestedBento";

const SAMPLE_ITEMS: SuggestedQuestion[] = [
  { id: "q1", question: "Học phí mỗi tín chỉ khóa D24 là bao nhiêu?", group_id: "g1", group_name: "Học phí", source: "seed", ask_count: 10, is_active: true },
  { id: "q2", question: "Một học kỳ được đăng ký tối đa bao nhiêu tín chỉ?", group_id: "g2", group_name: "Quy chế - Quy định", source: "seed", ask_count: 8, is_active: true },
  { id: "q3", question: "Khi nào bị cảnh báo học tập?", group_id: "g3", group_name: "Thông báo học vụ", source: "seed", ask_count: 7, is_active: true },
  { id: "q4", question: "Làm giấy xác nhận sinh viên ở đâu?", group_id: "g4", group_name: "Sổ tay sinh viên", source: "seed", ask_count: 6, is_active: true },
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

  it("hiển thị lưới 2×2 đồng nhất gồm 4 thẻ kèm nhãn nhóm, tooltip và gửi đúng câu khi bấm", () => {
    const onPick = vi.fn();
    act(() => {
      root.render(<SuggestedBento items={SAMPLE_ITEMS} onPick={onPick} />);
    });

    const buttons = container.querySelectorAll("button");
    expect(buttons).toHaveLength(4);
    expect(container.textContent).toContain("Học phí");
    expect(container.textContent).toContain("Quy chế - Quy định");
    expect(container.textContent).toContain("Thông báo học vụ");
    expect(container.textContent).toContain("Sổ tay sinh viên");
    expect(buttons[1].getAttribute("title")).toBe(SAMPLE_ITEMS[1].question);
    expect(Array.from(buttons).every((btn) => !btn.className.includes("lg:col-span-2"))).toBe(true);

    act(() => {
      buttons[3].click();
    });
    expect(onPick).toHaveBeenCalledTimes(1);
    expect(onPick).toHaveBeenCalledWith(SAMPLE_ITEMS[3]);
  });

  it("ẩn nhãn nhóm khi group_name rỗng và trải rộng thẻ lẻ cuối trên lưới 2 cột", () => {
    const ungrouped: SuggestedQuestion[] = [
      { id: "u1", question: "Chuẩn đầu ra tiếng Anh là bao nhiêu điểm?", group_id: null, group_name: null, source: "faq", ask_count: 0, is_active: true },
      { id: "u2", question: "Mỗi học phần thường có bao nhiêu tín chỉ?", group_id: null, group_name: "   ", source: "faq", ask_count: 0, is_active: true },
      { id: "u3", question: "Điều kiện xét học bổng khuyến khích học tập?", group_id: "g1", group_name: "Quy chế", source: "faq", ask_count: 0, is_active: true },
    ];
    act(() => {
      root.render(<SuggestedBento items={ungrouped} onPick={vi.fn()} />);
    });

    const buttons = container.querySelectorAll("button");
    expect(buttons).toHaveLength(3);
    expect(buttons[0].className).not.toContain("lg:col-span-2");
    expect(buttons[1].className).not.toContain("lg:col-span-2");
    expect(buttons[2].className).toContain("lg:col-span-2");
    expect(buttons[0].textContent).toBe("Chuẩn đầu ra tiếng Anh là bao nhiêu điểm?");
    expect(buttons[2].textContent).toContain("Quy chế");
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
