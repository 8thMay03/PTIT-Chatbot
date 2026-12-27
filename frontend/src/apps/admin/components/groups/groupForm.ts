import { ApiError } from "@/api/errors";
import type { DatasetCreatePayload, DatasetItem, DatasetUpdatePayload } from "@/api/types";

// Giới hạn khớp `POST/PATCH /datasets` (backend/app/api/schemas.py).
export const GROUP_LIMITS = { name: 100, department: 150, contact: 255, description: 500 } as const;

export type GroupField = keyof typeof GROUP_LIMITS;

export interface GroupFormValue {
  name: string;
  department: string;
  contact: string;
  description: string;
  enabled: boolean;
  isDefault: boolean;
}

export type GroupFieldErrors = Partial<Record<GroupField, string>>;

export const emptyGroupForm: GroupFormValue = {
  name: "",
  department: "",
  contact: "",
  description: "",
  enabled: true,
  isDefault: false,
};

export function toGroupForm(group: DatasetItem): GroupFormValue {
  return {
    name: group.name,
    department: group.department,
    contact: group.contact ?? "",
    description: group.description ?? "",
    enabled: group.enabled,
    isDefault: group.is_default,
  };
}

// eslint-disable-next-line no-control-regex
const CONTROL_CHARS = /[\u0000-\u001f\u007f]/;

/** Kiểm tra phía client theo cùng quy tắc với server (độ dài tính sau khi bỏ khoảng trắng hai đầu). */
export function validateGroupForm(form: GroupFormValue): GroupFieldErrors {
  const errors: GroupFieldErrors = {};
  const name = form.name.trim();
  if (!name) errors.name = "Nhập tên nhóm.";
  else if (name.length > GROUP_LIMITS.name) errors.name = `Tên nhóm tối đa ${GROUP_LIMITS.name} ký tự.`;
  else if (CONTROL_CHARS.test(name)) errors.name = "Tên nhóm không được chứa ký tự điều khiển.";
  const department = form.department.trim();
  if (!department) errors.department = "Nhập phòng ban phụ trách.";
  else if (department.length > GROUP_LIMITS.department)
    errors.department = `Phòng ban tối đa ${GROUP_LIMITS.department} ký tự.`;
  if (form.contact.trim().length > GROUP_LIMITS.contact)
    errors.contact = `Thông tin liên hệ tối đa ${GROUP_LIMITS.contact} ký tự.`;
  if (form.description.trim().length > GROUP_LIMITS.description)
    errors.description = `Mô tả tối đa ${GROUP_LIMITS.description} ký tự.`;
  return errors;
}

export function buildCreatePayload(form: GroupFormValue): DatasetCreatePayload {
  const description = form.description.trim();
  const contact = form.contact.trim();
  return {
    name: form.name.trim(),
    department: form.department.trim(),
    ...(description ? { description } : {}),
    ...(contact ? { contact } : {}),
    enabled: form.enabled,
    is_default: form.isDefault,
  };
}

/** Nhóm mặc định luôn bật: tick mặc định thì công tắc "Bật nhóm" tự gạt sang bật. */
export function applyGroupFormPatch(form: GroupFormValue, next: Partial<GroupFormValue>): GroupFormValue {
  const merged = { ...form, ...next };
  return next.isDefault && !merged.enabled ? { ...merged, enabled: true } : merged;
}

/** Nhóm mặc định đang bật thì khóa công tắc ở trạng thái bật (nhóm mặc định cũ đang tắt vẫn bật lại được). */
export function isGroupEnabledLocked(form: GroupFormValue): boolean {
  return form.isDefault && form.enabled;
}

/** Chỉ các trường đã đổi so với dữ liệu nạp lúc mở hộp thoại; xóa trắng mô tả/liên hệ thì gửi `clear_*`. */
export function buildUpdatePayload(original: DatasetItem, form: GroupFormValue): DatasetUpdatePayload {
  const payload: DatasetUpdatePayload = {};
  const name = form.name.trim();
  if (name !== original.name) payload.name = name;
  const department = form.department.trim();
  if (department !== original.department) payload.department = department;
  const contact = form.contact.trim();
  if (contact !== (original.contact ?? "")) {
    if (contact) payload.contact = contact;
    else payload.clear_contact = true;
  }
  const description = form.description.trim();
  if (description !== (original.description ?? "")) {
    if (description) payload.description = description;
    else payload.clear_description = true;
  }
  if (form.enabled !== original.enabled) payload.enabled = form.enabled;
  if (form.isDefault !== original.is_default) payload.is_default = form.isDefault;
  return payload;
}

const FIELDS = new Set<string>(Object.keys(GROUP_LIMITS));

/**
 * Lỗi server theo trường: 409 (tên trùng) gắn vào tên nhóm; 422 đọc `loc` của Pydantic.
 * `general` là phần không gắn được vào trường nào, hiện ở đầu hộp thoại.
 */
export function serverGroupErrors(error: unknown): { fields: GroupFieldErrors; general: string } {
  if (!(error instanceof ApiError)) return { fields: {}, general: "" };
  if (error.status === 409 && /đã tồn tại/i.test(error.detail)) {
    return { fields: { name: error.detail }, general: "" };
  }
  if (error.status !== 422) return { fields: {}, general: error.detail };
  const detail = (error.payload as { detail?: unknown } | undefined)?.detail;
  if (!Array.isArray(detail)) return { fields: {}, general: error.detail };
  const fields: GroupFieldErrors = {};
  const rest: string[] = [];
  for (const item of detail as Array<{ loc?: unknown[]; msg?: unknown }>) {
    const field = Array.isArray(item?.loc) ? item.loc[item.loc.length - 1] : undefined;
    // Pydantic thêm tiền tố "Value error, " cho lỗi từ validator.
    const message = typeof item?.msg === "string" ? item.msg.replace(/^Value error,\s*/, "") : "";
    if (typeof field === "string" && FIELDS.has(field)) fields[field as GroupField] ??= message || "Giá trị không hợp lệ.";
    else if (message) rest.push(message);
  }
  return { fields, general: rest.join(" ") };
}
