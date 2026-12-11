import { useEffect, useState, type ReactNode } from "react";
import { FileText, LogOut, Menu, MessageSquareWarning, SlidersHorizontal } from "lucide-react";
import { cn } from "@/lib/utils";
import { Badge } from "@/components/ui/badge";
import { Separator } from "@/components/ui/separator";
import { Sheet, SheetContent, SheetTitle } from "@/components/ui/sheet";
import { adminFeedback as adminFeedbackApi, documents as documentsApi } from "@/api/admin";
import { onDocumentsChanged } from "@/apps/admin/lib/events";
import { navigate, paths, type Route } from "@/apps/admin/lib/nav";

const NAV = [
  { page: "documents", path: paths.documents, label: "Tài liệu tri thức", icon: FileText },
  { page: "feedback", path: paths.feedback, label: "Phản hồi", icon: MessageSquareWarning },
  { page: "config", path: paths.config, label: "Cấu hình", icon: SlidersHorizontal },
] as const;

const NAV_LABEL = "Điều hướng quản trị";

/** Breakpoint `md` của Tailwind: từ đây sidebar cố định thay cho Sheet. */
const MD_QUERY = "(min-width: 768px)";

function activeSection(route: Route): string {
  if (route.page === "feedback" || route.page === "config") return route.page;
  return "documents";
}

function Brand() {
  return (
    <div className="flex items-center gap-2">
      <span className="grid size-[26px] place-items-center rounded-[7px] bg-[var(--primary)] text-xs font-bold text-white">
        P
      </span>
      <div>
        <div className="text-[15px] font-semibold leading-[18px] tracking-[-0.01em]">Trợ lý PTIT</div>
        <div className="text-xs leading-4 text-[var(--muted-foreground)]">Quản trị</div>
      </div>
    </div>
  );
}

/** Nội dung sidebar, dùng chung cho sidebar cố định (từ `md`) và Sheet trên màn hẹp. */
function SidebarContent({
  current,
  docCount,
  feedbackCount,
  onNavigate,
  onLogout,
}: {
  current: string;
  docCount: number | null;
  feedbackCount: number | null;
  onNavigate?: () => void;
  onLogout: () => void;
}) {
  return (
    <>
      <div className="px-1.5 pb-4 pt-0.5">
        <Brand />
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
              onNavigate?.();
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
    </>
  );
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
  const [menuOpen, setMenuOpen] = useState(false);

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

  // Xóa cả nhóm ở /admin không đổi route.page nên phải tự tải lại số tài liệu.
  useEffect(
    () =>
      onDocumentsChanged(() => {
        if (typeof documentsApi?.list !== "function") return;
        documentsApi
          .list()
          .then((res) => setDocCount(res.documents.length))
          .catch(() => undefined);
      }),
    []
  );

  // Sheet chỉ dùng dưới `md`: màn hình rộng ra tới `md` thì đóng, không để lớp phủ đè sidebar cố định.
  useEffect(() => {
    if (!menuOpen || typeof window.matchMedia !== "function") return undefined;
    const media = window.matchMedia(MD_QUERY);
    const closeOnDesktop = () => {
      if (media.matches) setMenuOpen(false);
    };
    closeOnDesktop();
    media.addEventListener("change", closeOnDesktop);
    return () => media.removeEventListener("change", closeOnDesktop);
  }, [menuOpen]);

  const sidebar = { current, docCount, feedbackCount, onLogout };

  return (
    <div className="flex h-dvh w-full flex-col bg-[var(--background)] text-[var(--foreground)] md:flex-row">
      {/* Dưới `md`: sidebar ẩn, thanh trên cùng mở cùng nội dung trong Sheet trượt từ trái. */}
      <header className="flex h-14 shrink-0 items-center gap-2 border-b border-[var(--ui-border)] bg-[var(--secondary)] px-2 md:hidden">
        <button
          className="grid size-10 shrink-0 place-items-center rounded-[var(--v2-radius)] text-[var(--foreground)] hover:bg-black/5"
          type="button"
          aria-label="Mở điều hướng"
          aria-expanded={menuOpen}
          onClick={() => setMenuOpen(true)}
        >
          <Menu className="size-5" aria-hidden="true" />
        </button>
        <Brand />
      </header>
      <Sheet open={menuOpen} onOpenChange={setMenuOpen}>
        <SheetContent
          side="left"
          aria-describedby={undefined}
          className="w-[264px] gap-0 border-r border-[var(--ui-border)] bg-[var(--secondary)] p-0"
        >
          <SheetTitle className="sr-only">{NAV_LABEL}</SheetTitle>
          <nav aria-label={NAV_LABEL} className="flex h-full flex-col gap-1 px-3 py-3.5">
            <SidebarContent {...sidebar} onNavigate={() => setMenuOpen(false)} />
          </nav>
        </SheetContent>
      </Sheet>

      <nav
        aria-label={NAV_LABEL}
        className="hidden w-[232px] flex-none flex-col gap-1 border-r border-[var(--ui-border)] bg-[var(--secondary)] px-3 py-3.5 md:flex"
      >
        <SidebarContent {...sidebar} />
      </nav>
      <main className="flex min-h-0 min-w-0 flex-1 flex-col gap-5 overflow-y-auto px-4 py-5 md:px-10 md:py-7">
        {children}
      </main>
    </div>
  );
}
