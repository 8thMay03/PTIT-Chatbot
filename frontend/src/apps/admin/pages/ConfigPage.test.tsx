import { act } from "react";
import { createRoot, type Root } from "react-dom/client";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { ApiError } from "@/api/errors";

const mockExperiment = {
  get: vi.fn(),
  save: vi.fn(),
};
const mockModels = {
  registry: vi.fn(),
  activate: vi.fn(),
};
const mockNotify = {
  success: vi.fn(),
  error: vi.fn(),
  info: vi.fn(),
  loading: vi.fn(),
  dismiss: vi.fn(),
};

vi.mock("@/api/admin", () => ({
  experiment: mockExperiment,
  models: mockModels,
}));

vi.mock("@/lib/notify", () => ({
  notify: mockNotify,
}));

const { ConfigPage } = await import("./ConfigPage");

(globalThis as typeof globalThis & { IS_REACT_ACT_ENVIRONMENT?: boolean }).IS_REACT_ACT_ENVIRONMENT = true;

function buttonByText(scope: Element, text: string): HTMLButtonElement | undefined {
  return [...scope.querySelectorAll("button")].find((btn) => btn.textContent?.trim() === text);
}

const EXPERIMENT = {
  normalization_enabled: true,
  follow_up_rewrite_enabled: true,
  query_correction_enabled: false,
  query_rewrite_use_llm: false,
  multi_query_enabled: true,
  multi_query_use_llm: false,
  query_decomposition_enabled: false,
  retrieval_mode: "hybrid",
  reranker_enabled: true,
  cache_enabled: true,
  audience_priority_enabled: true,
  audience_context_enabled: true,
  official_priority_enabled: true,
  graph_curriculum_enabled: false,
  graph_regulation_enabled: false,
  graph_aggregate_enabled: false,
};

describe("ConfigPage", () => {
  let container: HTMLDivElement;
  let root: Root;

  beforeEach(() => {
    vi.clearAllMocks();
    if (typeof globalThis.ResizeObserver === "undefined") {
      globalThis.ResizeObserver = class {
        observe() {}
        unobserve() {}
        disconnect() {}
      };
    }
    mockExperiment.get.mockResolvedValue({ experiment: EXPERIMENT });
    mockModels.registry.mockResolvedValue({
      profiles: [{ id: "p1", kind: "llm", name: "Qwen 7B", provider: "ollama" }],
      active: { llm: null, embedding: null, reranker: null },
    });
    container = document.createElement("div");
    document.body.appendChild(container);
    root = createRoot(container);
  });

  afterEach(() => {
    act(() => root.unmount());
    container.remove();
  });

  it("đếm thay đổi chưa lưu, cho phép Hoàn tác và gọi toast thành công khi lưu", async () => {
    mockExperiment.save.mockResolvedValue({
      experiment: {
        normalization_enabled: true,
        follow_up_rewrite_enabled: true,
        query_correction_enabled: false,
        query_rewrite_use_llm: false,
        multi_query_enabled: true,
        multi_query_use_llm: false,
        query_decomposition_enabled: false,
        retrieval_mode: "vector",
        reranker_enabled: false,
        cache_enabled: true,
        audience_priority_enabled: true,
        audience_context_enabled: true,
        official_priority_enabled: true,
        graph_curriculum_enabled: false,
        graph_regulation_enabled: false,
        graph_aggregate_enabled: false,
      },
    });

    await act(async () => {
      root.render(<ConfigPage />);
    });

    await vi.waitFor(() => expect(container.querySelector('[aria-label="Xếp hạng lại"]')).not.toBeNull());
    expect(container.textContent).not.toContain("thay đổi chưa lưu");

    const rerankSwitch = container.querySelector<HTMLButtonElement>('[aria-label="Xếp hạng lại"]')!;
    const vectorBtn = buttonByText(container, "Vector")!;
    await act(async () => {
      rerankSwitch.click();
      vectorBtn.click();
    });

    const bar = await vi.waitFor(() => {
      const region = container.querySelector('[aria-label="Thay đổi chưa lưu"]');
      expect(region?.textContent).toContain("2 thay đổi chưa lưu");
      return region!;
    });

    await act(async () => {
      buttonByText(bar, "Hoàn tác")!.click();
    });
    await vi.waitFor(() => expect(container.querySelector('[aria-label="Thay đổi chưa lưu"]')).toBeNull());

    await act(async () => {
      rerankSwitch.click();
      vectorBtn.click();
    });
    const dirtyBar = await vi.waitFor(() => container.querySelector('[aria-label="Thay đổi chưa lưu"]')!);
    await act(async () => {
      buttonByText(dirtyBar, "Lưu cấu hình")!.click();
    });

    await vi.waitFor(() => expect(mockExperiment.save).toHaveBeenCalledTimes(1));
    expect(mockExperiment.save).toHaveBeenCalledWith(
      expect.objectContaining({ retrieval_mode: "vector", reranker_enabled: false })
    );
    expect(mockNotify.success).toHaveBeenCalledWith("Đã lưu cấu hình", expect.any(String));
  });

  it("báo toast lỗi và giữ thay đổi khi lưu cấu hình thất bại", async () => {
    mockExperiment.save.mockRejectedValue(new ApiError({ status: 500, detail: "Không kết nối được CSDL cấu hình" }));

    await act(async () => {
      root.render(<ConfigPage />);
    });
    const cacheSwitch = await vi.waitFor(
      () => container.querySelector<HTMLButtonElement>('[aria-label="Bộ nhớ đệm"]')!
    );

    await act(async () => {
      cacheSwitch.click();
    });

    const bar = await vi.waitFor(() => container.querySelector('[aria-label="Thay đổi chưa lưu"]')!);
    await act(async () => {
      buttonByText(bar, "Lưu cấu hình")!.click();
    });

    await vi.waitFor(() =>
      expect(mockNotify.error).toHaveBeenCalledWith("Không lưu được cấu hình", "Không kết nối được CSDL cấu hình")
    );
    expect(container.querySelector('[aria-label="Thay đổi chưa lưu"]')?.textContent).toContain("1 thay đổi chưa lưu");
  });

  it("không hiện Cách chia đoạn và Bộ đoạn chia cố định trên tab Chatbot", async () => {
    await act(async () => {
      root.render(<ConfigPage />);
    });

    await vi.waitFor(() => expect(container.querySelector('[aria-label="Xếp hạng lại"]')).not.toBeNull());
    expect(container.textContent).not.toContain("CHUNK_STRATEGY");
    expect(container.textContent).not.toContain("FIXED_CHUNKS_ENABLED");
  });

  it("bật/tắt các bước LLM trước truy xuất và lưu cùng cờ thực nghiệm", async () => {
    mockExperiment.save.mockImplementation(async (payload) => ({ experiment: payload }));
    await act(async () => {
      root.render(<ConfigPage />);
    });

    const rewriteSwitch = await vi.waitFor(
      () => container.querySelector<HTMLButtonElement>('[aria-label="Viết lại truy vấn bằng LLM"]')!
    );
    expect(rewriteSwitch.getAttribute("aria-checked")).toBe("false");
    for (const label of ["Sửa chính tả câu hỏi bằng LLM", "Tạo nhiều truy vấn", "Tạo nhiều truy vấn bằng LLM"]) {
      expect(container.querySelector(`[aria-label="${label}"]`)).not.toBeNull();
    }
    expect(container.textContent).toContain("MULTI_QUERY_USE_LLM");

    await act(async () => {
      rewriteSwitch.click();
    });
    const bar = await vi.waitFor(() => container.querySelector('[aria-label="Thay đổi chưa lưu"]')!);
    await act(async () => {
      buttonByText(bar, "Lưu cấu hình")!.click();
    });

    await vi.waitFor(() =>
      expect(mockExperiment.save).toHaveBeenCalledWith(expect.objectContaining({ query_rewrite_use_llm: true }))
    );
  });

  it("hiển thị công tắc tách câu hỏi nhiều ý và không có ô MAX_QUERIES trên tab Chatbot", async () => {
    mockExperiment.save.mockImplementation(async (payload) => ({ experiment: payload }));
    await act(async () => {
      root.render(<ConfigPage />);
    });

    const switchButton = await vi.waitFor(
      () => container.querySelector<HTMLButtonElement>('[aria-label="Tách câu hỏi nhiều ý"]')!
    );
    expect(switchButton.getAttribute("aria-checked")).toBe("false");
    expect(container.textContent).toContain("QUERY_DECOMPOSITION_ENABLED");
    // Giới hạn số truy vấn con vẫn ở `.env` / khối retrieval: tab Chatbot không có ô này.
    expect(container.textContent).not.toContain("QUERY_DECOMPOSITION_MAX_QUERIES");

    await act(async () => {
      switchButton.click();
    });
    const bar = await vi.waitFor(() => container.querySelector('[aria-label="Thay đổi chưa lưu"]')!);
    await act(async () => {
      buttonByText(bar, "Lưu cấu hình")!.click();
    });

    await vi.waitFor(() =>
      expect(mockExperiment.save).toHaveBeenCalledWith(
        expect.objectContaining({ query_decomposition_enabled: true })
      )
    );
  });

  it("hiển thị và lưu hai cờ đối tượng áp dụng ngữ cảnh và ưu tiên văn bản chính thức trên tab Chatbot", async () => {
    mockExperiment.save.mockImplementation(async (payload) => ({ experiment: payload }));
    await act(async () => {
      root.render(<ConfigPage />);
    });

    const contextSwitch = await vi.waitFor(
      () => container.querySelector<HTMLButtonElement>('[aria-label="Nêu đối tượng áp dụng trong ngữ cảnh"]')!
    );
    const officialSwitch = container.querySelector<HTMLButtonElement>('[aria-label="Ưu tiên văn bản chính thức"]')!;
    expect(contextSwitch.getAttribute("aria-checked")).toBe("true");
    expect(officialSwitch.getAttribute("aria-checked")).toBe("true");
    expect(container.textContent).toContain("AUDIENCE_CONTEXT_ENABLED");
    expect(container.textContent).toContain("OFFICIAL_PRIORITY_ENABLED");

    await act(async () => {
      contextSwitch.click();
      officialSwitch.click();
    });
    const bar = await vi.waitFor(() => container.querySelector('[aria-label="Thay đổi chưa lưu"]')!);
    await act(async () => {
      buttonByText(bar, "Lưu cấu hình")!.click();
    });

    await vi.waitFor(() =>
      expect(mockExperiment.save).toHaveBeenCalledWith(
        expect.objectContaining({ audience_context_enabled: false, official_priority_enabled: false })
      )
    );
  });
});
