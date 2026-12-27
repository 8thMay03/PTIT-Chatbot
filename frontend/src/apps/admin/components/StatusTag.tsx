import { StatusBadge } from "@/components/common";
import type { DocumentStatus } from "@/api/types";

export function StatusTag({ status }: { status: DocumentStatus }) {
  return <StatusBadge status={status} />;
}
