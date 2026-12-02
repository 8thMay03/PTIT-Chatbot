import { useEffect, useMemo, useState } from "react";
import { ChevronDown, ChevronUp, ExternalLink, MessageSquareWarning, Upload } from "lucide-react";
import { motion } from "motion/react";
import { cn } from "@/lib/utils";
import { EmptyState, ErrorAlert, useMotionPresets } from "@/components/common";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardFooter } from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
import { Tabs, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { adminFeedback } from "@/api/admin";
import { errorMessage } from "@/api/errors";
import type { FeedbackListItem } from "@/api/types";
import { renderMarkdownHtml } from "@/lib/markdown";
import { majorName } from "@/lib/majors";
import { navigate, paths } from "@/apps/admin/lib/nav";

type Tab = "not_helpful" | "no_context";

function when(value: string): string {
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return "";
  const today = new Date();
  const yesterday = new Date(today);
  yesterday.setDate(today.getDate() - 1);
  const same = (a: Date, b: Date) => a.toDateString() === b.toDateString();
  const time = date.toLocaleTimeString("vi-VN", { hour: "2-digit", minute: "2-digit", hour12: false });
  if (same(date, today)) return `Hôm nay ${time}`;
  if (same(date, yesterday)) return "Hôm qua";
  return date.toLocaleDateString("vi-VN", { day: "2-digit", month: "2-digit", year: "numeric" });
}

/** A7: xem câu trả lời bị đánh giá không hữu ích và câu hỏi hệ thống không trả lời được (CN09). */
export function FeedbackPage() {
  const presets = useMotionPresets();
  const [tab, setTab] = useState<Tab>("not_helpful");
  const [items, setItems] = useState<FeedbackListItem[] | null>(null);
  const [counts, setCounts] = useState<{ not_helpful: number | null; no_context: number | null }>({
    not_helpful: null,
    no_context: null,
  });
  const [selected, setSelected] = useState<string | null>(null);
  const [expanded, setExpanded] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    const controller = new AbortController();
    setItems(null);
    setSelected(null);
    setExpanded(false);
    setError("");
    const activeParams = tab === "not_helpful" ? { rating: "not_helpful" as const } : { answer_status: "no_context" as const };
    const otherTab: Tab = tab === "not_helpful" ? "no_context" : "not_helpful";
    const otherParams = otherTab === "not_helpful" ? { rating: "not_helpful" as const } : { answer_status: "no_context" as const };

    adminFeedback
      .list(activeParams, controller.signal)
      .then((data) => {
        setItems(data.items);
        setSelected(data.items[0]?.message_id ?? null);
        setCounts((prev) => ({ ...prev, [tab]: data.total ?? data.items.length }));
      })
      .catch((err) => !controller.signal.aborted && setError(errorMessage(err)));

    adminFeedback
      .list(otherParams, controller.signal)
      .then((data) => {
        setCounts((prev) => ({ ...prev, [otherTab]: data.total ?? data.items.length }));
      })
      .catch(() => undefined);

    return () => controller.abort();
  }, [tab]);

  const current = items?.find((item) => item.message_id === selected) ?? null;
  const answerHtml = useMemo(() => (current ? renderMarkdownHtml(current.answer, current.sources) : ""), [current]);
  const sourceDoc = current?.sources.find((s) => s.document_id)?.document_id;
  const isLongAnswer = (current?.answer.length ?? 0) > 420;

  return (
    <motion.div {...presets.fade} className="space-y-5">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1 className="text-[22px] font-semibold tracking-[-0.02em] text-foreground">Phản hồi của sinh viên</h1>
          <p className="mt-1 text-sm text-muted-foreground">
            Rà soát câu trả lời chưa tốt và các câu hỏi hệ thống chưa tìm được tài liệu phù hợp
          </p>
        </div>
        <Tabs value={tab} onValueChange={(next) => setTab(next as Tab)}>
          <TabsList>
            <TabsTrigger value="not_helpful">
              Không hữu ích{counts.not_helpful !== null ? ` (${counts.not_helpful})` : ""}
            </TabsTrigger>
            <TabsTrigger value="no_context">
              Không trả lời được{counts.no_context !== null ? ` (${counts.no_context})` : ""}
            </TabsTrigger>
          </TabsList>
        </Tabs>
      </div>

      {error ? <ErrorAlert message={error} /> : null}

      <div className="grid grid-cols-1 gap-5 lg:grid-cols-[380px_minmax(0,1fr)] lg:items-start">
        <Card className="overflow-hidden py-2">
          <CardContent className="max-h-[calc(100vh-220px)] space-y-1 overflow-y-auto px-2">
            {items === null && !error ? (
              <div className="space-y-2 p-2">
                <Skeleton className="h-16 w-full rounded-lg" />
                <Skeleton className="h-16 w-full rounded-lg" />
                <Skeleton className="h-16 w-full rounded-lg" />
              </div>
            ) : null}
            {items?.length === 0 ? (
              <EmptyState
                icon={<MessageSquareWarning className="size-5" aria-hidden="true" />}
                title="Chưa có phản hồi"
                description="Danh sách hiện trống trong mục này."
                className="border-0 py-8"
              />
            ) : null}
            {items?.map((item) => {
              const active = item.message_id === selected;
              return (
                <button
                  key={item.message_id}
                  type="button"
                  onClick={() => {
                    setSelected(item.message_id);
                    setExpanded(false);
                  }}
                  className={cn(
                    "fb-row flex w-full flex-col gap-2 rounded-lg p-3 text-left transition-colors outline-none focus-visible:ring-2 focus-visible:ring-ring",
                    active ? "bg-accent text-accent-foreground" : "hover:bg-muted/55"
                  )}
                >
                  <div className="flex items-start justify-between gap-2">
                    <span className="line-clamp-2 text-[13.5px] font-medium leading-snug text-foreground">
                      {item.question || "(Không có câu hỏi)"}
                    </span>
                    <span className="shrink-0 text-[11.5px] text-muted-foreground">{when(item.created_at)}</span>
                  </div>
                  {(item.cohort || item.comment) ? (
                    <div className="flex flex-wrap items-center gap-1.5">
                      {item.cohort ? (
                        <Badge variant="secondary" className="h-5 px-2 text-[11px] font-normal">
                          {item.cohort}
                        </Badge>
                      ) : null}
                      {item.comment ? (
                        <Badge className="h-5 border-0 bg-primary/10 px-2 text-[11px] font-normal text-primary hover:bg-primary/10">
                          Có góp ý
                        </Badge>
                      ) : null}
                    </div>
                  ) : null}
                </button>
              );
            })}
          </CardContent>
        </Card>

        {current ? (
          <motion.div key={current.message_id} {...presets.panelIn}>
            <Card className="fb-detail py-5">
              <CardContent className="space-y-4">
                <div className="text-xs text-muted-foreground">
                  Câu hỏi
                  {current.cohort || current.major
                    ? ` · sinh viên ${[current.cohort ? `khóa ${current.cohort}` : "", current.major ? `ngành ${majorName(current.major)}` : ""].filter(Boolean).join(", ")}`
                    : ""}{" "}
                  · {when(current.created_at)}
                </div>
                <h2 className="text-base font-medium leading-snug text-foreground">{current.question}</h2>

                {current.comment ? (
                  <div className="space-y-1 rounded-xl border border-sky-200 bg-sky-50/80 px-4 py-3 text-sm text-sky-950">
                    <div className="text-xs font-medium text-sky-900">Góp ý của sinh viên</div>
                    <div className="leading-relaxed">“{current.comment}”</div>
                  </div>
                ) : null}

                <div className="space-y-2 rounded-xl border bg-muted/20 p-4">
                  <div className="text-xs font-medium text-muted-foreground">Câu trả lời của hệ thống</div>
                  <div
                    className={cn(
                      "prose text-[13.5px] leading-relaxed text-foreground",
                      isLongAnswer && !expanded && "max-h-52 overflow-hidden"
                    )}
                    dangerouslySetInnerHTML={{ __html: answerHtml }}
                  />
                  {isLongAnswer ? (
                    <Button
                      type="button"
                      variant="ghost"
                      size="sm"
                      className="h-7 px-2 text-xs text-primary"
                      onClick={() => setExpanded((prev) => !prev)}
                    >
                      {expanded ? (
                        <>
                          <ChevronUp className="size-3.5" aria-hidden="true" />
                          Thu gọn
                        </>
                      ) : (
                        <>
                          <ChevronDown className="size-3.5" aria-hidden="true" />
                          Xem đầy đủ
                        </>
                      )}
                    </Button>
                  ) : null}
                </div>

                {current.sources.length ? (
                  <div className="space-y-1.5">
                    <div className="text-xs text-muted-foreground">Nguồn đã dùng</div>
                    <div className="flex flex-wrap gap-1.5">
                      {current.sources.map((source) => (
                        <Badge key={`${source.citation_id}-${source.chunk_id}`} variant="secondary" className="font-normal">
                          {[source.document_title || source.source_name, source.locator || source.section_path].filter(Boolean).join(" · ")}
                        </Badge>
                      ))}
                    </div>
                  </div>
                ) : null}
              </CardContent>
              <CardFooter className="flex flex-wrap items-center justify-between gap-2 border-t pt-4">
                {sourceDoc ? (
                  <Button variant="outline" size="sm" type="button" onClick={() => navigate(paths.document(sourceDoc))}>
                    <ExternalLink className="size-3.5" aria-hidden="true" />
                    Mở tài liệu nguồn
                  </Button>
                ) : (
                  <span />
                )}
                <Button size="sm" type="button" onClick={() => navigate(paths.upload)}>
                  <Upload className="size-3.5" aria-hidden="true" />
                  Tải lên tài liệu bổ sung
                </Button>
              </CardFooter>
            </Card>
          </motion.div>
        ) : items !== null && items.length > 0 ? (
          <Card className="py-12">
            <CardContent className="text-center text-sm text-muted-foreground">
              Chọn một phản hồi bên trái để xem chi tiết.
            </CardContent>
          </Card>
        ) : null}
      </div>
    </motion.div>
  );
}
