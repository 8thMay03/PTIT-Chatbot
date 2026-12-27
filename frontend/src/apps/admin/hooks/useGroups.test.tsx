import { act } from "react";
import { createRoot, type Root } from "react-dom/client";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { ApiError } from "@/api/errors";

const mockList = vi.fn();
vi.mock("@/api/admin", () => ({ groups: { list: mockList } }));

const { useGroups } = await import("./useGroups");
type GroupsState = ReturnType<typeof useGroups>;

(globalThis as typeof globalThis & { IS_REACT_ACT_ENVIRONMENT?: boolean }).IS_REACT_ACT_ENVIRONMENT = true;

const G1 = { id: "g1", name: "Học vụ", department: "Phòng Giáo vụ", contact: null, is_default: false, is_enabled: true };
const G2 = { id: "g2", name: "Học phí", department: "Phòng Tài chính", contact: null, is_default: true, is_enabled: true };

describe("useGroups", () => {
  let container: HTMLDivElement;
  let root: Root;
  let state: GroupsState;

  function Probe() {
    state = useGroups();
    return null;
  }

  beforeEach(() => {
    vi.clearAllMocks();
    container = document.createElement("div");
    root = createRoot(container);
  });

  afterEach(() => {
    act(() => root.unmount());
  });

  it("phân biệt đang tải, đã tải và tải lại sau khi ghi", async () => {
    let resolve!: (value: unknown) => void;
    mockList.mockReturnValueOnce(new Promise((r) => (resolve = r)));
    await act(async () => root.render(<Probe />));
    expect(state.loading).toBe(true);
    expect(state.groups).toEqual([]);

    await act(async () => resolve([G1]));
    expect(state.loading).toBe(false);
    expect(state.error).toBe("");
    expect(state.groups).toEqual([G1]);

    mockList.mockResolvedValueOnce([G1, G2]);
    await act(async () => state.reload());
    expect(state.groups).toEqual([G1, G2]);
    expect(mockList).toHaveBeenCalledTimes(2);
  });

  it("báo lỗi thay vì trả danh sách rỗng và giữ danh sách cũ khi tải lại lỗi", async () => {
    mockList.mockRejectedValueOnce(new ApiError({ status: 0, code: "network", detail: "Mất mạng." }));
    await act(async () => root.render(<Probe />));
    expect(state.loading).toBe(false);
    expect(state.error).toBe("Mất mạng.");

    mockList.mockResolvedValueOnce([G1]);
    await act(async () => state.reload());
    expect(state.error).toBe("");
    expect(state.groups).toEqual([G1]);

    mockList.mockRejectedValueOnce(new ApiError({ status: 500, detail: "Lỗi máy chủ." }));
    await act(async () => state.reload());
    expect(state.error).toBe("Lỗi máy chủ.");
    expect(state.groups).toEqual([G1]);
  });
});
