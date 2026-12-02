import { useMemo } from "react";
import { cn } from "@/lib/utils";
import type { Source } from "@/api/types";
import { knownClauseNumbers, parseClauses } from "@/apps/chat/lib/sources";

export function ClauseExcerptBox({
  text,
  source,
  inBox = true,
}: {
  text: string;
  source: Source;
  inBox?: boolean;
}) {
  const clauses = useMemo(() => parseClauses(text), [text]);
  const highlighted = useMemo(() => knownClauseNumbers(source), [source]);

  if (!clauses.length) return null;

  return (
    <div
      className={cn(
        "flex flex-col gap-1.5",
        inBox && "rounded-[var(--v2-radius)] bg-[var(--muted)] p-3"
      )}
    >
      {clauses.map((clause, idx) => {
        const shouldMark = Boolean(clause.num && highlighted.has(clause.num.toLowerCase()));
        return (
          <div
            key={`${clause.num ?? "p"}-${idx}`}
            className={cn(
              "flex gap-2 text-sm leading-[22px] text-[var(--foreground)]",
              !inBox && "gap-2.5 text-[15px] leading-[25px]"
            )}
          >
            {clause.num ? (
              <b className="min-w-[18px] font-medium text-[var(--subtle-foreground)]">{clause.num}.</b>
            ) : null}
            <span className="flex-1">
              {shouldMark ? (
                <mark className="rounded-[3px] bg-[var(--mark)] px-0.5 text-inherit">{clause.text}</mark>
              ) : (
                clause.text
              )}
            </span>
          </div>
        );
      })}
    </div>
  );
}
