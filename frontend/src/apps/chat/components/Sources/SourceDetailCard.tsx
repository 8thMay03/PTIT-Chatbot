import { ArrowSquareOut, CaretDown } from "@phosphor-icons/react";
import { motion } from "motion/react";
import { useMotionPresets } from "@/components/common";
import { Button } from "@/components/ui/button";
import { sources as sourcesApi } from "@/api/student";
import type { Source } from "@/api/types";
import { useSourceDetail } from "@/apps/chat/hooks/useSourceDetail";
import { sourceTitle } from "@/apps/chat/lib/format";
import { ClauseExcerptBox } from "./ClauseExcerptBox";
import { ReplacedBanner } from "./ReplacedBanner";
import { SourceBadges } from "./SourceBadges";

export function SourceDetailCard({
  source,
  active,
  onSelect,
  onOpenFull,
}: {
  source: Source;
  active: boolean;
  onSelect: () => void;
  onOpenFull?: (source: Source) => void;
}) {
  const { detail } = useSourceDetail(active ? source.chunk_id : null);
  const presets = useMotionPresets();
  const where = source.locator || source.section_path || detail?.section_path;

  if (!active) {
    return (
      <button
        type="button"
        onClick={onSelect}
        className="flex w-full items-center gap-2.5 rounded-[12px] border border-[var(--ui-border)] bg-[var(--card)] px-4 py-3.5 text-left transition-colors hover:bg-[var(--muted)]"
      >
        <span className="inline-flex h-[18px] min-w-[18px] shrink-0 items-center justify-center rounded-[5px] border border-[var(--ui-border)] bg-[var(--muted)] px-[5px] text-[11px] font-semibold text-[var(--muted-foreground)]">
          {source.citation_id}
        </span>
        <span className="min-w-0 flex-1">
          <span className="block truncate text-[13px] font-medium leading-[18px] text-[var(--foreground)]">
            {sourceTitle(source)}
          </span>
          {where ? (
            <span className="block truncate text-xs leading-4 text-[var(--muted-foreground)]">{where}</span>
          ) : null}
        </span>
        <CaretDown className="size-4 shrink-0 text-[var(--subtle-foreground)]" aria-hidden="true" />
      </button>
    );
  }

  return (
    <motion.article
      {...presets.riseSm}
      className="flex min-w-0 flex-col gap-3 rounded-[12px] border border-[#ecd3d1] bg-[var(--card)] p-4 shadow-[0_0_0_3px_var(--primary-soft)]"
    >
      <div className="flex items-start gap-2.5">
        <span className="mt-0.5 inline-flex h-[18px] min-w-[18px] shrink-0 items-center justify-center rounded-[5px] border border-[#ecd3d1] bg-[var(--primary-soft)] px-[5px] text-[11px] font-semibold text-[var(--primary)]">
          {source.citation_id}
        </span>
        <div className="min-w-0 flex-1">
          <div className="text-[15px] font-semibold leading-5 text-[var(--foreground)]">{sourceTitle(source)}</div>
          {where ? <div className="mt-0.5 text-[13px] leading-[18px] text-[var(--muted-foreground)]">{where}</div> : null}
        </div>
      </div>

      <SourceBadges source={source} detail={detail} />
      <ReplacedBanner detail={detail} />

      {source.excerpt ? (
        <ClauseExcerptBox
          text={source.excerpt}
          source={source}
          inBox
          collapsible
          displayedHeaders={[where, source.locator, source.section_path, detail?.section_path, source.article]}
        />
      ) : null}

      <div className="flex gap-2">
        {onOpenFull ? (
          <Button
            type="button"
            variant="outline"
            size="sm"
            className="h-8 flex-1 rounded-[var(--v2-radius)] border-[var(--input)] text-[13px]"
            onClick={() => onOpenFull(source)}
          >
            Xem cả Điều
          </Button>
        ) : null}
        {source.chunk_id ? (
          <a
            href={sourcesApi.fileUrl(source.chunk_id)}
            target="_blank"
            rel="noopener noreferrer"
            className="inline-flex h-8 flex-1 items-center justify-center gap-1.5 rounded-[var(--v2-radius)] px-3 text-[13px] font-medium text-[var(--foreground)] hover:bg-[var(--muted)]"
          >
            <ArrowSquareOut className="size-3.5" aria-hidden="true" />
            Tệp gốc
          </a>
        ) : null}
      </div>
    </motion.article>
  );
}
