// API của trang quản trị: CN01 (admin), CN07 tài liệu, CN08 phiên bản, CN09 phản hồi, cấu hình mục 2.7.1.
import { api } from "@/api/http";
import type {
  AdminSession,
  DocumentChunks,
  DocumentItem,
  DocumentMarkdown,
  DocumentMetadata,
  DocumentMetadataUpdate,
  ExperimentConfig,
  FeedbackListItem,
  KnowledgeGroup,
  ModelRegistry,
  ParseJob,
  ParserOption,
  Rating,
} from "./types";

const id = encodeURIComponent;

export const adminAuth = {
  session: (signal?: AbortSignal) => api<AdminSession>("admin/session", { signal }),
  login: (email: string, password: string) => api<AdminSession>("admin/login", { method: "POST", body: { email, password } }),
  logout: () => api<AdminSession>("admin/logout", { method: "POST" }),
};

export const documents = {
  list: (signal?: AbortSignal) => api<{ documents: DocumentItem[] }>("documents", { signal }),
  parsers: (fileName: string, signal?: AbortSignal) =>
    api<{ parsers: ParserOption[] }>("parsers", { query: { file_name: fileName }, signal }),
  /** `parserName` trống = bộ trích xuất mặc định của backend (Docling cho PDF/DOCX). */
  upload: (file: File, groupId: string, parserName?: string) => {
    const form = new FormData();
    form.append("file", file);
    form.append("dataset_id", groupId);
    if (parserName) form.append("parser_name", parserName);
    return api<ParseJob>("documents", { method: "POST", body: form, timeout: 120_000 });
  },
  job: (jobId: string, signal?: AbortSignal) => api<ParseJob>(`parse-jobs/${id(jobId)}`, { signal }),
  metadata: (docId: string, signal?: AbortSignal) => api<DocumentMetadata>(`documents/${id(docId)}/metadata`, { signal }),
  updateMetadata: (docId: string, payload: DocumentMetadataUpdate) =>
    api<DocumentMetadata>(`documents/${id(docId)}/metadata`, { method: "PATCH", body: payload }),
  chunk: (docId: string) => api<DocumentItem>(`documents/${id(docId)}/chunk`, { method: "POST", timeout: 600_000 }),
  chunks: (docId: string, signal?: AbortSignal) =>
    api<DocumentChunks>(`documents/${id(docId)}/chunks`, { query: { limit: 200 }, signal }),
  markdown: (docId: string, signal?: AbortSignal) => api<DocumentMarkdown>(`documents/${id(docId)}/markdown`, { signal }),
  saveMarkdown: (docId: string, text: string, baseHash: string) =>
    api<DocumentMarkdown>(`documents/${id(docId)}/markdown`, { method: "PUT", body: { text, base_hash: baseHash } }),
  fileUrl: (docId: string) => `${(import.meta.env.VITE_API_BASE_URL ?? "/api").replace(/\/+$/, "")}/documents/${id(docId)}/file?inline=true`,
  softDelete: (docId: string) => api<DocumentMetadata>(`documents/${id(docId)}/soft-delete`, { method: "POST" }),
  // Tài liệu nạp lỗi trích xuất (UC07 3b) chưa được kích hoạt: xóa hẳn để tải lại.
  remove: (docId: string) => api<unknown>(`documents/${id(docId)}`, { method: "DELETE" }),
  supersede: (oldId: string, newId: string) =>
    api<DocumentMetadata>(`documents/${id(oldId)}/supersede`, { method: "POST", body: { new_document_id: newId } }),
};

export const groups = {
  list: (signal?: AbortSignal) => api<KnowledgeGroup[]>("knowledge-groups", { signal }),
};

export const adminFeedback = {
  list: (params: { rating?: Rating; answer_status?: string }, signal?: AbortSignal) =>
    api<{ total: number; items: FeedbackListItem[] }>("admin/feedback", { query: { ...params, limit: 100 }, signal }),
};

export const experiment = {
  get: (signal?: AbortSignal) => api<{ experiment: ExperimentConfig }>("config", { signal }),
  save: (payload: Partial<ExperimentConfig>) => api<{ experiment: ExperimentConfig }>("config", { method: "PUT", body: { experiment: payload } }),
};

export const models = {
  registry: (signal?: AbortSignal) => api<ModelRegistry>("model-profiles", { signal }),
  activate: (kind: "llm" | "embedding" | "reranker", profileId: string | null) =>
    api<ModelRegistry>("model-profiles/activate", { method: "POST", body: { kind, profile_id: profileId } }),
};
