import { documents as documentsApi } from "@/api/admin";
import { errorMessage } from "@/api/errors";
import type { AudienceItem, DocumentItem, DocumentMetadataUpdate, ParseJob } from "@/api/types";

// Định dạng backend nhận (parsers: PDF, DOCX qua Docling/LlamaParse; Markdown/văn bản thuần đọc thẳng); UC07 2a.
export const ACCEPT = ".pdf,.docx,.md,.txt";
const ACCEPTED_EXT = [".pdf", ".docx", ".md", ".txt"];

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
 * Chạy trích xuất (job nền: trích xuất, chia đoạn, lập chỉ mục) cho tài liệu đã lưu.
 * Bản scan (is_scanned) dừng ở "chờ kiểm tra" để quản trị viên xác nhận (UC07 3a).
 */
export async function extractStoredDocument(
  documentId: string,
  onStep: (index: number, state: StepState) => void,
  parserName?: string
): Promise<IngestResult> {
  onStep(1, "running");
  try {
    const finished = await waitForJob(await documentsApi.parse(documentId, parserName));
    if (finished.status !== "succeeded") {
      throw new Error(finished.error || "Không trích xuất được nội dung.");
    }
    const docMeta = await documentsApi.metadata(documentId);
    onStep(1, "done");
    return { documentId, needsReview: Boolean(docMeta?.is_scanned) };
  } catch (err) {
    onStep(1, "failed");
    const cause = err instanceof Error ? err : new Error(errorMessage(err));
    throw Object.assign(cause, { documentId, stage: "extract" });
  }
}

/**
 * UC07: lưu tệp và thông tin văn bản (đang xử lý) rồi tự trích xuất. `supersedesId` đặt thì
 * tài liệu là bản mới thay bản cũ và chỉ có hiệu lực khi chia đoạn xong (UC08).
 */
export async function ingestDocument(
  file: File,
  groupId: string,
  metadata: DocumentMetadataUpdate,
  onStep: (index: number, state: StepState) => void,
  supersedesId?: string,
  parserName?: string
): Promise<IngestResult> {
  onStep(0, "running");
  let stored: DocumentItem;
  try {
    stored = await documentsApi.store(file, groupId, metadata, supersedesId);
  } catch (err) {
    onStep(0, "failed");
    throw err;
  }
  onStep(0, "done");
  return extractStoredDocument(stored.id, onStep, parserName);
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
} {
  const info = err as { documentId?: string | null; stage?: string };
  return {
    message: errorMessage(err),
    documentId: info?.documentId ?? null,
    extract: info?.stage === "extract",
  };
}
