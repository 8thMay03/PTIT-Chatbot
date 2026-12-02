import { useEffect, useState } from "react";
import { groups as groupsApi } from "@/api/admin";
import type { KnowledgeGroup } from "@/api/types";

export function useGroups(): KnowledgeGroup[] {
  const [items, setItems] = useState<KnowledgeGroup[]>([]);
  useEffect(() => {
    const controller = new AbortController();
    groupsApi
      .list(controller.signal)
      .then(setItems)
      .catch(() => undefined);
    return () => controller.abort();
  }, []);
  return items;
}
