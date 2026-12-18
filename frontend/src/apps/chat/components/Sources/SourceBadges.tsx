import { Check } from "@phosphor-icons/react";
import { Badge } from "@/components/ui/badge";
import type { Source, SourceDetail } from "@/api/types";
import { formatDay } from "@/apps/chat/lib/format";

export function SourceBadges({
  source,
  detail,
}: {
  source: Source;
  detail: SourceDetail | null;
}) {
  const official = detail?.is_official ?? source.is_official;
  const issued = detail?.issued_date ?? source.issued_date;
  const expiry = detail?.expiry_date;
  const orgSource = detail?.source;
  if (!official && !issued && !expiry && !orgSource) return null;

  return (
    <div className="flex flex-wrap gap-1.5">
      {official ? (
        <Badge
          variant="outline"
          className="h-[22px] gap-1 border-transparent bg-[var(--ui-success-soft)] px-2 text-xs font-medium text-[var(--ui-success)]"
        >
          <Check className="size-3" weight="bold" aria-hidden="true" />
          Văn bản chính thức
        </Badge>
      ) : null}
      {issued ? (
        <Badge
          variant="outline"
          className="h-[22px] border-[var(--ui-border)] bg-transparent px-2 text-xs font-normal text-[var(--muted-foreground)]"
        >
          Ban hành {formatDay(issued)}
        </Badge>
      ) : null}
      {expiry ? (
        <Badge
          variant="outline"
          className="h-[22px] border-[var(--ui-border)] bg-transparent px-2 text-xs font-normal text-[var(--muted-foreground)]"
        >
          Hết hạn {formatDay(expiry)}
        </Badge>
      ) : null}
      {orgSource ? (
        <Badge
          variant="outline"
          className="h-[22px] border-[var(--ui-border)] bg-transparent px-2 text-xs font-normal text-[var(--muted-foreground)]"
        >
          {orgSource}
        </Badge>
      ) : null}
    </div>
  );
}
