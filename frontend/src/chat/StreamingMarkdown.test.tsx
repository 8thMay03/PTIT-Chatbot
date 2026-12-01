import { act } from "react";
import { createRoot, type Root } from "react-dom/client";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import type { Source } from "@/api/types";
import { StreamingMarkdown, injectStreamingCursor } from "./StreamingMarkdown";
import { snapToWordBoundary, splitMarkdownBlocks, stabilizeMarkdown, useSmoothText } from "./useSmoothText";

function SmoothTextHarness({
  text,
  isStreaming,
  streamCached = false,
  reducedMotion = false,
  onOutput,
}: {
  text: string;
  isStreaming: boolean;
  streamCached?: boolean;
  reducedMotion?: boolean;
  onOutput: (revealed: string, revealing: boolean) => void;
}) {
  const { revealedText, isRevealing } = useSmoothText({ text, isStreaming, streamCached, reducedMotion });
  onOutput(revealedText, isRevealing);
  return <div data-testid="smooth-out">{revealedText}</div>;
}

(globalThis as typeof globalThis & { IS_REACT_ACT_ENVIRONMENT?: boolean }).IS_REACT_ACT_ENVIRONMENT = true;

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
    // Vị trí 5 nằm giữa từ "chế" (indices 4..6)
    const cut = snapToWordBoundary(sample, 5, 0, true);
    expect(sample.slice(0, cut)).toBe("Quy chế");

    // Khi vẫn đang stream và cuối buffer là từ đang gõ dở "đào t", giữ lại phần từ dở.
    const partial = "Quy chế đào t";
    const safeCut = snapToWordBoundary(partial, partial.length, 0, false);
    expect(partial.slice(0, safeCut)).toBe("Quy chế đào ");

    // Không cắt đôi chữ có dấu tổ hợp NFD (e + sắc + mũ).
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

    // Khi hoàn thành thì giữ nguyên vẹn.
    expect(stabilizeMarkdown("Thu [1]", true)).toBe("Thu [1]");
  });

  it("splitMarkdownBlocks tách đoạn thường nhưng giữ nguyên code fence", () => {
    const blocks = splitMarkdownBlocks("Đoạn một.\n\n```ts\nconst a = 1;\n\nconst b = 2;\n```\n\nĐoạn ba.");
    expect(blocks).toHaveLength(3);
    expect(blocks[1]).toContain("const b = 2;");
  });

  it("hiển thị con trỏ ▍ khi đang stream, xả phần dư <= 300ms khi done và tắt con trỏ", () => {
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

    // Nhận thêm text và kết thúc stream (done)
    act(() => {
      root.render(
        <StreamingMarkdown text={fullText} sources={[source]} isStreaming={false} reducedMotion={false} />
      );
    });

    // Tiến dần theo frame (<= 300ms) sẽ xả hết toàn bộ nội dung và gỡ con trỏ.
    act(() => {
      vi.advanceTimersByTime(300);
    });

    expect(container.textContent).toContain("Học phí được tính theo số tín chỉ đăng ký trong kỳ");
    expect(container.querySelector("strong")?.textContent).toBe("số tín chỉ");
    expect(container.querySelector("button.citation-chip")?.getAttribute("data-citation-id")).toBe("1");
    expect(container.querySelector('[data-testid="streaming-cursor"]')).toBeNull();
  });

  it("câu trả lời từ cache (streamCached) chạy mượt ~560ms thay vì đổ cả khối 1 frame", () => {
    const cachedText = "Sinh viên cần hoàn thành tối thiểu 120 tín chỉ để tốt nghiệp đúng hạn theo quy chế hiện hành.";
    act(() => {
      root.render(
        <StreamingMarkdown text={cachedText} isStreaming={false} streamCached={true} reducedMotion={false} />
      );
    });

    // Ngay frame đầu tiên chưa hiện toàn bộ
    act(() => {
      vi.advanceTimersByTime(32);
    });
    expect((container.textContent ?? "").length).toBeLessThan(cachedText.length);

    // Sau ~600ms hiện đủ toàn bộ nội dung
    act(() => {
      vi.advanceTimersByTime(600);
    });
    expect(container.textContent).toContain(cachedText);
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

    // Người dùng cuộn ngược lên trên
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

  it("B4: gói 4 ký tự/100ms chạy đều (<=3 frame đứng yên khi còn backlog, trễ <=400ms) và giữ nguyên dấu tổ hợp", () => {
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
    // Sau khởi động không quá 3 khung liên tiếp đứng yên khi còn backlog.
    expect(maxIdleStreak).toBeLessThanOrEqual(3);
    // Độ trễ so với dữ liệu nhận <= 400ms (tức <= 16 ký tự ở 40 ký tự/s).
    expect((maxLagChars / 40) * 1000).toBeLessThanOrEqual(400);
    // Không hủy rAF loop giữa chừng mỗi khi text tăng trong lượt stream.
    expect(cancelSpy).not.toHaveBeenCalled();

    // Test không cắt giữa ký tự gốc và dấu tổ hợp NFD khi chạy chậm (<120 ký tự/s).
    const nfd = "Tie\u0302\u0301ng Vie\u0323\u0302t";
    let nfdRevealed = "";
    act(() => {
      root.render(<SmoothTextHarness text={nfd.slice(0, 5)} isStreaming={true} onOutput={(v) => (nfdRevealed = v)} />);
    });
    for (let i = 0; i < 20; i += 1) {
      act(() => {
        vi.advanceTimersByTime(16);
      });
      // Nếu đã hiện 'e' thì các dấu tổ hợp đi kèm không bị tách rời nửa chừng.
      expect(/\p{M}$/u.test(nfdRevealed) ? nfdRevealed.startsWith("Tie\u0302\u0301") : true).toBe(true);
    }
    cancelSpy.mockRestore();
  });

  it("B4: gói 60 ký tự/50ms (1200 ký tự/s) không tụt quá 0.5s và done giữa chừng xả <=280ms", () => {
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

    let maxLagChars = 0;
    let nextPacketAt = 50;
    for (let ms = 16; ms <= 1500; ms += 16) {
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
      if (ms >= 400) {
        maxLagChars = Math.max(maxLagChars, received.length - revealed.length);
      }
    }

    // Không tụt quá 0.5s ở 1200 ký tự/s (<= 600 ký tự backlog).
    expect(maxLagChars / 1200).toBeLessThanOrEqual(0.5);

    // Kết thúc giữa chừng (done): xả hết phần dư trong <= 280ms.
    act(() => {
      root.render(<SmoothTextHarness text={received + " Kết thúc."} isStreaming={false} onOutput={onOutput} />);
    });
    act(() => {
      vi.advanceTimersByTime(280);
    });
    expect(revealed).toBe(received + " Kết thúc.");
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
      vi.advanceTimersByTime(320);
    });

    const cursor = container.querySelector<HTMLElement>('[data-testid="streaming-cursor"]');
    expect(cursor).not.toBeNull();
    const listItem = cursor?.closest("li");
    expect(listItem?.textContent).toContain("Mục hai");
    // Không đứng rời bên ngoài phần tử chữ
    expect(cursor?.parentElement?.tagName.toLowerCase()).toBe("li");

    // Nếu phần cuối nằm gọn trong viewport -> không gọi scrollTo; vượt mép dưới -> gọi scrollTo auto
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
