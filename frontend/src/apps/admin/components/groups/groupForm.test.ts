import { describe, expect, it } from "vitest";
import { ApiError } from "@/api/errors";
import type { DatasetItem } from "@/api/types";
import {
  buildCreatePayload,
  buildUpdatePayload,
  emptyGroupForm,
  serverGroupErrors,
  toGroupForm,
  validateGroupForm,
} from "./groupForm";

const GROUP: DatasetItem = {
  id: "g1",
  name: "Học phí",
  description: "Biểu phí",
  enabled: true,
  department: "Phòng Tài chính",
  contact: "taichinh@ptit.edu.vn",
  is_default: false,
  document_count: 3,
  chunk_count: 40,
  pending_count: 0,
  stale_document_count: 0,
  stale_chunk_count: 0,
  size_bytes: null,
  created_at: null,
  updated_at: null,
};

describe("groupForm", () => {
  it("kiểm tra giới hạn giống server, tính độ dài sau khi trim", () => {
    expect(validateGroupForm(emptyGroupForm)).toEqual({
      name: "Nhập tên nhóm.",
      department: "Nhập phòng ban phụ trách.",
    });
    const errors = validateGroupForm({
      ...emptyGroupForm,
      name: "x".repeat(101),
      department: "y".repeat(151),
      contact: "z".repeat(256),
      description: "w".repeat(501),
    });
    expect(Object.keys(errors).sort()).toEqual(["contact", "department", "description", "name"]);
    expect(validateGroupForm({ ...emptyGroupForm, name: "a\u0007b", department: "P" }).name).toMatch(/điều khiển/);
    expect(validateGroupForm({ ...emptyGroupForm, name: `  ${"x".repeat(100)}  `, department: " P " })).toEqual({});
  });

  it("tạo nhóm: trim, bỏ trường tùy chọn rỗng, gửi bật/tắt và mặc định", () => {
    expect(
      buildCreatePayload({ ...emptyGroupForm, name: " Mới ", department: " Phòng ", contact: "  ", isDefault: true })
    ).toEqual({ name: "Mới", department: "Phòng", enabled: true, is_default: true });
  });

  it("sửa nhóm: chỉ gửi trường đã đổi, xóa trắng thì gửi clear_*", () => {
    const form = toGroupForm(GROUP);
    expect(buildUpdatePayload(GROUP, form)).toEqual({});
    expect(buildUpdatePayload(GROUP, { ...form, name: " Học phí " })).toEqual({});
    expect(buildUpdatePayload(GROUP, { ...form, name: "Học phí 2026", enabled: false })).toEqual({
      name: "Học phí 2026",
      enabled: false,
    });
    expect(buildUpdatePayload(GROUP, { ...form, contact: "", description: " " })).toEqual({
      clear_contact: true,
      clear_description: true,
    });
    expect(buildUpdatePayload(GROUP, { ...form, isDefault: true, department: "Phòng KH-TC" })).toEqual({
      department: "Phòng KH-TC",
      is_default: true,
    });
  });

  it("ánh xạ lỗi 409 vào tên nhóm và 422 theo loc", () => {
    expect(serverGroupErrors(new ApiError({ status: 409, detail: "Nhóm “Học phí” đã tồn tại." }))).toEqual({
      fields: { name: "Nhóm “Học phí” đã tồn tại." },
      general: "",
    });
    const unprocessable = new ApiError({
      status: 422,
      detail: "department: Value error, Phòng ban phụ trách không được để trống.",
      payload: {
        detail: [
          { loc: ["body", "department"], msg: "Value error, Phòng ban phụ trách không được để trống." },
          { loc: ["body"], msg: "Dữ liệu không hợp lệ." },
        ],
      },
    });
    expect(serverGroupErrors(unprocessable)).toEqual({
      fields: { department: "Phòng ban phụ trách không được để trống." },
      general: "Dữ liệu không hợp lệ.",
    });
    expect(serverGroupErrors(new ApiError({ status: 409, detail: "Nhóm còn tài liệu đang xử lý." }))).toEqual({
      fields: {},
      general: "Nhóm còn tài liệu đang xử lý.",
    });
  });
});
