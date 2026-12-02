import { describe, expect, it } from "vitest";
import { parseRoute, paths } from "./nav";

describe("định tuyến tab Cấu hình", () => {
  it("mỗi tab một đường dẫn, đường dẫn lạ về tab Thực nghiệm", () => {
    expect(parseRoute("/admin/config")).toEqual({ page: "config", tab: "experiment" });
    expect(parseRoute("/admin/config/")).toEqual({ page: "config", tab: "experiment" });
    expect(parseRoute("/admin/config/models")).toEqual({ page: "config", tab: "models" });
    expect(parseRoute("/admin/config/khong-co")).toEqual({ page: "config", tab: "experiment" });
  });

  it("paths.configTab dựng lại đúng đường dẫn đã parse", () => {
    expect(paths.configTab("experiment")).toBe("/admin/config");
    expect(paths.configTab("models")).toBe("/admin/config/models");
    expect(parseRoute(paths.configTab("models"))).toEqual({ page: "config", tab: "models" });
  });
});
