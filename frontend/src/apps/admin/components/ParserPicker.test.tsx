import { act } from "react";
import { createRoot, type Root } from "react-dom/client";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import type { ParserOption } from "@/api/types";
import { defaultSelection, firstSelection, isParserSelection, showsParserChoice, splitSelection } from "@/apps/admin/lib/parsers";
import { ParserPicker } from "./ParserPicker";

(globalThis as typeof globalThis & { IS_REACT_ACT_ENVIRONMENT?: boolean }).IS_REACT_ACT_ENVIRONMENT = true;

const OPTIONS: ParserOption[] = [
  { name: "docling", is_default: true },
  {
    name: "llamaparse",
    is_default: false,
    variants: ["fast", "cost_effective", "agentic", "agentic_plus"],
    default_variant: "cost_effective",
  },
];

describe("lựa chọn bộ trích xuất", () => {
  it("tách tên bộ và chế độ từ chuỗi backend nhận", () => {
    expect(splitSelection("llamaparse:agentic")).toEqual({ name: "llamaparse", variant: "agentic" });
    expect(splitSelection("docling")).toEqual({ name: "docling", variant: "" });
  });

  it("chọn bộ có chế độ thì mặc định lấy chế độ của backend", () => {
    expect(defaultSelection(OPTIONS[1])).toBe("llamaparse:cost_effective");
    expect(defaultSelection(OPTIONS[0])).toBe("docling");
    expect(firstSelection(OPTIONS)).toBe("docling");
  });

  it("chỉ chấp nhận chế độ có trong danh sách của bộ đang chọn", () => {
    expect(isParserSelection("llamaparse:agentic_plus", OPTIONS)).toBe(true);
    expect(isParserSelection("llamaparse:khong-co", OPTIONS)).toBe(false);
    expect(isParserSelection("docling", OPTIONS)).toBe(true);
    expect(isParserSelection("docling:fast", OPTIONS)).toBe(false);
    expect(isParserSelection("khong-co", OPTIONS)).toBe(false);
  });

  it("chỉ hiện ô chọn khi có từ hai bộ hoặc một bộ có chế độ", () => {
    expect(showsParserChoice(OPTIONS, "docling")).toBe(true);
    expect(showsParserChoice([OPTIONS[1]], "llamaparse:fast")).toBe(true);
    expect(showsParserChoice([OPTIONS[0]], "docling")).toBe(false);
    expect(showsParserChoice([], "")).toBe(false);
  });
});

describe("ParserPicker", () => {
  let container: HTMLDivElement;
  let root: Root;

  beforeEach(() => {
    container = document.createElement("div");
    document.body.appendChild(container);
    root = createRoot(container);
  });

  afterEach(() => {
    act(() => root.unmount());
    container.remove();
  });

  function render(value: string) {
    act(() =>
      root.render(<ParserPicker options={OPTIONS} value={value} disabled={false} onChange={vi.fn()} />)
    );
  }

  it("chọn LlamaParse thì hiện bốn chế độ trích xuất", () => {
    render("llamaparse:cost_effective");

    expect(container.querySelector('[aria-label="Bộ trích xuất"]')?.textContent).toContain("LlamaParse");
    const tier = container.querySelector('[aria-label="Chế độ trích xuất"]');
    expect(tier?.textContent).toContain("Tiết kiệm");
    expect(container.textContent).toContain("3 credit/trang");
  });

  it("hiện đúng mô tả của chế độ đang chọn", () => {
    render("llamaparse:agentic_plus");

    expect(container.querySelector('[aria-label="Chế độ trích xuất"]')?.textContent).toContain("Agentic Plus");
    expect(container.textContent).toContain("45 credit/trang");
  });

  it("bộ không có chế độ thì không hiện ô chế độ", () => {
    render("docling");

    expect(container.textContent).toContain("Chạy trên máy chủ, miễn phí");
    expect(container.querySelector('[aria-label="Chế độ trích xuất"]')).toBeNull();
  });

  it("chỉ có một bộ nhưng có chế độ vẫn hiện ô chế độ", () => {
    act(() =>
      root.render(
        <ParserPicker
          options={[OPTIONS[1]]}
          value="llamaparse:fast"
          disabled={false}
          onChange={vi.fn()}
        />
      )
    );

    expect(container.querySelector('[aria-label="Bộ trích xuất"]')).toBeNull();
    expect(container.querySelector('[aria-label="Chế độ trích xuất"]')?.textContent).toContain("Nhanh");
  });
});
