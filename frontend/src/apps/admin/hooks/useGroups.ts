import { useCallback, useEffect, useRef, useState } from "react";
import { groups as groupsApi } from "@/api/admin";
import { errorMessage, isAbortError } from "@/api/errors";
import type { KnowledgeGroup } from "@/api/types";

export interface GroupsState {
  groups: KnowledgeGroup[];
  /** Đúng cho tới khi lần tải đầu xong (thành công hoặc lỗi); tải lại không bật lại. */
  loading: boolean;
  /** Lỗi của lần tải gần nhất; danh sách cũ vẫn giữ để giao diện không nháy. */
  error: string;
  /** Gọi sau mỗi lần tạo/sửa/xóa nhóm. */
  reload: () => Promise<void>;
}

export function useGroups(): GroupsState {
  const [groups, setGroups] = useState<KnowledgeGroup[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const controllerRef = useRef<AbortController | null>(null);

  const reload = useCallback(async () => {
    // Chỉ lấy kết quả của lần gọi mới nhất.
    controllerRef.current?.abort();
    const controller = new AbortController();
    controllerRef.current = controller;
    try {
      const items = await groupsApi.list(controller.signal);
      if (controller.signal.aborted) return;
      setGroups(items);
      setError("");
    } catch (err) {
      if (controller.signal.aborted || isAbortError(err)) return;
      setError(errorMessage(err));
    }
    setLoading(false);
  }, []);

  useEffect(() => {
    void reload();
    return () => controllerRef.current?.abort();
  }, [reload]);

  return { groups, loading, error, reload };
}
