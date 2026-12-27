import { CircleNotch } from "@phosphor-icons/react";
import { Skeleton } from "@/components/ui/skeleton";

// S1b: trong ứng dụng vỏ, WebView chờ danh tính (CN01, auth_source = shell).
export function ShellLoading() {
  return (
    <div
      className="mx-auto flex min-h-dvh max-w-[440px] flex-col items-center justify-center gap-4 bg-[var(--background)] px-6 py-10 text-center text-[var(--foreground)]"
      role="status"
    >
      <div className="grid size-12 place-items-center rounded-[12px] bg-[var(--primary)] text-[18px] font-bold text-white shadow-[0_6px_16px_-6px_rgba(143,29,26,0.5)]">
        P
      </div>
      <div className="flex items-center gap-2 text-[15px] font-semibold">
        <CircleNotch className="size-4 animate-spin text-[var(--primary)]" aria-hidden="true" />
        Đang đăng nhập từ ứng dụng…
      </div>
      <div className="text-xs text-[var(--muted-foreground)]">Không cần nhập mã sinh viên và mật khẩu.</div>
      <div className="mt-4 grid w-full grid-cols-2 gap-2" aria-hidden="true">
        <Skeleton className="col-span-2 h-[104px] rounded-[16px]" />
        <Skeleton className="h-[104px] rounded-[16px]" />
        <Skeleton className="h-[104px] rounded-[16px]" />
      </div>
    </div>
  );
}
