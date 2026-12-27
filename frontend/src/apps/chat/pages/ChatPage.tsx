import { useEffect, useRef, useState } from "react";
import { LayoutGroup } from "motion/react";
import { useMotionPresets } from "@/components/common";
import { notify } from "@/lib/notify";
import { cn } from "@/lib/utils";
import { errorMessage, errorStatus } from "@/api/errors";
import { auth, feedback as feedbackApi, suggestions } from "@/api/student";
import type { Rating, Source, StudentProfile, SuggestedQuestion } from "@/api/types";
import { useChat, type Turn } from "@/apps/chat/hooks/useChat";
import { useDesktop } from "@/apps/chat/hooks/useDesktop";
import { useHistory } from "@/apps/chat/hooks/useHistory";
import { useOnlineStatus } from "@/apps/chat/hooks/useOnlineStatus";
import { useServerHealth } from "@/apps/chat/hooks/useServerHealth";
import { useSidebarOpen } from "@/apps/chat/hooks/useSidebarOpen";
import { cohortLine } from "@/apps/chat/lib/format";
import { ChatEmptyState } from "@/apps/chat/components/ChatEmptyState";
import { Composer } from "@/apps/chat/components/Composer";
import { FeedbackSheet, type FeedbackDraft } from "@/apps/chat/components/FeedbackSheet";
import { ChatThread } from "@/apps/chat/components/ChatThread";
import { HistoryDrawer } from "@/apps/chat/components/HistoryDrawer";
import { MobileChatHeader } from "@/apps/chat/components/MobileChatHeader";
import { SidebarRail } from "@/apps/chat/components/SidebarRail";
import { DesktopSidebar } from "@/apps/chat/components/DesktopSidebar";
import { SourceView, SourcesAside, SourcesSheet } from "@/apps/chat/components/Sources";

interface Props {
  user: StudentProfile;
  embed: boolean;
  onSignedOut: () => void;
}

const QUESTION_MAX_CHARS = 2000;

/** Câu hỏi điền sẵn từ `?q=`; chỉ điền vào ô nhập, không tự gửi. */
function readPrefilledQuestion(): string {
  const raw = new URLSearchParams(window.location.search).get("q");
  return raw ? raw.slice(0, QUESTION_MAX_CHARS) : "";
}

const SKIP_LINK_CLASS =
  "sr-only focus:not-sr-only focus:fixed focus:left-3 focus:top-3 focus:z-50 focus:rounded-[var(--v2-radius)] focus:bg-[var(--card)] focus:px-3 focus:py-2 focus:text-sm focus:font-medium focus:shadow-[var(--v2-shadow-md)]";

export function ChatPage({ user, embed, onSignedOut }: Props) {
  const desktop = useDesktop(embed);
  const presets = useMotionPresets();
  const [popular, setPopular] = useState<SuggestedQuestion[]>([]);
  const { markOffline } = useOnlineStatus();
  const health = useServerHealth();
  const [sidebarOpen, setSidebarOpen] = useSidebarOpen();
  const [prefill, setPrefill] = useState(readPrefilledQuestion);
  const [drawer, setDrawer] = useState(false);
  const [sheetTurn, setSheetTurn] = useState<{ key: string; citation: number } | null>(null);
  const [asideTurn, setAsideTurn] = useState<{ key: string; citation: number } | null>(null);
  const [page, setPage] = useState<Source | null>(null);
  const [feedbackDraft, setFeedbackDraft] = useState<FeedbackDraft | null>(null);
  const threadEnd = useRef<HTMLDivElement>(null);
  const threadScrollRef = useRef<HTMLDivElement>(null);

  const historyRef = useRef<() => void>(() => undefined);
  const chat = useChat({
    onConversationStarted: () => historyRef.current(),
    onUnauthorized: onSignedOut,
    onOffline: markOffline,
  });

  const { history, refreshHistory, rename, remove } = useHistory({
    activeId: chat.conversationId,
    onActiveRenamed: chat.setTitle,
    onActiveDeleted: () => {
      chat.reset();
      setDrawer(false);
      setAsideTurn(null);
      setPage(null);
    },
  });

  useEffect(() => {
    historyRef.current = refreshHistory;
  }, [refreshHistory]);

  useEffect(() => {
    refreshHistory();
    suggestions
      .popular()
      .then(setPopular)
      .catch(() => undefined);
  }, [refreshHistory]);

  useEffect(() => {
    threadEnd.current?.scrollIntoView?.({ block: "end" });
  }, [chat.turns.length]);

  // Bỏ `q` khỏi địa chỉ sau khi đã điền vào ô nhập, giữ các tham số khác (embed=1).
  useEffect(() => {
    const params = new URLSearchParams(window.location.search);
    if (!params.has("q")) return;
    params.delete("q");
    const rest = params.toString();
    window.history.replaceState(
      window.history.state,
      "",
      `${window.location.pathname}${rest ? `?${rest}` : ""}${window.location.hash}`
    );
  }, []);

  useEffect(() => {
    if (!desktop) return;
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.isComposing || event.key.toLowerCase() !== "b" || !(event.ctrlKey || event.metaKey)) return;
      event.preventDefault();
      setSidebarOpen(!sidebarOpen);
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [desktop, sidebarOpen, setSidebarOpen]);

  const ask = (question: string, options?: { layoutId?: string }) => {
    setPrefill("");
    chat.ask(question, options);
  };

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
    ask(item.question, { layoutId: presets.reduced ? undefined : `bento-${item.id}` });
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

  const historyPanel = {
    user,
    items: history,
    activeId: chat.conversationId,
    onNew: startNew,
    onOpen: openConversation,
    onRename: rename,
    onDelete: remove,
    onLogout: logout,
    health,
  };

  const thread = (
    <ChatThread
      turns={chat.turns}
      desktop={desktop}
      busy={chat.busy}
      activeCitation={asideTurn}
      scrollContainerRef={threadScrollRef}
      endRef={threadEnd}
      onCite={openCitation}
      onOpenSource={setPage}
      onRate={rate}
      onAskRelated={(question) => ask(question)}
      onRetry={chat.retry}
    />
  );

  const overlays = (
    <>
      <HistoryDrawer open={drawer && !desktop} onOpenChange={setDrawer} panel={historyPanel} />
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
        <div className="flex h-dvh w-full overflow-x-hidden bg-[var(--background)] text-[var(--foreground)]">
          <a href="#noi-dung-chinh" className={SKIP_LINK_CLASS}>
            Tới nội dung chính
          </a>
          <DesktopSidebar open={sidebarOpen} onCollapse={() => setSidebarOpen(false)} panel={historyPanel} />
          <main id="noi-dung-chinh" tabIndex={-1} className="relative flex min-w-0 flex-1 flex-col overflow-x-hidden outline-none">
            {sidebarOpen ? null : <SidebarRail onExpand={() => setSidebarOpen(true)} onNew={startNew} />}
            {hasTurns ? (
              <>
                <header
                  className={cn(
                    "flex h-[52px] shrink-0 items-center border-b border-[var(--ui-border)] px-6",
                    !sidebarOpen && "pl-[92px]"
                  )}
                >
                  <span className="truncate text-[15px] font-semibold leading-5 tracking-[-0.01em]">
                    {chat.title || chat.turns[0].question}
                  </span>
                </header>
                <div ref={threadScrollRef} className="flex-1 overflow-x-auto overflow-y-auto px-10 py-8">
                  {thread}
                </div>
                <div className="px-10 pb-5">
                  <div className="mx-auto w-full max-w-[680px]">
                    <Composer
                      busy={chat.busy}
                      placeholder="Hỏi tiếp…"
                      onSend={ask}
                      onStop={chat.stop}
                      footerText="Trả lời dựa trên văn bản của Học viện. Enter gửi · Shift + Enter xuống dòng"
                    />
                  </div>
                </div>
              </>
            ) : (
              <ChatEmptyState
                desktop
                user={user}
                popular={popular}
                busy={chat.busy}
                initialText={prefill}
                onAsk={ask}
                onStop={chat.stop}
                onPickPopular={pickPopular}
              />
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
      <div className="flex h-dvh flex-col overflow-x-hidden bg-[var(--background)] text-[var(--foreground)]">
        <a href="#noi-dung-chinh" className={SKIP_LINK_CLASS}>
          Tới nội dung chính
        </a>
        <MobileChatHeader
          title={hasTurns ? chat.title || chat.turns[0].question : "Trợ lý PTIT"}
          subtitle={cohortLine(user)}
          onOpenHistory={() => setDrawer(true)}
          onNew={startNew}
          health={health}
        />

        {hasTurns ? (
          <main
            id="noi-dung-chinh"
            tabIndex={-1}
            ref={threadScrollRef}
            className="flex-1 overflow-x-auto overflow-y-auto px-4 py-5 outline-none"
          >
            {thread}
          </main>
        ) : (
          <ChatEmptyState
            desktop={false}
            user={user}
            popular={popular}
            busy={chat.busy}
            onAsk={ask}
            onPickPopular={pickPopular}
          />
        )}

        <div className="shrink-0 border-t border-[var(--ui-border)] bg-[var(--background)] px-4 pb-3 pt-2.5">
          <Composer
            busy={chat.busy}
            placeholder={hasTurns ? "Hỏi tiếp…" : "Nhập câu hỏi…"}
            initialText={prefill}
            onSend={ask}
            onStop={chat.stop}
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
