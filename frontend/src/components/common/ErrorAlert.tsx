import type { ReactNode } from "react";
import { AlertCircle } from "lucide-react";
import { cn } from "@/lib/utils";

interface ErrorAlertProps {
  message: string;
  guidance?: string;
  action?: ReactNode;
  className?: string;
}

/** Hiện thông điệp lỗi từ BE nguyên văn kèm hướng dẫn chung (không đoán nguyên nhân). */
export function ErrorAlert({ message, guidance = "Vui lòng thử lại sau khi khắc phục.", action, className }: ErrorAlertProps) {
  return (
    <div
      role="alert"
      className={cn(
        "flex items-start gap-3 rounded-xl border border-[#f5cdc8] bg-[var(--destructive-soft)] px-3.5 py-3 text-[13px] leading-relaxed text-[#7a1a12]",
        className
      )}
    >
      <AlertCircle className="mt-0.5 size-[18px] shrink-0" aria-hidden="true" />
      <div className="min-w-0 flex-1 space-y-1">
        <div>
          <span>{message}</span>
          {guidance ? <span className="ml-1">{guidance}</span> : null}
        </div>
        {action ? <div className="pt-1">{action}</div> : null}
      </div>
    </div>
  );
}
