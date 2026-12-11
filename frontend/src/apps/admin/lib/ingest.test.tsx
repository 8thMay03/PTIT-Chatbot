import { act, useState } from "react";
import { createRoot, type Root } from "react-dom/client";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { ApiError } from "@/api/errors";
import type { KnowledgeGroup } from "@/api/types";
import type { AudienceValue, StepState } from "./ingest";

const mockDocuments = {
  parsers: vi.fn().mockResolvedValue({ parsers: [] }),
  store: vi.fn(),
  parse: vi.fn(),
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

function openSelect(trigger: HTMLElement): HTMLElement[] {
  act(() => {
    trigger.focus();
    trigger.dispatchEvent(new KeyboardEvent("keydown", { key: "ArrowDown", bubbles: true }));
  });
  return [...document.body.querySelectorAll<HTMLElement>('[role="option"]')];
}

function chooseSelect(trigger: HTMLElement, label: string) {
  const options = openSelect(trigger);
  const item = options.find((el) => el.textContent?.trim() === label);
  if (!item) throw new Error(`Không thấy lựa chọn "${label}"`);
  act(() => {
    item.click();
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

    const trigger = container.querySelector<HTMLButtonElement>('button[aria-label="Nguồn ban hành"]')!;
    expect(trigger.textContent).toContain("Phòng Đào tạo");
    expect(latest).toBe("Phòng Đào tạo");
    expect(container.querySelector("input")).toBeNull();

    const optionLabels = openSelect(trigger).map((el) => el.textContent?.trim());
    expect(optionLabels).toEqual(["Phòng Đào tạo", "Phòng Công tác sinh viên", "Khác…"]);
    act(() => {
      trigger.dispatchEvent(new KeyboardEvent("keydown", { key: "Escape", bubbles: true }));
    });

    act(() => buttonByText(container, "Đổi nhóm")!.click());
    expect(latest).toBe("Phòng Công tác sinh viên");
    expect(trigger.textContent).toContain("Phòng Công tác sinh viên");

    chooseSelect(trigger, "Khác…");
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
    expect(container.querySelector('button[aria-label="Nguồn ban hành"]')?.textContent).toContain("Khác…");
    expect(container.querySelector<HTMLInputElement>("input")!.value).toBe("Cổng thông tin PTIT");
  });
});

describe("ingestDocument", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    mockDocuments.metadata.mockResolvedValue({ is_scanned: false });
  });

  it("lưu tệp rồi tự trích xuất bằng job nền, không gọi chunk riêng", async () => {
    const current: StepState[] = ["todo", "todo"];
    mockDocuments.store.mockResolvedValue({ id: "doc1", status: "processing" });
    mockDocuments.parse.mockResolvedValue({ id: "job1", status: "succeeded" });

    const file = new File(["abc"], "qd.docx");
    const res = await ingestDocument(file, "g1", { title: "QĐ" }, (i, s) => {
      current[i] = s;
    });

    expect(mockDocuments.store).toHaveBeenCalledWith(file, "g1", { title: "QĐ" }, undefined);
    expect(mockDocuments.parse).toHaveBeenCalledWith("doc1", undefined);
    expect(res).toEqual({ documentId: "doc1", needsReview: false });
    expect(current).toEqual(["done", "done"]);
    expect(mockDocuments.chunk).not.toHaveBeenCalled();
    expect(mockDocuments.updateMetadata).not.toHaveBeenCalled();
  });

  it("bản mới gửi supersedesId cho store", async () => {
    mockDocuments.store.mockResolvedValue({ id: "doc-v2", status: "processing" });
    mockDocuments.parse.mockResolvedValue({ id: "job2", status: "succeeded" });

    const file = new File(["abc"], "qd.docx");
    await ingestDocument(file, "g1", { title: "QĐ" }, () => undefined, "doc-v1");

    expect(mockDocuments.store).toHaveBeenCalledWith(file, "g1", { title: "QĐ" }, "doc-v1");
  });

  it("đợi job queued/running xong rồi mới trả kết quả", async () => {
    mockDocuments.store.mockResolvedValue({ id: "doc1", status: "processing" });
    mockDocuments.parse.mockResolvedValue({ id: "job1", status: "queued" });
    mockDocuments.job.mockResolvedValue({ id: "job1", status: "succeeded" });

    vi.useFakeTimers();
    try {
      const promise = ingestDocument(new File(["a"], "a.pdf"), "g1", { title: "A" }, () => undefined);
      await vi.advanceTimersByTimeAsync(2000);
      await expect(promise).resolves.toEqual({ documentId: "doc1", needsReview: false });
    } finally {
      vi.useRealTimers();
    }
    expect(mockDocuments.job).toHaveBeenCalledWith("job1");
  });

  it("F1: đọc is_scanned từ GET /documents/{id}/metadata để dừng kiểm tra bản scan", async () => {
    mockDocuments.store.mockResolvedValue({ id: "doc-scan", status: "processing" });
    mockDocuments.parse.mockResolvedValue({ id: "job-scan", status: "succeeded" });
    mockDocuments.metadata.mockResolvedValue({ id: "doc-scan", is_scanned: true, status: "needs_review" });

    const res = await ingestDocument(new File(["scan"], "scan.pdf"), "g1", { title: "Bản scan" }, () => undefined);

    expect(mockDocuments.metadata).toHaveBeenCalledWith("doc-scan");
    expect(res).toEqual({ documentId: "doc-scan", needsReview: true });
  });

  it("job lỗi ném kèm documentId và stage extract, bước 1 failed", async () => {
    const current: StepState[] = ["todo", "todo"];
    mockDocuments.store.mockResolvedValue({ id: "doc1", status: "processing" });
    mockDocuments.parse.mockResolvedValue({
      id: "job1",
      status: "failed",
      error: "Mô hình nhúng trả vector 1024 chiều nhưng VECTOR_DIM=1536.",
    });

    let caught: unknown;
    try {
      await ingestDocument(new File(["abc"], "qd.docx"), "g1", { title: "QĐ" }, (i, s) => {
        current[i] = s;
      });
    } catch (err) {
      caught = err;
    }

    expect(current).toEqual(["done", "failed"]);
    const info = ingestError(caught);
    expect(info.extract).toBe(true);
    expect(info.documentId).toBe("doc1");
    expect(info.message).toContain("VECTOR_DIM=1536");
    expect(formatIndexFailure(info.message)).toContain("Tài liệu đã được lưu ở trạng thái Chờ kiểm tra. Có thể thử lại sau khi khắc phục.");
  });

  it("store lỗi giữ nguyên lỗi API, chưa có documentId và không gọi parse", async () => {
    mockDocuments.store.mockRejectedValue(new ApiError({ status: 409, detail: "Nhóm đã có tài liệu “a.pdf”." }));

    let caught: unknown;
    try {
      await ingestDocument(new File(["a"], "a.pdf"), "g1", { title: "A" }, () => undefined);
    } catch (err) {
      caught = err;
    }

    const info = ingestError(caught);
    expect(info.documentId).toBeNull();
    expect(info.message).toContain("Nhóm đã có tài liệu");
    expect(mockDocuments.parse).not.toHaveBeenCalled();
  });
});
