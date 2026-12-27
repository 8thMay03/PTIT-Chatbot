import { act } from "react";
import { createRoot, type Root } from "react-dom/client";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import type { Turn } from "@/apps/chat/hooks/useChat";
import { AnswerCard } from "./AnswerCard";

(globalThis as typeof globalThis & { IS_REACT_ACT_ENVIRONMENT?: boolean }).IS_REACT_ACT_ENVIRONMENT = true;

function makeTurn(overrides: Partial<Turn> = {}): Turn {
  return {
    key: "t1",
    question: "Học phí một tín chỉ là bao nhiêu?",
    answer: "",
    phase: "loading",
    answerStatus: null,
    sources: [],
    steps: [],
    retrievedCount: 0,
    streamCached: false,
    related: [],
    messageId: null,
    rating: null,
    error: null,
    errorDetail: "",
    ...overrides,
  };
}

describe("AnswerCard câu hỏi liên quan đang chạy thử", () => {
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

  it("hiện ô giữ chỗ khi đang chạy thử, rồi thay bằng câu hỏi đã đạt", () => {
    const pending = makeTurn({
      phase: "done",
      answerStatus: "answered",
      answer: "Thu theo tín chỉ.",
      messageId: "m1",
      relatedPending: true,
    });
    act(() => {
      root.render(<AnswerCard turn={pending} latest={true} desktop={true} onCite={vi.fn()} onRate={vi.fn()} onAskRelated={vi.fn()} onRetry={vi.fn()} />);
    });
    expect(container.querySelector('[role="status"]')?.textContent).toContain("Đang chuẩn bị câu hỏi gợi ý");

    act(() => {
      root.render(
        <AnswerCard
          turn={{ ...pending, relatedPending: false, related: ["Học phí đóng khi nào?"] }}
          latest={true}
          desktop={true}
          onCite={vi.fn()}
          onRate={vi.fn()}
          onAskRelated={vi.fn()}
          onRetry={vi.fn()}
        />
      );
    });
    expect(container.textContent).not.toContain("Đang chuẩn bị câu hỏi gợi ý");
    expect(container.textContent).toContain("Học phí đóng khi nào?");
  });
});

describe("C3 AnswerCard step panel & streaming", () => {
  let container: HTMLDivElement;
  let root: Root;

  beforeEach(() => {
    vi.useFakeTimers();
    container = document.createElement("div");
    document.body.appendChild(container);
    root = createRoot(container);
  });

  afterEach(() => {
    act(() => {
      root.unmount();
    });
    container.remove();
    vi.useRealTimers();
  });

  it("hiện khung bước từ event step khi đang tìm và thu gọn thành Đã tìm N đoạn khi có chữ", () => {
    const loadingTurn = makeTurn({
      phase: "loading",
      retrievedCount: 4,
      steps: [
        { step: "query_rewrite", status: "done", label: "Đã hiểu câu hỏi:", emphasis: "học phí, D24" },
        { step: "retrieve", status: "done", label: "Tìm thấy 4 đoạn trong 1 văn bản", count: 4 },
        { step: "generate", status: "start", label: "Đang viết câu trả lời…" },
      ],
    });

    act(() => {
      root.render(<AnswerCard turn={loadingTurn} onCite={vi.fn()} onRate={vi.fn()} onRetry={vi.fn()} />);
    });

    expect(container.textContent).toContain("Đã hiểu câu hỏi:");
    expect(container.textContent).toContain("học phí, D24");
    expect(container.textContent).toContain("Tìm thấy 4 đoạn trong 1 văn bản");
    expect(container.textContent).toContain("Đang viết câu trả lời…");

    // Khi bắt đầu nhận chữ trả lời, khung bước tự thu gọn thành nút bấm
    const streamingTurn = makeTurn({
      ...loadingTurn,
      phase: "streaming",
      answer: "Học phí năm học 2026-2027 là **650.000 đồng một tín chỉ**.",
    });

    act(() => {
      root.render(<AnswerCard turn={streamingTurn} onCite={vi.fn()} onRate={vi.fn()} onRetry={vi.fn()} />);
      vi.advanceTimersByTime(400);
    });

    const toggleBtn = Array.from(container.querySelectorAll("button")).find((b) =>
      b.textContent?.includes("Đã tìm 4 đoạn")
    );
    expect(toggleBtn).toBeTruthy();
    expect(toggleBtn?.getAttribute("aria-expanded")).toBe("false");

    // Bấm để mở lại các bước xử lý
    act(() => {
      toggleBtn?.click();
    });
    expect(toggleBtn?.getAttribute("aria-expanded")).toBe("true");
    expect(container.textContent).toContain("Tìm thấy 4 đoạn trong 1 văn bản");
  });

  it("sau done hiện Áp dụng cho, danh sách nguồn gọn, đánh giá và Hỏi tiếp; ẩn Áp dụng cho khi thiếu audiences", () => {
    const onRate = vi.fn();
    const onAskRelated = vi.fn();
    const onOpenSource = vi.fn();

    const doneTurn = makeTurn({
      phase: "done",
      answerStatus: "answered",
      answer: "Học phí năm học 2026–2027 là 650.000 đồng [1].",
      messageId: "m1",
      related: ["Nộp học phí muộn thì bị xử lý thế nào?"],
      sources: [
        {
          citation_id: 1,
          chunk_id: "c1",
          document_id: "d1",
          document_title: "Sổ tay sinh viên khóa D24",
          issued_date: "2026-11-01",
          is_official: true,
          audiences: [{ cohort: "D24", major: null }],
          excerpt: "650.000 đồng một tín chỉ.",
          source_name: "so-tay-d24.docx",
          section_path: "Điều 6. Học phí",
          article: "Điều 6",
          clauses: ["1"],
          points: [],
          locator: "Điều 6. Học phí",
        },
      ],
    });

    act(() => {
      root.render(
        <AnswerCard
          turn={doneTurn}
          latest={true}
          desktop={false}
          onCite={vi.fn()}
          onOpenSource={onOpenSource}
          onRate={onRate}
          onAskRelated={onAskRelated}
          onRetry={vi.fn()}
        />
      );
    });

    expect(container.textContent).toContain("Áp dụng cho");
    expect(container.textContent).toContain("Khóa D24");
    expect(container.textContent).toContain("Tất cả ngành");
    expect(container.textContent).toContain("Sổ tay sinh viên khóa D24");
    expect(container.textContent).toContain("Hãy đối chiếu văn bản gốc trước khi làm thủ tục.");

    const helpfulBtn = container.querySelector<HTMLButtonElement>('button[aria-label="Hữu ích"]');
    act(() => {
      helpfulBtn?.click();
    });
    expect(onRate).toHaveBeenCalledWith("helpful");

    const relBtn = Array.from(container.querySelectorAll("button")).find((b) =>
      b.textContent?.includes("Nộp học phí muộn thì bị xử lý thế nào?")
    );
    act(() => {
      relBtn?.click();
    });
    expect(onAskRelated).toHaveBeenCalledWith("Nộp học phí muộn thì bị xử lý thế nào?");

    // Khi nguồn không có trường audiences -> ẩn hoàn toàn "Áp dụng cho"
    const legacyTurn = makeTurn({
      ...doneTurn,
      sources: [
        {
          citation_id: 1,
          chunk_id: "c1",
          document_id: "d1",
          document_title: "Văn bản cũ",
          issued_date: null,
          excerpt: "Nội dung.",
          source_name: "old.pdf",
          section_path: null,
          article: null,
          clauses: [],
          points: [],
          locator: null,
        },
      ],
    });

    act(() => {
      root.render(
        <AnswerCard
          turn={legacyTurn}
          latest={true}
          desktop={true}
          onCite={vi.fn()}
          onRate={onRate}
          onAskRelated={onAskRelated}
          onRetry={vi.fn()}
        />
      );
    });
    expect(container.textContent).not.toContain("Áp dụng cho");
  });

  it("không lặp khuyến cáo: câu trả lời đã có câu khuyến cáo QT5 thì bỏ dòng tĩnh dưới câu", () => {
    const advisory = "Lưu ý: thông tin trên chỉ mang tính tham khảo và có thể thay đổi. Bạn hãy đối chiếu văn bản gốc trước khi thực hiện các thủ tục quan trọng.";
    const withAdvisory = makeTurn({
      phase: "done",
      answerStatus: "answered",
      answer: `Học phí năm học 2026–2027 là 650.000 đồng [1].\n\n${advisory}`,
      messageId: "m1",
    });

    act(() => {
      root.render(
        <AnswerCard turn={withAdvisory} latest={true} desktop={true} onCite={vi.fn()} onRate={vi.fn()} onRetry={vi.fn()} />
      );
    });

    const occurrences = (container.textContent?.match(/đối chiếu văn bản gốc/gi) ?? []).length;
    expect(occurrences).toBe(1);
    expect(container.textContent).not.toContain("Hãy đối chiếu văn bản gốc trước khi làm thủ tục.");
  });

  it("B6: lỗi trước chữ đầu hiện thẻ lỗi M8, không skeleton/Áp dụng cho/đánh giá/Hỏi tiếp; lỗi giữa chừng giữ chữ + thẻ gián đoạn", () => {
    const onRetry = vi.fn();
    const errorBeforeDelta = makeTurn({
      phase: "error",
      error: "llm",
      answer: "",
      answerStatus: "error",
      sources: [
        {
          citation_id: 1,
          chunk_id: "c1",
          document_id: "d1",
          document_title: "Sổ tay D24",
          issued_date: "2026-09-01",
          is_official: true,
          audiences: [{ cohort: "D24", major: null }],
          excerpt: "Học phí.",
          source_name: "so-tay.docx",
          section_path: null,
          article: null,
          clauses: [],
          points: [],
          locator: null,
        },
      ],
      related: ["Câu hỏi khác?"],
      messageId: "m-err",
    });

    act(() => {
      root.render(<AnswerCard turn={errorBeforeDelta} latest={true} onCite={vi.fn()} onRate={vi.fn()} onAskRelated={vi.fn()} onRetry={onRetry} />);
    });

    expect(container.querySelector('[role="alert"]')?.textContent).toContain("Chưa tạo được câu trả lời");
    expect(container.querySelector('[data-slot="skeleton"]')).toBeNull();
    expect(container.textContent).not.toContain("Áp dụng cho");
    expect(container.querySelector('button[aria-label="Hữu ích"]')).toBeNull();
    expect(container.textContent).not.toContain("Câu hỏi khác?");

    const errorAfterDelta = makeTurn({
      ...errorBeforeDelta,
      answer: "Học phí năm học 2026–2027 là 650.000 đồng",
    });

    act(() => {
      root.render(<AnswerCard turn={errorAfterDelta} latest={true} onCite={vi.fn()} onRate={vi.fn()} onAskRelated={vi.fn()} onRetry={onRetry} />);
    });

    expect(container.textContent).toContain("Học phí năm học 2026–2027 là 650.000 đồng");
    expect(container.querySelector('[role="alert"]')?.textContent).toContain("Câu trả lời bị gián đoạn");
    expect(container.querySelector('[data-testid="streaming-cursor"]')).toBeNull();
    expect(container.textContent).not.toContain("Áp dụng cho");
    expect(container.querySelector('button[aria-label="Hữu ích"]')).toBeNull();

    const retryBtn = Array.from(container.querySelectorAll("button")).find((b) => b.textContent?.includes("Thử lại"));
    act(() => {
      retryBtn?.click();
    });
    expect(onRetry).toHaveBeenCalledTimes(1);
  });

  it("F8: lượt lỗi cũ (latest=false) chỉ hiện thông báo lỗi, không hiện nút Thử lại; lượt lỗi cuối cùng mới hiện", () => {
    const retryOld = vi.fn();
    const retryLatest = vi.fn();

    act(() => {
      root.render(
        <div>
          <div data-turn="old-empty">
            <AnswerCard
              turn={makeTurn({ key: "t1", phase: "error", error: "llm", answer: "", errorDetail: "Lỗi lượt 1" })}
              latest={false}
              onCite={vi.fn()}
              onRate={vi.fn()}
              onRetry={retryOld}
            />
          </div>
          <div data-turn="old-partial">
            <AnswerCard
              turn={makeTurn({ key: "t2", phase: "error", error: "network", answer: "Một phần chữ", errorDetail: "Mạng rớt" })}
              latest={false}
              onCite={vi.fn()}
              onRate={vi.fn()}
              onRetry={retryOld}
            />
          </div>
          <div data-turn="latest-err">
            <AnswerCard
              turn={makeTurn({ key: "t3", phase: "error", error: "llm", answer: "", errorDetail: "Lỗi lượt cuối" })}
              latest={true}
              onCite={vi.fn()}
              onRate={vi.fn()}
              onRetry={retryLatest}
            />
          </div>
        </div>
      );
    });

    const oldEmpty = container.querySelector('[data-turn="old-empty"]')!;
    const oldPartial = container.querySelector('[data-turn="old-partial"]')!;
    const latestErr = container.querySelector('[data-turn="latest-err"]')!;

    expect(oldEmpty.querySelector('[role="alert"]')?.textContent).toContain("Lỗi lượt 1");
    expect(oldEmpty.textContent).not.toContain("Thử lại");
    expect(oldPartial.querySelector('[role="alert"]')?.textContent).toContain("Câu trả lời bị gián đoạn");
    expect(oldPartial.textContent).not.toContain("Thử lại");

    const retryBtn = Array.from(latestErr.querySelectorAll("button")).find((b) => b.textContent?.includes("Thử lại"));
    expect(retryBtn).toBeTruthy();
    act(() => {
      retryBtn?.click();
    });
    expect(retryOld).not.toHaveBeenCalled();
    expect(retryLatest).toHaveBeenCalledTimes(1);
  });
});
