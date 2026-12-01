import { useCallback, useEffect, useRef, useState, type FormEvent } from "react";
import { SquarePen } from "lucide-react";
import { LayoutGroup, motion } from "motion/react";
import { Drawer } from "vaul";
import { ErrorAlert, useMotionPresets } from "@/components/app";
import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { Sheet, SheetContent, SheetTitle } from "@/components/ui/sheet";
import { Textarea } from "@/components/ui/textarea";
import { notify } from "@/lib/notify";
import { errorMessage, errorStatus } from "../api/http";
import { auth, conversations as convApi, feedback as feedbackApi, suggestions } from "../api/student";
import type { ConversationItem, Rating, Source, StudentProfile, SuggestedQuestion } from "../api/types";
import { AnswerCard } from "./AnswerCard";
import { cohortLine, firstName } from "./format";
import { Composer, HistoryButton, HistoryPanel } from "./Panels";
import { SourceView, SourcesAside, SourcesSheet } from "./Sources";
import { SuggestedBento } from "./SuggestedBento";
import { useChat, type Turn } from "./useChat";

const DESKTOP_QUERY = "(min-width: 1024px)";

function useDesktop(embed: boolean): boolean {
  const get = () => !embed && window.matchMedia?.(DESKTOP_QUERY).matches === true;
  const [desktop, setDesktop] = useState(get);
  useEffect(() => {
    if (embed || !window.matchMedia) return undefined;
    const media = window.matchMedia(DESKTOP_QUERY);
    const update = () => setDesktop(media.matches);
    media.addEventListener("change", update);
    return () => media.removeEventListener("change", update);
  }, [embed]);
  return desktop;
}

interface Props {
  user: StudentProfile;
  embed: boolean;
  onSignedOut: () => void;
}

type FeedbackDraft = { turnKey: string; messageId: string };

/** Chèn lại đúng hội thoại vừa xóa theo thứ tự thời gian (tránh khôi phục nhầm lần xóa khác). */
function restoreConversation(
  list: ConversationItem[],
  item: ConversationItem,
  fallbackIndex: number
): ConversationItem[] {
  if (list.some((existing) => existing.id === item.id)) return list;
  const stamp = (entry: ConversationItem) => Date.parse(entry.updated_at || entry.created_at || "") || 0;
  const itemTime = stamp(item);
  const pos = list.findIndex((existing) => stamp(existing) < itemTime);
  const next = [...list];
  if (pos !== -1) {
    next.splice(pos, 0, item);
  } else if (list.every((existing) => stamp(existing) > itemTime)) {
    next.push(item);
  } else {
    next.splice(Math.min(Math.max(fallbackIndex, 0), next.length), 0, item);
  }
  return next;
}

export function ChatApp({ user, embed, onSignedOut }: Props) {
  const desktop = useDesktop(embed);
  const presets = useMotionPresets();
  const [history, setHistory] = useState<ConversationItem[]>([]);
  const [popular, setPopular] = useState<SuggestedQuestion[]>([]);
  const [offline, setOffline] = useState(typeof navigator !== "undefined" && navigator.onLine === false);
  const [drawer, setDrawer] = useState(false);
  const [sheetTurn, setSheetTurn] = useState<{ key: string; citation: number } | null>(null);
  const [asideTurn, setAsideTurn] = useState<{ key: string; citation: number } | null>(null);
  const [page, setPage] = useState<Source | null>(null);
  const [feedbackDraft, setFeedbackDraft] = useState<FeedbackDraft | null>(null);
  const threadEnd = useRef<HTMLDivElement>(null);
  const threadScrollRef = useRef<HTMLDivElement>(null);
  const pendingDeletesRef = useRef<Map<string, number>>(new Map());

  const refreshHistory = useCallback(() => {
    convApi
      .list()
      .then((data) => setHistory(data.conversations))
      .catch(() => undefined);
  }, []);

  const chat = useChat({
    onConversationStarted: refreshHistory,
    onUnauthorized: onSignedOut,
    onOffline: () => setOffline(true),
  });

  useEffect(() => {
    refreshHistory();
    suggestions
      .popular()
      .then(setPopular)
      .catch(() => undefined);
  }, [refreshHistory]);

  useEffect(() => {
    const on = () => setOffline(false);
    const off = () => setOffline(true);
    window.addEventListener("online", on);
    window.addEventListener("offline", off);
    return () => {
      window.removeEventListener("online", on);
      window.removeEventListener("offline", off);
    };
  }, []);

  useEffect(() => {
    const timers = pendingDeletesRef.current;
    return () => {
      for (const timer of timers.values()) window.clearTimeout(timer);
      timers.clear();
    };
  }, []);

  useEffect(() => {
    if (offline) {
      notify.error("Mất kết nối mạng", "Kiểm tra mạng rồi bấm Thử lại.", { id: "chat-offline" });
    } else {
      notify.dismiss("chat-offline");
    }
  }, [offline]);

  useEffect(() => {
    threadEnd.current?.scrollIntoView?.({ block: "end" });
  }, [chat.turns.length]);

  const startNew = () => {
    chat.reset();
    setDrawer(false);
    setAsideTurn(null);
    setPage(null);
  };

  const openConversation = (id: string) => {
    setDrawer(false);
    setAsideTurn(null);
    setPage(null);
    void chat.open(id);
  };

  const pickPopular = (item: SuggestedQuestion) => {
    void suggestions.countAsk(item.id).catch(() => undefined);
    chat.ask(item.question, { layoutId: presets.reduced ? undefined : `bento-${item.id}` });
  };

  const rename = async (id: string, title: string) => {
    try {
      await convApi.rename(id, title);
      if (id === chat.conversationId) chat.setTitle(title);
      refreshHistory();
    } catch (err) {
      notify.error(errorMessage(err, "Không đổi được tên hội thoại."));
    }
  };

  const remove = (id: string) => {
    const removedIndex = history.findIndex((item) => item.id === id);
    const removed = removedIndex >= 0 ? history[removedIndex] : undefined;
    const prevTimer = pendingDeletesRef.current.get(id);
    if (prevTimer !== undefined) window.clearTimeout(prevTimer);

    setHistory((all) => all.filter((item) => item.id !== id));
    if (id === chat.conversationId) startNew();

    const timer = window.setTimeout(() => {
      pendingDeletesRef.current.delete(id);
      void convApi
        .remove(id)
        .then(() => refreshHistory())
        .catch((err) => {
          if (removed) setHistory((all) => restoreConversation(all, removed, removedIndex));
          notify.error(errorMessage(err, "Không xóa được hội thoại."));
        });
    }, 4500);
    pendingDeletesRef.current.set(id, timer);

    notify.info("Đã xóa hội thoại", removed?.title || undefined, {
      duration: 4500,
      action: {
        label: "Hoàn tác",
        onClick: () => {
          const active = pendingDeletesRef.current.get(id);
          if (active !== undefined) {
            window.clearTimeout(active);
            pendingDeletesRef.current.delete(id);
            if (removed) setHistory((all) => restoreConversation(all, removed, removedIndex));
          }
        },
      },
    });
  };

  const logout = async () => {
    await auth.logout().catch(() => undefined);
    onSignedOut();
  };

  const rate = (turn: Turn, rating: Rating) => {
    if (!turn.messageId) return;
    if (rating === "not_helpful") {
      setFeedbackDraft({ turnKey: turn.key, messageId: turn.messageId });
      return;
    }
    feedbackApi
      .submit(turn.messageId, "helpful")
      .then(() => {
        chat.setRating(turn.key, "helpful");
        notify.success("Cảm ơn bạn đã đánh giá", "Phản hồi đã được gửi tới quản trị viên.");
      })
      .catch((err) => {
        if (errorStatus(err) === 401) onSignedOut();
        else notify.error(errorMessage(err, "Không gửi được đánh giá."));
      });
  };

  const openCitation = (turn: Turn, citation: number) => {
    if (desktop) setAsideTurn({ key: turn.key, citation });
    else setSheetTurn({ key: turn.key, citation });
  };

  const sheetSources = chat.turns.find((turn) => turn.key === sheetTurn?.key)?.sources ?? [];
  const asideSources = chat.turns.find((turn) => turn.key === asideTurn?.key)?.sources ?? [];
  const hasTurns = chat.turns.length > 0;

  const thread = (
    <div className="mx-auto flex w-full max-w-[680px] flex-col gap-5">
      {chat.turns.map((turn, index) => {
        const latest = index === chat.turns.length - 1;
        return (
          <div key={turn.key} className="flex flex-col gap-4">
            <motion.div
              layoutId={presets.reduced ? undefined : turn.layoutId}
              initial={turn.layoutId || presets.reduced ? undefined : presets.riseSm.initial}
              animate={presets.reduced ? undefined : presets.riseSm.animate}
              transition={turn.layoutId ? presets.spring : presets.riseSm.transition}
              className="max-w-[82%] self-end rounded-[18px] rounded-br-[6px] bg-[var(--muted)] px-4 py-2.5 text-[15px] leading-[22px] text-[var(--foreground)]"
            >
              {turn.question}
            </motion.div>
            <AnswerCard
              turn={turn}
              desktop={desktop}
              latest={latest}
              busy={chat.busy}
              activeCitationId={
                asideTurn?.key === turn.key ? asideTurn.citation : null
              }
              scrollContainerRef={latest ? threadScrollRef : undefined}
              onCite={(citation) => openCitation(turn, citation)}
              onOpenSource={(source) => setPage(source)}
              onRate={(rating) => rate(turn, rating)}
              onAskRelated={(question) => chat.ask(question)}
              onRetry={() => chat.retry(turn.key)}
            />
          </div>
        );
      })}
      <div ref={threadEnd} />
    </div>
  );

  const overlays = (
    <>
      <Sheet open={drawer && !desktop} onOpenChange={setDrawer}>
        <SheetContent side="left" showCloseButton={false} className="w-[280px] border-r border-[var(--ui-border)] bg-[var(--secondary)] p-0">
          <SheetTitle className="sr-only">Lịch sử hội thoại</SheetTitle>
          <HistoryPanel
            user={user}
            items={history}
            activeId={chat.conversationId}
            variant="drawer"
            onNew={startNew}
            onOpen={openConversation}
            onRename={rename}
            onDelete={remove}
            onLogout={logout}
          />
        </SheetContent>
      </Sheet>
      <SourcesSheet
        open={Boolean(!desktop && sheetTurn && sheetSources.length)}
        items={sheetSources}
        activeId={sheetTurn?.citation ?? null}
        onSelect={(citation) =>
          setSheetTurn((prev) => (prev ? { ...prev, citation } : null))
        }
        onOpen={(source) => {
          setSheetTurn(null);
          setPage(source);
        }}
        onClose={() => setSheetTurn(null)}
      />
      {feedbackDraft ? (
        <FeedbackSheet
          desktop={desktop}
          draft={feedbackDraft}
          onClose={() => setFeedbackDraft(null)}
          onSent={() => {
            chat.setRating(feedbackDraft.turnKey, "not_helpful");
            setFeedbackDraft(null);
            notify.success("Cảm ơn bạn đã đánh giá", "Phản hồi đã được gửi tới quản trị viên.");
          }}
          onUnauthorized={onSignedOut}
        />
      ) : null}
    </>
  );

  if (desktop) {
    return (
      <LayoutGroup>
        <div className="flex h-dvh w-full bg-[var(--background)] text-[var(--foreground)]">
          <HistoryPanel
            user={user}
            items={history}
            activeId={chat.conversationId}
            variant="side"
            onNew={startNew}
            onOpen={openConversation}
            onRename={rename}
            onDelete={remove}
            onLogout={logout}
          />
          <main className="flex min-w-0 flex-1 flex-col">
            {hasTurns ? (
              <>
                <header className="flex h-[52px] shrink-0 items-center border-b border-[var(--ui-border)] px-6">
                  <span className="truncate text-[15px] font-semibold leading-5 tracking-[-0.01em]">
                    {chat.title || chat.turns[0].question}
                  </span>
                </header>
                <div ref={threadScrollRef} className="flex-1 overflow-y-auto px-10 py-8">{thread}</div>
                <div className="px-10 pb-5">
                  <div className="mx-auto w-full max-w-[680px]">
                    <Composer
                      busy={chat.busy}
                      placeholder="Hỏi tiếp…"
                      onSend={chat.ask}
                      footerText="Trả lời dựa trên văn bản của Học viện. Enter gửi · Shift + Enter xuống dòng"
                    />
                  </div>
                </div>
              </>
            ) : (
              <div className="flex flex-1 flex-col items-center justify-center overflow-y-auto p-10">
                <div className="flex w-full max-w-[760px] flex-col gap-7">
                  <motion.div {...presets.riseSm} className="flex flex-col gap-2 text-center">
                    <h1 className="text-[30px] font-semibold leading-[38px] tracking-[-0.025em]">
                      Chào {firstName(user)}, bạn cần tra cứu gì?
                    </h1>
                    <p className="text-[15px] leading-[22px] text-[var(--muted-foreground)]">
                      Hỏi về quy chế, học vụ, học phí, lịch thi, đời sống sinh viên — mỗi câu trả lời kèm nguồn văn bản.
                    </p>
                  </motion.div>

                  <motion.div
                    {...presets.riseSm}
                    transition={
                      presets.reduced
                        ? presets.riseSm.transition
                        : { ...presets.riseSm.transition, delay: 0.06 }
                    }
                  >
                    <Composer
                      elevated
                      busy={chat.busy}
                      placeholder="Nhập câu hỏi, có dấu hay không dấu đều được…"
                      onSend={chat.ask}
                    />
                  </motion.div>

                  {popular.length ? (
                    <div className="flex flex-col gap-2.5">
                      <div className="text-[11px] font-semibold uppercase leading-4 tracking-[0.06em] text-[var(--subtle-foreground)]">
                        Câu hỏi phổ biến
                      </div>
                      <SuggestedBento items={popular} onPick={pickPopular} disabled={chat.busy} />
                    </div>
                  ) : null}

                  <p className="text-center text-xs leading-4 text-[var(--subtle-foreground)]">
                    Trả lời dựa trên văn bản của Học viện. Hãy đối chiếu văn bản gốc trước khi làm thủ tục.
                  </p>
                </div>
              </div>
            )}
          </main>
          {asideTurn && asideSources.length ? (
            <SourcesAside
              items={asideSources}
              activeId={asideTurn.citation}
              onSelect={(citation) => setAsideTurn({ key: asideTurn.key, citation })}
              onOpenFull={(source) => setPage(source)}
              onClose={() => setAsideTurn(null)}
            />
          ) : null}
          {page ? (
            <SourceView source={page} desktop onBack={() => setPage(null)} onClose={() => setPage(null)} />
          ) : null}
          {overlays}
        </div>
      </LayoutGroup>
    );
  }

  if (page) {
    return <SourceView source={page} onBack={() => setPage(null)} onClose={() => setPage(null)} />;
  }

  return (
    <LayoutGroup>
      <div className="flex h-dvh flex-col bg-[var(--background)] text-[var(--foreground)]">
        <header className="flex h-14 shrink-0 items-center justify-between border-b border-[var(--ui-border)] bg-[var(--background)] px-2">
          <HistoryButton onClick={() => setDrawer(true)} label="Lịch sử hội thoại" />
          <div className="min-w-0 px-2 text-center">
            <div className="truncate text-[15px] font-semibold leading-5 tracking-[-0.01em]">
              {hasTurns ? chat.title || chat.turns[0].question : "Trợ lý PTIT"}
            </div>
            {cohortLine(user) ? (
              <div className="truncate text-xs leading-4 text-[var(--muted-foreground)]">{cohortLine(user)}</div>
            ) : null}
          </div>
          <button
            className="grid size-10 shrink-0 place-items-center rounded-[var(--v2-radius)] text-[var(--foreground)] hover:bg-[var(--muted)]"
            type="button"
            aria-label="Hội thoại mới"
            onClick={startNew}
          >
            <SquarePen className="size-5" aria-hidden="true" />
          </button>
        </header>

        {hasTurns ? (
          <main ref={threadScrollRef} className="flex-1 overflow-y-auto px-4 py-5">{thread}</main>
        ) : (
          <main className="flex flex-1 flex-col gap-5 overflow-y-auto px-4 pb-4 pt-6">
            <motion.div {...presets.riseSm} className="flex flex-col gap-1.5 px-1">
              <h1 className="text-[22px] font-semibold leading-7 tracking-[-0.02em]">
                Chào {firstName(user)},
              </h1>
              <p className="text-sm leading-[21px] text-[var(--muted-foreground)]">
                Bạn cần tra cứu quy định nào? Chọn một câu hỏi phổ biến hoặc tự hỏi bên dưới.
              </p>
            </motion.div>
            <SuggestedBento items={popular} onPick={pickPopular} disabled={chat.busy} />
          </main>
        )}

        <div className="shrink-0 border-t border-[var(--ui-border)] bg-[var(--background)] px-4 pb-3 pt-2.5">
          <Composer
            busy={chat.busy}
            placeholder={hasTurns ? "Hỏi tiếp…" : "Nhập câu hỏi…"}
            onSend={chat.ask}
            footerText={
              hasTurns
                ? undefined
                : "Trả lời dựa trên văn bản của Học viện. Hãy đối chiếu văn bản gốc."
            }
          />
        </div>
        {overlays}
      </div>
    </LayoutGroup>
  );
}

/** M8: chọn không hữu ích thì nhập góp ý (UC06 b2), không bắt buộc; Vaul drawer trên điện thoại. */
function FeedbackSheet({
  desktop,
  draft,
  onClose,
  onSent,
  onUnauthorized,
}: {
  desktop: boolean;
  draft: FeedbackDraft;
  onClose: () => void;
  onSent: () => void;
  onUnauthorized: () => void;
}) {
  const [comment, setComment] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  const submit = async (event: FormEvent) => {
    event.preventDefault();
    setBusy(true);
    setError("");
    try {
      await feedbackApi.submit(draft.messageId, "not_helpful", comment);
      onSent();
    } catch (err) {
      if (errorStatus(err) === 401) onUnauthorized();
      else setError(errorMessage(err));
    } finally {
      setBusy(false);
    }
  };

  const formBody = (
    <form onSubmit={submit} className="flex flex-col gap-4">
      <div className="space-y-1">
        <label htmlFor="feedback-comment" className="text-[13px] font-medium text-[var(--foreground)]">
          Góp ý
        </label>
        <Textarea
          id="feedback-comment"
          value={comment}
          onChange={(e) => setComment(e.target.value)}
          maxLength={1000}
          placeholder="VD: Thiếu thông tin cho sinh viên hệ liên thông"
          className="h-24 resize-none rounded-[var(--v2-radius)] border-[var(--input)] bg-[var(--card)] text-[15px] leading-[22px]"
        />
        <div className="text-right text-xs text-[var(--subtle-foreground)]">{comment.length}/1000</div>
      </div>

      {error ? <ErrorAlert message={error} /> : null}

      <div className="flex gap-2">
        <Button
          type="button"
          variant="outline"
          onClick={onClose}
          disabled={busy}
          className="h-11 flex-1 rounded-[var(--v2-radius)] border-[var(--input)] lg:h-9"
        >
          Bỏ qua
        </Button>
        <Button
          type="submit"
          disabled={busy}
          className="h-11 flex-1 rounded-[var(--v2-radius)] bg-[var(--primary)] text-white hover:bg-[var(--primary-hover)] lg:h-9"
        >
          {busy ? "Đang gửi…" : "Gửi góp ý"}
        </Button>
      </div>
    </form>
  );

  if (desktop) {
    return (
      <Dialog open={true} onOpenChange={(next) => !next && onClose()}>
        <DialogContent className="sm:max-w-[440px]">
          <DialogHeader>
            <DialogTitle className="text-[17px] font-semibold">Câu trả lời chưa hữu ích?</DialogTitle>
            <DialogDescription className="text-sm text-[var(--muted-foreground)]">
              Góp ý giúp quản trị viên bổ sung tài liệu. Không bắt buộc.
            </DialogDescription>
          </DialogHeader>
          {formBody}
        </DialogContent>
      </Dialog>
    );
  }

  return (
    <Drawer.Root open={true} onOpenChange={(next) => !next && onClose()}>
      <Drawer.Portal>
        <Drawer.Overlay className="fixed inset-0 z-50 bg-black/40" />
        <Drawer.Content
          aria-label="Góp ý câu trả lời"
          className="fixed inset-x-0 bottom-0 z-50 flex flex-col gap-4 rounded-t-[16px] bg-[var(--background)] px-5 pb-6 pt-2.5 text-[var(--foreground)] shadow-[var(--v2-shadow-lg)] outline-none"
        >
          <div className="flex justify-center">
            <Drawer.Handle className="h-1 w-10 rounded-full bg-[var(--input)]" />
          </div>
          <div>
            <Drawer.Title className="text-[17px] font-semibold leading-6 tracking-[-0.015em]">
              Câu trả lời chưa hữu ích?
            </Drawer.Title>
            <Drawer.Description className="mt-1 text-sm text-[var(--muted-foreground)]">
              Góp ý giúp quản trị viên bổ sung tài liệu. Không bắt buộc.
            </Drawer.Description>
          </div>
          {formBody}
        </Drawer.Content>
      </Drawer.Portal>
    </Drawer.Root>
  );
}
