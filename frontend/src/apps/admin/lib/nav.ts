import { useEffect, useState } from "react";

// Điều hướng trong /admin bằng History API (một bundle, không thêm thư viện router).
export type Route =
  | { page: "documents"; groupId: string | null }
  // `group`: nhóm được chọn sẵn khi mở form tải lên từ trong một nhóm.
  | { page: "upload"; group: string | null }
  | { page: "document"; id: string }
  | { page: "review"; id: string; replaces: string | null }
  | { page: "feedback" }
  | { page: "config"; tab: ConfigTab };

/** Tab của màn Cấu hình; mỗi tab một đường dẫn `/admin/config/<tab>` (trừ tab mặc định). */
export const CONFIG_TABS = [
  { tab: "experiment", segment: "", label: "Chatbot" },
  { tab: "models", segment: "models", label: "Mô hình" },
  { tab: "tuning", segment: "tuning", label: "Tham số" },
] as const;

export type ConfigTab = (typeof CONFIG_TABS)[number]["tab"];

export function parseRoute(pathname: string, search = ""): Route {
  // Chấp nhận cả URL đầy đủ (có `?query`) để gọi thẳng trong test và từ chỗ dựng đường dẫn.
  const [pathOnly, query = search] = pathname.split("?");
  const parts = pathOnly.replace(/^\/admin\/?/, "").split("/").filter(Boolean).map(decodeURIComponent);
  if (parts[0] === "documents" && parts[1] === "new")
    return { page: "upload", group: new URLSearchParams(query).get("group") };
  if (parts[0] === "documents" && parts[1] && parts[2] === "review") {
    return { page: "review", id: parts[1], replaces: new URLSearchParams(search).get("replaces") };
  }
  if (parts[0] === "documents" && parts[1]) return { page: "document", id: parts[1] };
  if (parts[0] === "groups" && parts[1]) return { page: "documents", groupId: parts[1] };
  if (parts[0] === "feedback") return { page: "feedback" };
  if (parts[0] === "config") {
    const match = CONFIG_TABS.find(({ segment }) => segment === (parts[1] ?? ""));
    return { page: "config", tab: match?.tab ?? "experiment" };
  }
  return { page: "documents", groupId: null };
}

export function navigate(path: string, state: unknown = null): void {
  window.history.pushState(state, "", path);
  window.dispatchEvent(new PopStateEvent("popstate"));
}

/** Quay lại mục lịch sử vừa đẩy khi mở một nhóm; không có thì về đường dẫn dự phòng. */
export function goBack(fallback: string): void {
  const state = window.history.state as { view?: string } | null;
  if (state?.view === "knowledge-group") {
    window.history.back();
    return;
  }
  navigate(fallback);
}

export function useRoute(): Route {
  const [route, setRoute] = useState(() => parseRoute(window.location.pathname, window.location.search));
  useEffect(() => {
    const update = () => setRoute(parseRoute(window.location.pathname, window.location.search));
    window.addEventListener("popstate", update);
    return () => window.removeEventListener("popstate", update);
  }, []);
  return route;
}

export const paths = {
  documents: "/admin",
  group: (id: string) => `/admin/groups/${encodeURIComponent(id)}`,
  upload: "/admin/documents/new",
  /** Mở form tải lên với nhóm tri thức được chọn sẵn. */
  uploadToGroup: (id: string) => `/admin/documents/new?group=${encodeURIComponent(id)}`,
  document: (id: string) => `/admin/documents/${encodeURIComponent(id)}`,
  review: (id: string, replaces?: string) =>
    `/admin/documents/${encodeURIComponent(id)}/review${replaces ? `?replaces=${encodeURIComponent(replaces)}` : ""}`,
  feedback: "/admin/feedback",
  config: "/admin/config",
  configTab: (tab: ConfigTab) => {
    const segment = CONFIG_TABS.find((item) => item.tab === tab)?.segment;
    return segment ? `/admin/config/${segment}` : "/admin/config";
  },
};
