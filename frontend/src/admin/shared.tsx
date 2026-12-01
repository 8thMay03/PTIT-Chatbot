import { useEffect, useState, type ReactNode } from "react";
import { FileText, LogOut, MessageSquareWarning, SlidersHorizontal } from "lucide-react";
import { cn } from "cn";
import { StatusBadge } from "@/components/app";
import { Badge } from "@/components/ui/badge";
import { Separator } from "@/components/ui/separator";
import { adminFeedback as adminFeedbackApi, documents as documentsApi, groups as groupsApi } from "../api/adminApi";
import type { AudienceItem, DocumentStatus, KnowledgeGroup } from "../api/types";
import { majorName } from "./majors";
import { navigate, paths, type Route } from "./nav";

export const STATUS_LABEL: Record<DocumentStatus, { label: string; tone: string }> = {
  processing: { label: "Đang xử lý", tone: "t-lil" },
  needs_review: { label: "Chờ kiểm tra", tone: "t-warn" },
  active: { label: "Đang hiệu lực", tone: "t-ok" },
  superseded: { label: "Đã bị thay thế", tone: "t-gray" },
  deleted: { label: "Đã xóa", tone: "t-red" },
};

export function StatusTag({ status }: { status: DocumentStatus }) {
  return <StatusBadge status={status} />;
}

export function formatDay(value: string | null | undefined): string {
  if (!value) return "—";
  const match = /^(\d{4})-(\d{2})-(\d{2})/.exec(value);
  return match ? `${match[3]}/${match[2]}/${match[1]}` : value;
}

/** Khóa liên tiếp gộp thành dải: D22, D23, D24 → "D22–D24". */
function cohortRange(cohorts: string[]): string {
  const parsed = cohorts.map((c) => ({ c, n: Number(/^D(\d+)$/.exec(c)?.[1]) }));
  if (parsed.length > 2 && parsed.every((p) => Number.isFinite(p.n))) {
    const sorted = [...parsed].sort((a, b) => a.n - b.n);
    if (sorted.every((p, i) => i === 0 || p.n === sorted[i - 1].n + 1)) return `${sorted[0].c}–${sorted[sorted.length - 1].c}`;
  }
  return cohorts.join(", ");
}

/** Đối tượng áp dụng (bảng audiences): rỗng là áp dụng cho tất cả. */
export function audienceText(items: AudienceItem[], withMajors = false): string {
  const docLevel = items.filter((item) => !item.chunk_id);
  const cohorts = [...new Set(docLevel.map((a) => a.cohort).filter((c): c is string => !!c))].sort();
  const majors = [...new Set(docLevel.map((a) => a.major).filter((m): m is string => !!m))].sort();
  const cohortPart = cohorts.length ? cohortRange(cohorts) : "Tất cả";
  if (!withMajors) return cohortPart;
  return `${cohortPart} · ${majors.length ? majors.map(majorName).join(", ") : "tất cả ngành"}`;
}

export function useGroups(): KnowledgeGroup[] {
  const [items, setItems] = useState<KnowledgeGroup[]>([]);
  useEffect(() => {
    const controller = new AbortController();
    groupsApi
      .list(controller.signal)
      .then(setItems)
      .catch(() => undefined);
    return () => controller.abort();
  }, []);
  return items;
}

const NAV = [
  { page: "documents", path: paths.documents, label: "Tài liệu tri thức", icon: FileText },
  { page: "feedback", path: paths.feedback, label: "Phản hồi", icon: MessageSquareWarning },
  { page: "config", path: paths.config, label: "Cấu hình thực nghiệm", icon: SlidersHorizontal },
] as const;

function activeSection(route: Route): string {
  if (route.page === "feedback" || route.page === "config") return route.page;
  return "documents";
}

export function AdminLayout({
  route,
  onLogout,
  children,
}: {
  route: Route;
  onLogout: () => void;
  children: ReactNode;
}) {
  const current = activeSection(route);
  const [docCount, setDocCount] = useState<number | null>(null);
  const [feedbackCount, setFeedbackCount] = useState<number | null>(null);

  useEffect(() => {
    const controller = new AbortController();
    if (typeof documentsApi?.list === "function") {
      documentsApi
        .list(controller.signal)
        .then((res) => setDocCount(res.documents.length))
        .catch(() => undefined);
    }
    if (typeof adminFeedbackApi?.list === "function") {
      Promise.all([
        adminFeedbackApi.list({ rating: "not_helpful" }, controller.signal),
        adminFeedbackApi.list({ answer_status: "no_context" }, controller.signal),
      ])
        .then(([a, b]) => setFeedbackCount(a.total + b.total))
        .catch(() => undefined);
    }
    return () => controller.abort();
  }, [route.page]);

  return (
    <div className="flex h-dvh w-full bg-[var(--background)] text-[var(--foreground)]">
      <nav
        aria-label="Điều hướng quản trị"
        className="flex w-[232px] flex-none flex-col gap-1 border-r border-[var(--ui-border)] bg-[var(--secondary)] px-3 py-3.5"
      >
        <div className="flex items-center gap-2 px-1.5 pb-4 pt-0.5">
          <span className="grid size-[26px] place-items-center rounded-[7px] bg-[var(--primary)] text-xs font-bold text-white">
            P
          </span>
          <div>
            <div className="text-[15px] font-semibold leading-[18px] tracking-[-0.01em]">Trợ lý PTIT</div>
            <div className="text-xs leading-4 text-[var(--muted-foreground)]">Quản trị</div>
          </div>
        </div>

        {NAV.map(({ page, path, label, icon: Icon }) => {
          const isActive = current === page;
          return (
            <a
              key={page}
              href={path}
              aria-current={isActive ? "page" : undefined}
              onClick={(event) => {
                event.preventDefault();
                navigate(path);
              }}
              className={cn(
                "flex h-[34px] items-center gap-2.5 rounded-[var(--v2-radius-sm)] px-2.5 text-sm font-medium transition-colors",
                isActive
                  ? "border border-[var(--ui-border)] bg-[var(--card)] text-[var(--foreground)] shadow-[var(--v2-shadow-xs)]"
                  : "text-[#3d3a36] hover:bg-black/5"
              )}
            >
              <Icon className="size-4 shrink-0" aria-hidden="true" />
              <span className="flex-1 truncate">{label}</span>
              {page === "documents" && docCount !== null ? (
                <span className="text-xs font-medium text-[var(--subtle-foreground)]">{docCount}</span>
              ) : null}
              {page === "feedback" && feedbackCount !== null && feedbackCount > 0 ? (
                <Badge className="h-5 rounded-full border-transparent bg-[var(--primary-soft)] px-1.5 text-[11px] font-semibold text-[var(--primary)]">
                  {feedbackCount}
                </Badge>
              ) : null}
            </a>
          );
        })}

        <div className="flex-1" />
        <Separator className="bg-[var(--ui-border)]" />
        <div className="flex items-center gap-2.5 px-1 pt-2.5">
          <span className="grid size-[30px] shrink-0 place-items-center rounded-full bg-[var(--ui-border)] text-xs font-semibold text-[var(--foreground)]">
            A
          </span>
          <div className="min-w-0 flex-1">
            <div className="truncate text-[13px] font-medium leading-[18px]">Quản trị viên</div>
            <div className="truncate text-xs leading-4 text-[var(--muted-foreground)]">Phiên quản trị</div>
          </div>
          <button
            className="grid size-8 shrink-0 place-items-center rounded-[var(--v2-radius)] text-[var(--muted-foreground)] transition-colors hover:bg-black/5 hover:text-[var(--foreground)]"
            type="button"
            aria-label="Đăng xuất"
            onClick={onLogout}
          >
            <LogOut className="size-4" aria-hidden="true" />
          </button>
        </div>
      </nav>
      <main className="flex min-w-0 flex-1 flex-col gap-5 overflow-y-auto px-10 py-7">{children}</main>
    </div>
  );
}

export function Crumb({ items }: { items: Array<{ label: string; path?: string }> }) {
  return (
    <nav className="flex items-center gap-1.5 text-xs leading-4 text-[var(--muted-foreground)]" aria-label="Đường dẫn">
      {items.map((item, index) => (
        <span key={item.label} className="inline-flex items-center gap-1.5">
          {index > 0 ? <span className="text-[var(--subtle-foreground)]">/</span> : null}
          {item.path ? (
            <a
              href={item.path}
              className="hover:text-[var(--foreground)] hover:underline"
              onClick={(event) => {
                event.preventDefault();
                navigate(item.path as string);
              }}
            >
              {item.label}
            </a>
          ) : (
            <span className="text-[var(--foreground)]">{item.label}</span>
          )}
        </span>
      ))}
    </nav>
  );
}
