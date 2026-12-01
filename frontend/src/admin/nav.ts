import { useEffect, useState } from "react";

// Điều hướng trong /admin bằng History API (một bundle, không thêm thư viện router).
export type Route =
  | { page: "documents" }
  | { page: "upload" }
  | { page: "document"; id: string }
  | { page: "review"; id: string; replaces: string | null }
  | { page: "feedback" }
  | { page: "config" };

export function parseRoute(pathname: string, search = ""): Route {
  const parts = pathname.replace(/^\/admin\/?/, "").split("/").filter(Boolean).map(decodeURIComponent);
  if (parts[0] === "documents" && parts[1] === "new") return { page: "upload" };
  if (parts[0] === "documents" && parts[1] && parts[2] === "review") {
    return { page: "review", id: parts[1], replaces: new URLSearchParams(search).get("replaces") };
  }
  if (parts[0] === "documents" && parts[1]) return { page: "document", id: parts[1] };
  if (parts[0] === "feedback") return { page: "feedback" };
  if (parts[0] === "config") return { page: "config" };
  return { page: "documents" };
}

export function navigate(path: string): void {
  window.history.pushState(null, "", path);
  window.dispatchEvent(new PopStateEvent("popstate"));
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
  upload: "/admin/documents/new",
  document: (id: string) => `/admin/documents/${encodeURIComponent(id)}`,
  review: (id: string, replaces?: string) =>
    `/admin/documents/${encodeURIComponent(id)}/review${replaces ? `?replaces=${encodeURIComponent(replaces)}` : ""}`,
  feedback: "/admin/feedback",
  config: "/admin/config",
};
