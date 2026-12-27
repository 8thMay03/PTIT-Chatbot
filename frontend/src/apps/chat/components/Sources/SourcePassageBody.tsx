import { motion } from "motion/react";
import { ErrorAlert, useMotionPresets } from "@/components/common";
import { Skeleton } from "@/components/ui/skeleton";
import type { Source, SourceDetail } from "@/api/types";
import { splitSectionHeading } from "@/apps/chat/lib/sources";
import { ClauseExcerptBox } from "./ClauseExcerptBox";
import { ReplacedBanner } from "./ReplacedBanner";
import { SourceBadges } from "./SourceBadges";

/** M6 & dialog chi tiết Điều: hiển thị Chương + Điều + các Khoản sạch + nút mở tệp gốc. */
export function SourcePassageBody({
  source,
  detail,
  error,
}: {
  source: Source;
  detail: SourceDetail | null;
  error: string;
}) {
  const presets = useMotionPresets();
  const { chapter, heading } = splitSectionHeading(detail?.section_path ?? source.section_path, source.article);

  return (
    <div className="flex flex-col gap-4">
      <ReplacedBanner detail={detail} />
      <SourceBadges source={source} detail={detail} />

      {error ? <ErrorAlert message={error} guidance="Bạn có thể thử tải lại hoặc mở tệp gốc." /> : null}

      {detail ? (
        <motion.div {...presets.fade} className="flex min-w-0 flex-col gap-3">
          {chapter ? (
            <div className="text-[11px] font-semibold uppercase leading-4 tracking-[0.06em] text-[var(--subtle-foreground)]">
              {chapter}
            </div>
          ) : null}
          {heading ? (
            <h2 className="text-[18px] font-semibold leading-6 tracking-[-0.015em] text-[var(--foreground)]">
              {heading}
            </h2>
          ) : null}
          <ClauseExcerptBox
            text={detail.content}
            source={source}
            inBox={false}
            displayedHeaders={[heading, detail.section_path, source.section_path, source.article]}
          />
        </motion.div>
      ) : !error ? (
        <div className="space-y-2.5 pt-2" aria-hidden="true">
          <Skeleton className="h-4 w-48" />
          <Skeleton className="h-4 w-full" />
          <Skeleton className="h-4 w-5/6" />
          <Skeleton className="h-4 w-4/5" />
        </div>
      ) : null}
    </div>
  );
}
