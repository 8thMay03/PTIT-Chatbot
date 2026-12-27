import { afterEach, describe, expect, it, vi } from "vitest";
import { goBack, navigate, parseRoute, paths } from "./nav";

describe("định tuyến tab Cấu hình", () => {
  afterEach(() => {
    window.history.replaceState(null, "", "/admin");
  });

  it("mỗi tab một đường dẫn, đường dẫn lạ về tab Chatbot", () => {
    expect(parseRoute("/admin/config")).toEqual({ page: "config", tab: "experiment" });
    expect(parseRoute("/admin/config/")).toEqual({ page: "config", tab: "experiment" });
    expect(parseRoute("/admin/config/models")).toEqual({ page: "config", tab: "models" });
    expect(parseRoute("/admin/config/tuning")).toEqual({ page: "config", tab: "tuning" });
    expect(parseRoute("/admin/config/test")).toEqual({ page: "config", tab: "test" });
    expect(paths.configTab("test")).toBe("/admin/config/test");
    expect(parseRoute("/admin/config/khong-co")).toEqual({ page: "config", tab: "experiment" });
  });

  it("back từ nhóm về danh sách card, không về Phản hồi", async () => {
    navigate(paths.feedback);
    navigate(paths.documents);
    navigate(paths.group("g1"), { view: "knowledge-group" });
    expect(parseRoute(window.location.pathname, window.location.search)).toEqual({
      page: "documents",
      groupId: "g1",
    });

    goBack(paths.documents);

    await vi.waitFor(() =>
      expect(parseRoute(window.location.pathname, window.location.search)).toEqual({
        page: "documents",
        groupId: null,
      })
    );
  });

  it("mở nhóm tri thức rồi back về danh sách card", () => {
    expect(parseRoute("/admin")).toEqual({ page: "documents", groupId: null });
    expect(parseRoute("/admin/")).toEqual({ page: "documents", groupId: null });
    expect(parseRoute(paths.group("hoc-vu"))).toEqual({ page: "documents", groupId: "hoc-vu" });
    expect(parseRoute(paths.group("a/b"))).toEqual({ page: "documents", groupId: "a/b" });
  });

  it("paths.configTab dựng lại đúng đường dẫn đã parse", () => {
    expect(paths.configTab("experiment")).toBe("/admin/config");
    expect(paths.configTab("models")).toBe("/admin/config/models");
    expect(parseRoute(paths.configTab("models"))).toEqual({ page: "config", tab: "models" });
    expect(paths.configTab("tuning")).toBe("/admin/config/tuning");
    expect(parseRoute(paths.configTab("tuning"))).toEqual({ page: "config", tab: "tuning" });
  });

  it("form tải lên nhận nhóm chọn sẵn qua ?group=", () => {
    expect(parseRoute("/admin/documents/new")).toEqual({ page: "upload", group: null });
    expect(parseRoute(paths.uploadToGroup("học vụ"))).toEqual({ page: "upload", group: "học vụ" });
    expect(parseRoute("/admin/documents/new?group=")).toEqual({ page: "upload", group: "" });
  });
});
