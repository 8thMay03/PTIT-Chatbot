import { useCallback, useEffect, useRef, useState } from "react";
import { errorMessage } from "@/api/errors";
import { conversations as convApi } from "@/api/student";
import type { ConversationItem } from "@/api/types";
import { notify } from "@/lib/notify";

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

export function useHistory(options: {
  activeId: string | null;
  onActiveRenamed: (title: string) => void;
  onActiveDeleted: () => void;
}) {
  const [history, setHistory] = useState<ConversationItem[]>([]);
  const pendingDeletesRef = useRef<Map<string, number>>(new Map());

  const refreshHistory = useCallback(() => {
    convApi
      .list()
      .then((data) => setHistory(data.conversations))
      .catch(() => undefined);
  }, []);

  useEffect(() => {
    const timers = pendingDeletesRef.current;
    return () => {
      for (const timer of timers.values()) window.clearTimeout(timer);
      timers.clear();
    };
  }, []);

  const rename = async (id: string, title: string) => {
    try {
      await convApi.rename(id, title);
      if (id === options.activeId) options.onActiveRenamed(title);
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
    if (id === options.activeId) options.onActiveDeleted();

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

  return { history, refreshHistory, rename, remove };
}
