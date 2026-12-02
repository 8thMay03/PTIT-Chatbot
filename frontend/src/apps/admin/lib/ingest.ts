import { documents as documentsApi } from "@/api/admin";
import { errorMessage } from "@/api/errors";
import type { AudienceItem, DocumentMetadataUpdate, ParseJob } from "@/api/types";

// Định dạng backend nhận (parsers: PDF, DOCX qua Docling/LlamaParse); UC07 2a.
export const ACCEPT = ".pdf,.docx";
const ACCEPTED_EXT = [".pdf", ".docx"];

export function isAccepted(file: File): boolean {
  const name = file.name.toLowerCase();
  return ACCEPTED_EXT.some((ext) => name.endsWith(ext));
}

export type StepState = "todo" | "running" | "done" | "failed";

export interface IngestResult {
  documentId: string;
  needsReview: boolean;
}

const sleep = (ms: number) => new Promise((resolve) => setTimeout(resolve, ms));

async function waitForJob(job: ParseJob): Promise<ParseJob> {
  let current = job;
  while (current.status === "queued" || current.status === "running") {
    await sleep(1500);
    current = await documentsApi.job(current.id);
  }
  return current;
}

/**
 * UC07 b2–b6: tải lên → trích xuất (job nền) → lưu metadata → chia đoạn, lập chỉ mục, kích hoạt.
 * Bản scan (is_scanned) dừng ở "chờ kiểm tra" để quản trị viên xác nhận (3a).
 */
export async function ingestDocument(
  file: File,
  groupId: string,
  metadata: DocumentMetadataUpdate,
  onStep: (index: number, state: StepState) => void,
  parserName?: string
): Promise<IngestResult> {
  onStep(0, "running");
  let job: ParseJob;
  try {
    job = await documentsApi.upload(file, groupId, parserName);
  } catch (err) {
    onStep(0, "failed");
    throw err;
  }
  onStep(0, "done");
  onStep(1, "running");
  let finished: ParseJob;
  try {
    finished = await waitForJob(job);
  } catch (err) {
    onStep(1, "failed");
    throw err;
  }
  const documentId = finished.document_id ?? finished.result?.id ?? null;
  if (finished.status !== "succeeded" || !documentId) {
    onStep(1, "failed");
    throw Object.assign(new Error(finished.error || "Không trích xuất được nội dung."), { documentId, stage: "extract" });
  }
  onStep(1, "done");
  let docMeta: { is_scanned?: boolean } | null;
  try {
    await documentsApi.updateMetadata(documentId, metadata);
    docMeta = await documentsApi.metadata(documentId);
  } catch (err) {
    const cause = err instanceof Error ? err : new Error(errorMessage(err));
    throw Object.assign(cause, { documentId, stage: "metadata" });
  }
  // Bản scan được backend gắn is_scanned sau trích xuất; không dùng giá trị từ form.
  if (docMeta?.is_scanned) return { documentId, needsReview: true };
  // Chia đoạn và lập chỉ mục chạy trong một lời gọi API nên hai bước cùng chạy và cùng lỗi.
  onStep(2, "running");
  onStep(3, "running");
  try {
    await documentsApi.chunk(documentId);
  } catch (err) {
    onStep(2, "failed");
    onStep(3, "failed");
    const cause = err instanceof Error ? err : new Error(errorMessage(err));
    throw Object.assign(cause, { documentId, stage: "index" });
  }
  onStep(2, "done");
  onStep(3, "done");
  onStep(4, "done");
  return { documentId, needsReview: false };
}

/** Các khóa hiện hành: năm nay và năm khóa trước (mã khóa theo năm tuyển sinh, Dyy). */
export function recentCohorts(now = new Date()): string[] {
  const fullYear = now.getFullYear();
  return Array.from({ length: 6 }, (_, i) => `D${String((fullYear - 5 + i) % 100).padStart(2, "0")}`);
}

export interface AudienceValue {
  cohorts: string[];
  majors: string[];
}

/** Khóa × ngành → bản ghi audiences; danh sách rỗng nghĩa là áp dụng cho tất cả. */
export function toAudienceItems(value: AudienceValue): AudienceItem[] {
  const cohorts = value.cohorts.length ? value.cohorts : [null];
  const majors = value.majors.length ? value.majors : [null];
  return cohorts.flatMap((cohort) => majors.map((major) => ({ cohort, major }))).filter((item) => item.cohort || item.major);
}

export function fromAudienceItems(items: AudienceItem[]): AudienceValue {
  const docLevel = items.filter((item) => !item.chunk_id);
  return {
    cohorts: [...new Set(docLevel.map((a) => a.cohort).filter((c): c is string => !!c))].sort(),
    majors: [...new Set(docLevel.map((a) => a.major).filter((m): m is string => !!m))].sort(),
  };
}

export function sameAudience(a: AudienceValue, b: AudienceValue): boolean {
  const key = (v: AudienceValue) => `${[...v.cohorts].sort().join(",")}|${[...v.majors].sort().join(",")}`;
  return key(a) === key(b);
}

const INDEX_SAVED_NOTE = "Tài liệu đã được lưu ở trạng thái Chờ kiểm tra. Có thể thử lại sau khi khắc phục.";

export function formatIndexFailure(message: string): string {
  return `${message} ${INDEX_SAVED_NOTE}`;
}

export function ingestError(err: unknown): {
  message: string;
  documentId: string | null;
  extract: boolean;
  stage: "extract" | "metadata" | "index" | null;
} {
  const info = err as { documentId?: string | null; stage?: string };
  const stage =
    info?.stage === "extract" || info?.stage === "metadata" || info?.stage === "index" ? info.stage : null;
  return {
    message: errorMessage(err),
    documentId: info?.documentId ?? null,
    extract: stage === "extract",
    stage,
  };
}
