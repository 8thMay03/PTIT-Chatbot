import { act, useState } from "react";
import { createRoot, type Root } from "react-dom/client";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { ApiError } from "@/api/errors";
import type { KnowledgeGroup } from "@/api/types";
import type { AudienceValue, StepState } from "./ingest";

const mockDocuments = {
  parsers: vi.fn().mockResolvedValue({ parsers: [] }),
  upload: vi.fn(),
  job: vi.fn(),
  metadata: vi.fn(),
  updateMetadata: vi.fn(),
  chunk: vi.fn(),
};

vi.mock("@/api/admin", () => ({
  documents: mockDocuments,
}));

const { MAJORS, majorName } = await import("@/lib/majors");
const {
  formatIndexFailure,
  ingestDocument,
  ingestError,
  recentCohorts,
  toAudienceItems,
} = await import("./ingest");
const { AudiencePicker } = await import("@/apps/admin/components/AudiencePicker");
const { SourceField } = await import("@/apps/admin/components/SourceField");

(globalThis as typeof globalThis & { IS_REACT_ACT_ENVIRONMENT?: boolean }).IS_REACT_ACT_ENVIRONMENT = true;

const GROUPS: KnowledgeGroup[] = [
  { id: "g1", name: "Đào tạo", department: "Phòng Đào tạo", contact: null, is_default: true, is_enabled: true },
  { id: "g2", name: "Học bổng", department: "Phòng Công tác sinh viên", contact: null, is_default: false, is_enabled: true },
  { id: "g3", name: "Tuyển sinh", department: "Phòng Đào tạo", contact: null, is_default: false, is_enabled: true },
  { id: "g4", name: "Khác", department: "", contact: null, is_default: false, is_enabled: true },
];

function changeSelect(select: HTMLSelectElement, value: string) {
  act(() => {
    const setter = Object.getOwnPropertyDescriptor(HTMLSelectElement.prototype, "value")!.set!;
    setter.call(select, value);
    select.dispatchEvent(new Event("change", { bubbles: true }));
  });
}

function changeInput(input: HTMLInputElement, value: string) {
  act(() => {
    const setter = Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, "value")!.set!;
    setter.call(input, value);
    input.dispatchEvent(new Event("input", { bubbles: true }));
  });
}

function buttonByText(scope: Element, text: string): HTMLButtonElement | undefined {
  return [...scope.querySelectorAll("button")].find((btn) => btn.textContent?.trim() === text);
}

describe("majors & recentCohorts", () => {
  it("majorName trả tên ngành chuẩn và giữ nguyên mã lạ", () => {
    expect(MAJORS.length).toBeGreaterThanOrEqual(2);
    expect(majorName("CN")).toBe("Công nghệ thông tin");
    expect(majorName("cn")).toBe("Công nghệ thông tin");
    expect(majorName("AT")).toBe("An toàn thông tin");
    expect(majorName("VT")).toBe("VT");
  });

  it("recentCohorts trả 6 khóa gần nhất gồm D21 vào năm 2026", () => {
    expect(recentCohorts(new Date(2026, 5, 1))).toEqual(["D21", "D22", "D23", "D24", "D25", "D26"]);
  });
});

describe("AudiencePicker", () => {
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

  it("chọn khóa và ngành từ danh sách, không có ô gõ tự do và gửi mã", () => {
    if (typeof globalThis.ResizeObserver === "undefined") {
      globalThis.ResizeObserver = class {
        observe() {}
        unobserve() {}
        disconnect() {}
      };
    }
    if (!Element.prototype.scrollIntoView) {
      Element.prototype.scrollIntoView = () => {};
    }
    let latest: AudienceValue = { cohorts: [], majors: [] };
    function Harness() {
      const [val, setVal] = useState<AudienceValue>({ cohorts: ["D19"], majors: [] });
      latest = val;
      return <AudiencePicker value={val} onChange={setVal} />;
    }

    act(() => root.render(<Harness />));

    expect(container.querySelector("input")).toBeNull();
    expect(buttonByText(container, "+ chọn")).toBeUndefined();
    expect(buttonByText(container, "D19")?.getAttribute("aria-pressed")).toBe("true");
    expect(buttonByText(container, "Tất cả khóa")?.getAttribute("aria-pressed")).toBe("false");

    const addMajorBtn = container.querySelector<HTMLButtonElement>('button[aria-label="Thêm ngành"]')!;
    act(() => addMajorBtn.click());

    const items = [...document.body.querySelectorAll<HTMLElement>('[data-slot="command-item"]')];
    expect(items.map((el) => el.textContent?.trim())).toEqual([
      "Công nghệ thông tin (CN)",
      "An toàn thông tin (AT)",
    ]);

    act(() => items[0].click());
    expect(latest.majors).toEqual(["CN"]);
    expect(buttonByText(container, "Công nghệ thông tin ×")).toBeTruthy();
    expect(toAudienceItems(latest)).toEqual([{ cohort: "D19", major: "CN" }]);

    act(() => buttonByText(container, "Tất cả khóa")!.click());
    expect(latest.cohorts).toEqual([]);
    expect(buttonByText(container, "Tất cả khóa")?.getAttribute("aria-pressed")).toBe("true");

    act(() => buttonByText(container, "Công nghệ thông tin ×")!.click());
    expect(latest.majors).toEqual([]);
  });

  it("chế độ compact dùng cùng kiểu chọn và hiển thị tên ngành", () => {
    if (typeof globalThis.ResizeObserver === "undefined") {
      globalThis.ResizeObserver = class {
        observe() {}
        unobserve() {}
        disconnect() {}
      };
    }
    if (!Element.prototype.scrollIntoView) {
      Element.prototype.scrollIntoView = () => {};
    }
    const onChange = vi.fn();
    act(() => {
      root.render(<AudiencePicker compact value={{ cohorts: ["D24"], majors: ["AT"] }} onChange={onChange} />);
    });
    expect(container.querySelector("input")).toBeNull();
    expect(buttonByText(container, "Tất cả khóa")).toBeTruthy();
    expect(buttonByText(container, "An toàn thông tin ×")).toBeTruthy();
    const addMajorBtn = container.querySelector<HTMLButtonElement>('button[aria-label="Thêm ngành"]')!;
    act(() => addMajorBtn.click());
    const items = [...document.body.querySelectorAll<HTMLElement>('[data-slot="command-item"]')];
    expect(items.map((el) => el.textContent?.trim())).toEqual([
      "Công nghệ thông tin (CN)",
      "An toàn thông tin (AT)",
    ]);
  });
});

describe("SourceField", () => {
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

  it("liệt kê phòng ban không trùng, mặc định theo nhóm và hỗ trợ Khác…", () => {
    let latest = "";
    function Harness() {
      const [groupId, setGroupId] = useState("g1");
      const [source, setSource] = useState("");
      latest = source;
      return (
        <div>
          <button type="button" onClick={() => setGroupId("g2")}>
            Đổi nhóm
          </button>
          <SourceField value={source} onChange={setSource} groups={GROUPS} groupId={groupId} />
        </div>
      );
    }

    act(() => root.render(<Harness />));

    const select = container.querySelector("select")!;
    expect([...select.options].map((o) => o.textContent)).toEqual([
      "Chọn đơn vị ban hành",
      "Phòng Đào tạo",
      "Phòng Công tác sinh viên",
      "Khác…",
    ]);
    expect(select.value).toBe("Phòng Đào tạo");
    expect(latest).toBe("Phòng Đào tạo");
    expect(container.querySelector("input")).toBeNull();

    act(() => buttonByText(container, "Đổi nhóm")!.click());
    expect(latest).toBe("Phòng Công tác sinh viên");
    expect(select.value).toBe("Phòng Công tác sinh viên");

    changeSelect(select, "__other__");
    expect(latest).toBe("");
    const customInput = container.querySelector<HTMLInputElement>('input[aria-label="Nguồn ban hành khác"]')!;
    expect(customInput.maxLength).toBe(255);
    changeInput(customInput, "Bộ Giáo dục và Đào tạo");
    expect(latest).toBe("Bộ Giáo dục và Đào tạo");
  });

  it("hiển thị sẵn ô nhập nếu giá trị cũ không thuộc danh sách phòng ban", () => {
    act(() => {
      root.render(<SourceField value="Cổng thông tin PTIT" onChange={() => {}} groups={GROUPS} groupId="g1" />);
    });
    expect(container.querySelector("select")!.value).toBe("__other__");
    expect(container.querySelector<HTMLInputElement>("input")!.value).toBe("Cổng thông tin PTIT");
  });
});

describe("ingestDocument", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    mockDocuments.metadata.mockResolvedValue({ is_scanned: false });
  });

  it("đặt bước 2 và 3 cùng running khi gọi chunk, rồi done cả 2-4 khi xong", async () => {
    const snapshots: StepState[][] = [];
    const current: StepState[] = ["todo", "todo", "todo", "todo", "todo"];
    const onStep = (index: number, state: StepState) => {
      current[index] = state;
      snapshots.push([...current]);
    };

    mockDocuments.upload.mockResolvedValue({ id: "job1", status: "succeeded", document_id: "doc1" });
    mockDocuments.updateMetadata.mockResolvedValue({});
    let resolveChunk!: () => void;
    mockDocuments.chunk.mockImplementation(
      () =>
        new Promise<void>((resolve) => {
          resolveChunk = resolve;
        })
    );

    const file = new File(["abc"], "qd.docx");
    const promise = ingestDocument(file, "g1", { title: "QĐ" }, onStep);

    await vi.waitFor(() => expect(mockDocuments.chunk).toHaveBeenCalledWith("doc1"));
    expect(current).toEqual(["done", "done", "running", "running", "todo"]);

    resolveChunk();
    const res = await promise;
    expect(res).toEqual({ documentId: "doc1", needsReview: false });
    expect(current).toEqual(["done", "done", "done", "done", "done"]);
    expect(snapshots.some((s) => s[4] === "done" && s[3] !== "done")).toBe(false);
  });

  it("đặt bước 2 và 3 failed và ném lỗi stage=index khi chunk lỗi", async () => {
    const current: StepState[] = ["todo", "todo", "todo", "todo", "todo"];
    mockDocuments.upload.mockResolvedValue({ id: "job1", status: "succeeded", document_id: "doc1" });
    mockDocuments.updateMetadata.mockResolvedValue({});
    const apiErr = new ApiError({ status: 503, detail: "Mô hình nhúng trả vector 1024 chiều nhưng VECTOR_DIM=1536." });
    mockDocuments.chunk.mockRejectedValue(apiErr);

    const file = new File(["abc"], "qd.docx");
    let caught: unknown;
    try {
      await ingestDocument(file, "g1", { title: "QĐ" }, (i, s) => {
        current[i] = s;
      });
    } catch (err) {
      caught = err;
    }

    expect(current).toEqual(["done", "done", "failed", "failed", "todo"]);
    const info = ingestError(caught);
    expect(info.stage).toBe("index");
    expect(info.documentId).toBe("doc1");
    expect(info.message).toContain("Mô hình nhúng trả vector 1024 chiều nhưng VECTOR_DIM=1536.");
    expect(formatIndexFailure(info.message)).toContain("Tài liệu đã được lưu ở trạng thái Chờ kiểm tra. Có thể thử lại sau khi khắc phục.");
  });

  it("F1: đọc is_scanned từ GET /documents/{id}/metadata để dừng kiểm tra bản scan", async () => {
    const current: StepState[] = ["todo", "todo", "todo", "todo", "todo"];
    mockDocuments.upload.mockResolvedValue({ id: "job-scan", status: "succeeded", document_id: "doc-scan" });
    mockDocuments.updateMetadata.mockResolvedValue({});
    mockDocuments.metadata.mockResolvedValue({ id: "doc-scan", is_scanned: true, status: "needs_review" });

    const res = await ingestDocument(new File(["scan"], "scan.pdf"), "g1", { title: "Bản scan" }, (i, s) => {
      current[i] = s;
    });

    expect(mockDocuments.metadata).toHaveBeenCalledWith("doc-scan");
    expect(res).toEqual({ documentId: "doc-scan", needsReview: true });
    expect(mockDocuments.chunk).not.toHaveBeenCalled();
    expect(current).toEqual(["done", "done", "todo", "todo", "todo"]);
  });

  it("F3: updateMetadata lỗi ném kèm documentId và stage=metadata", async () => {
    mockDocuments.upload.mockResolvedValue({ id: "job-m", status: "succeeded", document_id: "doc-meta" });
    mockDocuments.updateMetadata.mockRejectedValue(new ApiError({ status: 422, detail: "Ngày ban hành không hợp lệ." }));

    let caught: unknown;
    try {
      await ingestDocument(new File(["a"], "a.pdf"), "g1", { title: "A" }, () => undefined);
    } catch (err) {
      caught = err;
    }

    const info = ingestError(caught);
    expect(info.stage).toBe("metadata");
    expect(info.documentId).toBe("doc-meta");
    expect(info.message).toContain("Ngày ban hành không hợp lệ.");
    expect(mockDocuments.chunk).not.toHaveBeenCalled();
  });
});
