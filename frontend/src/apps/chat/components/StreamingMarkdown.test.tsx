import { act } from "react";
import { createRoot, type Root } from "react-dom/client";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import type { Source } from "@/api/types";
import { useSmoothText } from "@/apps/chat/hooks/useSmoothText";
import {
  advanceVisibleWordStep,
  injectStreamingCursor,
  snapToWordBoundary,
  splitMarkdownBlocks,
  stabilizeMarkdown,
} from "@/apps/chat/lib/smoothText";
import { StreamingMarkdown } from "./StreamingMarkdown";

function SmoothTextHarness({
  text,
  isStreaming,
  streamCached = false,
  immediate = false,
  reducedMotion = false,
  onOutput,
}: {
  text: string;
  isStreaming: boolean;
  streamCached?: boolean;
  immediate?: boolean;
  reducedMotion?: boolean;
  onOutput: (revealed: string, revealing: boolean) => void;
}) {
  const { revealedText, isRevealing } = useSmoothText({
    text,
    isStreaming,
    streamCached,
    immediate,
    reducedMotion,
  });
  onOutput(revealedText, isRevealing);
  return <div data-testid="smooth-out">{revealedText}</div>;
}

describe("N4 streaming markdown & smooth reveal", () => {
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

  it("snapToWordBoundary không bao giờ cắt đôi từ tiếng Việt có dấu", () => {
    const sample = "Quy chế đào tạo trình độ đại học";
    const cut = snapToWordBoundary(sample, 5, 0, true);
    expect(sample.slice(0, cut)).toBe("Quy chế");

    const partial = "Quy chế đào t";
    const safeCut = snapToWordBoundary(partial, partial.length, 0, false);
    expect(partial.slice(0, safeCut)).toBe("Quy chế đào ");

    const nfd = "Tie\u0302\u0301ng Vie\u0323\u0302t";
    const nfdCut = snapToWordBoundary(nfd, 2, 0, true);
    expect(nfd.slice(0, nfdCut)).toBe("Tie\u0302\u0301ng");
  });

  it("stabilizeMarkdown không để lộ cú pháp ** hay trích dẫn [1 đang gõ dở", () => {
    const halfBold = stabilizeMarkdown("Theo **Quy chế đào", false);
    expect(halfBold).toBe("Theo **Quy chế đào**");

    const bareMarker = stabilizeMarkdown("Theo **", false);
    expect(bareMarker).toBe("Theo ");

    const partialCite = stabilizeMarkdown("Thu theo tín chỉ [1", false);
    expect(partialCite).toBe("Thu theo tín chỉ ");

    const partialLink = stabilizeMarkdown("Xem [Sổ tay](https://ptit", false);
    expect(partialLink).toBe("Xem ");

    expect(stabilizeMarkdown("Thu [1]", true)).toBe("Thu [1]");
  });

  it("splitMarkdownBlocks tách đoạn thường nhưng giữ nguyên code fence", () => {
    const blocks = splitMarkdownBlocks("Đoạn một.\n\n```ts\nconst a = 1;\n\nconst b = 2;\n```\n\nĐoạn ba.");
    expect(blocks).toHaveLength(3);
    expect(blocks[1]).toContain("const b = 2;");
  });

  it("hiển thị con trỏ ▍ khi đang stream, xả mượt phần dư khi done và tắt con trỏ", () => {
    const source: Source = {
      citation_id: 1,
      chunk_id: "c1",
      document_id: "d1",
      document_title: "Quy chế học vụ",
      issued_date: "2026-09-01",
      excerpt: "Đóng theo tín chỉ.",
      source_name: "quy-che.pdf",
      section_path: "Điều 3",
      article: "Điều 3",
      clauses: [],
      points: [],
      locator: "Điều 3",
    };

    const fullText = "Học phí được tính theo **số tín chỉ** đăng ký trong kỳ [1].";

    act(() => {
      root.render(
        <StreamingMarkdown text={fullText.slice(0, 26)} sources={[source]} isStreaming={true} reducedMotion={false} />
      );
    });

    expect(container.querySelector('[data-testid="streaming-cursor"]')).not.toBeNull();

    act(() => {
      root.render(
        <StreamingMarkdown text={fullText} sources={[source]} isStreaming={false} reducedMotion={false} />
      );
    });

    act(() => {
      vi.advanceTimersByTime(32);
    });
    expect((container.textContent ?? "").length).toBeLessThan(fullText.length);

    act(() => {
      vi.advanceTimersByTime(1800);
    });

    expect(container.textContent).toContain("Học phí được tính theo số tín chỉ đăng ký trong kỳ");
    expect(container.querySelector("strong")?.textContent).toBe("số tín chỉ");
    expect(container.querySelector("button.citation-chip")?.getAttribute("data-citation-id")).toBe("1");
    expect(container.querySelector('[data-testid="streaming-cursor"]')).toBeNull();
  });

  it("câu trả lời từ cache (streamCached) chạy mượt theo nhịp đọc thay vì đổ cả khối 1 frame", () => {
    const cachedText = "Sinh viên cần hoàn thành tối thiểu 120 tín chỉ để tốt nghiệp đúng hạn theo quy chế hiện hành.";
    act(() => {
      root.render(
        <StreamingMarkdown text={cachedText} isStreaming={false} streamCached={true} reducedMotion={false} />
      );
    });

    act(() => {
      vi.advanceTimersByTime(100);
    });
    expect((container.textContent ?? "").length).toBeLessThan(cachedText.length);

    act(() => {
      vi.advanceTimersByTime(2600);
    });
    expect(container.textContent).toContain(cachedText);
    expect(container.querySelector('[data-testid="streaming-cursor"]')).toBeNull();
  });

  it("luồng cache/gợi ý đi qua 1 delta nguyên khối rồi done (streamCached=true) vẫn chạy mượt, không đổ 250ms", () => {
    const full = Array.from({ length: 12 }, (_, i) => `Khoản ${i + 1} quy định mức học phí theo tín chỉ học kỳ mới.`).join(" ");
    let revealed = "";
    let revealing = true;
    const onOutput = (val: string, rev: boolean) => {
      revealed = val;
      revealing = rev;
    };

    act(() => {
      root.render(<SmoothTextHarness text={full} isStreaming={true} streamCached={false} onOutput={onOutput} />);
    });
    act(() => {
      vi.advanceTimersByTime(120);
    });
    expect(revealed.length).toBeGreaterThan(0);
    expect(revealed.length).toBeLessThan(full.length);

    act(() => {
      root.render(<SmoothTextHarness text={full} isStreaming={false} streamCached={true} onOutput={onOutput} />);
    });
    act(() => {
      vi.advanceTimersByTime(500);
    });
    expect(revealed.length).toBeLessThan(full.length);
    expect(revealing).toBe(true);

    act(() => {
      vi.advanceTimersByTime(14000);
    });
    expect(revealed).toBe(full);
    expect(revealing).toBe(false);
  });

  it("done gửi bản đã chuẩn hóa (.strip / bỏ trích dẫn dư) không làm nhảy vọt cursor lên cuối", () => {
    const raw =
      "Học phí năm học mới được tính theo số tín chỉ đăng ký trong kỳ [1] [9].\n\n\nLưu ý: đối chiếu văn bản gốc.";
    const normalized =
      "Học phí năm học mới được tính theo số tín chỉ đăng ký trong kỳ [1].\n\nLưu ý: đối chiếu văn bản gốc.";
    let revealed = "";
    let revealing = true;
    const onOutput = (val: string, rev: boolean) => {
      revealed = val;
      revealing = rev;
    };

    act(() => {
      root.render(<SmoothTextHarness text={raw} isStreaming={true} streamCached={false} onOutput={onOutput} />);
    });
    act(() => {
      vi.advanceTimersByTime(160);
    });
    expect(revealed.length).toBeGreaterThan(0);
    expect(revealed.length).toBeLessThan(raw.length);

    act(() => {
      root.render(<SmoothTextHarness text={normalized} isStreaming={false} streamCached={false} onOutput={onOutput} />);
    });
    act(() => {
      vi.advanceTimersByTime(100);
    });
    expect(revealed.length).toBeLessThan(normalized.length);
    expect(revealing).toBe(true);

    act(() => {
      vi.advanceTimersByTime(2800);
    });
    expect(revealed).toBe(normalized);
    expect(revealing).toBe(false);
  });

  it("immediate=true chốt ngay phần văn bản hiện có và tắt con trỏ", () => {
    const partial = "Học phí được tính theo số tín chỉ đăng ký";
    act(() => {
      root.render(<StreamingMarkdown text={partial} isStreaming={true} reducedMotion={false} />);
    });
    expect(container.querySelector('[data-testid="streaming-cursor"]')).not.toBeNull();

    act(() => {
      root.render(<StreamingMarkdown text={partial} isStreaming={false} immediate={true} reducedMotion={false} />);
    });
    expect(container.textContent).toContain(partial);
    expect(container.querySelector('[data-testid="streaming-cursor"]')).toBeNull();
  });

  it("advanceVisibleWordStep gom trọn từ + khoảng trắng, không tạo bước rỗng cho cú pháp Markdown", () => {
    const sample = "Học phí **được** tính theo [1].";
    const s1 = advanceVisibleWordStep(sample, 0, 1);
    expect(sample.slice(0, s1.next)).toBe("Học ");
    expect(s1.visibleChars).toBe(4);

    const s2 = advanceVisibleWordStep(sample, s1.next, 1);
    expect(sample.slice(s1.next, s2.next)).toBe("phí ");

    const s3 = advanceVisibleWordStep(sample, s2.next, 1);
    expect(sample.slice(s2.next, s3.next)).toBe("**được** ");
    expect(s3.visibleChars).toBe(5);
  });

  it("giữ nguyên DOM node của các từ đã hiện và con trỏ khi nối thêm chữ (fade không bị cắt ngang)", () => {
    const source: Source = {
      citation_id: 1,
      chunk_id: "c1",
      document_id: "d1",
      document_title: "Quy chế học vụ",
      issued_date: "2026-09-01",
      excerpt: "Đóng theo tín chỉ.",
      source_name: "quy-che.pdf",
      section_path: "Điều 3",
      article: "Điều 3",
      clauses: [],
      points: [],
      locator: "Điều 3",
    };

    const part1 = "Học phí được tính theo `tín chỉ` quy định ";
    const part2 = `${part1}trong học kỳ hiện hành [1].`;

    act(() => {
      root.render(
        <StreamingMarkdown text={part1} sources={[source]} isStreaming={true} reducedMotion={false} />
      );
    });
    act(() => {
      vi.advanceTimersByTime(400);
    });

    const firstWordBefore = container.querySelector<HTMLSpanElement>(".v2-word-fade");
    const cursorBefore = container.querySelector<HTMLSpanElement>('[data-testid="streaming-cursor"]');
    expect(firstWordBefore).not.toBeNull();
    expect(cursorBefore).not.toBeNull();

    act(() => {
      root.render(
        <StreamingMarkdown text={part2} sources={[source]} isStreaming={true} reducedMotion={false} />
      );
    });
    act(() => {
      vi.advanceTimersByTime(2000);
    });

    const firstWordAfter = container.querySelector<HTMLSpanElement>(".v2-word-fade");
    const cursorAfter = container.querySelector<HTMLSpanElement>('[data-testid="streaming-cursor"]');
    expect(firstWordAfter).toBe(firstWordBefore);
    expect(cursorAfter).toBe(cursorBefore);
    expect(container.querySelector("code .v2-word-fade")).toBeNull();
    expect(container.querySelector("button.citation-chip .v2-word-fade")).toBeNull();
    expect(container.querySelector("button.citation-chip")?.getAttribute("data-citation-id")).toBe("1");
  });

  it("reducedMotion hiện theo đoạn hoàn chỉnh khi đang stream và hiện hết ngay khi done", () => {
    act(() => {
      root.render(
        <StreamingMarkdown
          text={"Đoạn một đã xong.\n\nĐoạn hai đang gõ dở"}
          isStreaming={true}
          reducedMotion={true}
        />
      );
    });

    expect(container.textContent).toContain("Đoạn một đã xong.");
    expect(container.textContent).not.toContain("Đoạn hai đang gõ dở");
    expect(container.querySelector('[data-testid="streaming-cursor"]')).toBeNull();
    expect(container.querySelector(".v2-delta-fade")).toBeNull();

    act(() => {
      root.render(
        <StreamingMarkdown
          text={"Đoạn một đã xong.\n\nĐoạn hai đã hoàn chỉnh."}
          isStreaming={false}
          reducedMotion={true}
        />
      );
    });

    expect(container.textContent).toContain("Đoạn hai đã hoàn chỉnh.");
  });

  it("tạm dừng tự cuộn khi người dùng cuộn lên và hiện nút Xuống cuối", () => {
    const scrollEl = document.createElement("div");
    let scrollTop = 400;
    Object.defineProperties(scrollEl, {
      scrollHeight: { value: 600, configurable: true },
      clientHeight: { value: 200, configurable: true },
      scrollTop: {
        get: () => scrollTop,
        set: (v: number) => {
          scrollTop = v;
        },
        configurable: true,
      },
    });
    const scrollRef = { current: scrollEl };

    act(() => {
      root.render(
        <StreamingMarkdown
          text="Đang trả lời dài dần qua từng khung hình."
          isStreaming={true}
          reducedMotion={false}
          scrollContainerRef={scrollRef}
        />
      );
    });

    act(() => {
      scrollTop = 100;
      scrollEl.dispatchEvent(new Event("scroll"));
    });

    const jumpBtn = Array.from(container.querySelectorAll("button")).find((b) =>
      b.textContent?.includes("Xuống cuối")
    );
    expect(jumpBtn).toBeTruthy();

    act(() => {
      jumpBtn?.click();
    });
    expect(scrollTop).toBe(600);
  });

  it("B4: gói 4 ký tự/100ms chạy đều theo từ và giữ nguyên dấu tổ hợp", () => {
    const cancelSpy = vi.spyOn(window, "cancelAnimationFrame");
    let received = "";
    let revealed = "";
    const onOutput = (val: string) => {
      revealed = val;
    };

    const chunk = "học ";
    received += chunk;
    act(() => {
      root.render(<SmoothTextHarness text={received} isStreaming={true} onOutput={onOutput} />);
    });

    let startedReveal = false;
    let idleStreak = 0;
    let maxIdleStreak = 0;
    let prevRevealedLen = 0;
    let maxLagChars = 0;
    let nextPacketAt = 100;

    for (let ms = 16; ms <= 3000; ms += 16) {
      if (ms >= nextPacketAt) {
        received += chunk;
        nextPacketAt += 100;
        act(() => {
          root.render(<SmoothTextHarness text={received} isStreaming={true} onOutput={onOutput} />);
        });
      }
      act(() => {
        vi.advanceTimersByTime(16);
      });

      if (revealed.length > 0) startedReveal = true;
      if (startedReveal) {
        if (revealed.length < received.length) {
          if (revealed.length === prevRevealedLen) {
            idleStreak += 1;
            maxIdleStreak = Math.max(maxIdleStreak, idleStreak);
          } else {
            idleStreak = 0;
          }
        } else {
          idleStreak = 0;
        }
        if (ms >= 500) {
          maxLagChars = Math.max(maxLagChars, received.length - revealed.length);
        }
      }
      prevRevealedLen = revealed.length;
    }

    expect(startedReveal).toBe(true);
    expect(maxIdleStreak).toBeLessThanOrEqual(10);
    expect((maxLagChars / 40) * 1000).toBeLessThanOrEqual(500);
    expect(cancelSpy).not.toHaveBeenCalled();

    const nfd = "Tie\u0302\u0301ng Vie\u0323\u0302t";
    let nfdRevealed = "";
    act(() => {
      root.render(<SmoothTextHarness text={nfd.slice(0, 5)} isStreaming={true} onOutput={(v) => (nfdRevealed = v)} />);
    });
    for (let i = 0; i < 20; i += 1) {
      act(() => {
        vi.advanceTimersByTime(16);
      });
      expect(/\p{M}$/u.test(nfdRevealed) ? nfdRevealed.startsWith("Tie\u0302\u0301") : true).toBe(true);
    }
    cancelSpy.mockRestore();
  });

  it("gói tốc độ cao (1200 ký tự/s) được hãm mượt kiểu đọc và done giữa chừng xả êm <= 18s", () => {
    let received = "";
    let revealed = "";
    const chunk60 = "Quy chế đào tạo trình độ đại học chính quy năm học mới. ".padEnd(60, "x");
    const onOutput = (val: string) => {
      revealed = val;
    };

    received += chunk60;
    act(() => {
      root.render(<SmoothTextHarness text={received} isStreaming={true} onOutput={onOutput} />);
    });

    let nextPacketAt = 50;
    for (let ms = 16; ms <= 1000; ms += 16) {
      if (ms >= nextPacketAt) {
        received += chunk60;
        nextPacketAt += 50;
        act(() => {
          root.render(<SmoothTextHarness text={received} isStreaming={true} onOutput={onOutput} />);
        });
      }
      act(() => {
        vi.advanceTimersByTime(16);
      });
    }

    // Hãm mượt theo trần đọc thay vì lao theo 1200 ký tự/s.
    expect(revealed.length).toBeGreaterThan(25);
    expect(revealed.length).toBeLessThan(received.length * 0.15);

    const finalText = received + " Kết thúc.";
    act(() => {
      root.render(<SmoothTextHarness text={finalText} isStreaming={false} onOutput={onOutput} />);
    });
    act(() => {
      vi.advanceTimersByTime(280);
    });
    expect(revealed.length).toBeLessThan(finalText.length);

    act(() => {
      vi.advanceTimersByTime(18000);
    });
    expect(revealed).toBe(finalText);
  });

  it("B5: con trỏ ▍ nằm bên trong phần tử chữ cuối (p/li) và chỉ cuộn khi tràn mép dưới", () => {
    expect(injectStreamingCursor('<p class="doc-p">Học phí</p>')).toBe(
      '<p class="doc-p">Học phí<span class="v2-cursor" data-testid="streaming-cursor" aria-hidden="true"></span></p>'
    );
    expect(injectStreamingCursor('<ul class="doc-ul"><li>Mục 1</li><li>Mục 2</li></ul>')).toBe(
      '<ul class="doc-ul"><li>Mục 1</li><li>Mục 2<span class="v2-cursor" data-testid="streaming-cursor" aria-hidden="true"></span></li></ul>'
    );

    const scrollToSpy = vi.fn();
    const scrollEl = document.createElement("div");
    Object.defineProperties(scrollEl, {
      scrollHeight: { value: 900, configurable: true },
      clientHeight: { value: 400, configurable: true },
      scrollTop: { value: 100, writable: true, configurable: true },
    });
    scrollEl.scrollTo = scrollToSpy;
    scrollEl.getBoundingClientRect = () =>
      ({ top: 0, bottom: 400, left: 0, right: 400, width: 400, height: 400, x: 0, y: 0, toJSON: () => {} }) as DOMRect;

    act(() => {
      root.render(
        <StreamingMarkdown
          text={"Đoạn mở đầu dài hơn 12 ký tự.\n\n- Mục một\n- Mục hai đang gõ rất dài"}
          isStreaming={true}
          reducedMotion={false}
          scrollContainerRef={{ current: scrollEl }}
        />
      );
    });
    act(() => {
      vi.advanceTimersByTime(1800);
    });

    const cursor = container.querySelector<HTMLElement>('[data-testid="streaming-cursor"]');
    expect(cursor).not.toBeNull();
    const listItem = cursor?.closest("li");
    expect(listItem?.textContent).toContain("Mục hai");
    expect(cursor?.parentElement?.tagName.toLowerCase()).toBe("li");

    scrollToSpy.mockClear();
    const rootDiv = container.querySelector<HTMLElement>(".prose")!;
    if (cursor) {
      cursor.getBoundingClientRect = () =>
        ({ top: 430, bottom: 450, left: 10, right: 20, width: 10, height: 20, x: 10, y: 430, toJSON: () => {} }) as DOMRect;
    }
    rootDiv.getBoundingClientRect = cursor!.getBoundingClientRect;

    act(() => {
      root.render(
        <StreamingMarkdown
          text={"Đoạn mở đầu dài hơn 12 ký tự.\n\n- Mục một\n- Mục hai đang gõ rất dài thêm nữa"}
          isStreaming={true}
          reducedMotion={false}
          scrollContainerRef={{ current: scrollEl }}
        />
      );
    });
    act(() => {
      vi.advanceTimersByTime(32);
    });
    expect(scrollToSpy).toHaveBeenCalledWith(expect.objectContaining({ behavior: "auto" }));
  });
});
