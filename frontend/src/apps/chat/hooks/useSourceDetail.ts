import { useEffect, useState } from "react";
import { errorMessage } from "@/api/errors";
import { sources as sourcesApi } from "@/api/student";
import type { SourceDetail } from "@/api/types";

export function useSourceDetail(chunkId: string | null) {
  const [detail, setDetail] = useState<SourceDetail | null>(null);
  const [error, setError] = useState("");

  useEffect(() => {
    if (!chunkId) return undefined;
    const controller = new AbortController();
    setDetail(null);
    setError("");
    sourcesApi
      .get(chunkId, controller.signal)
      .then(setDetail)
      .catch((err) => !controller.signal.aborted && setError(errorMessage(err)));
    return () => controller.abort();
  }, [chunkId]);

  return { detail, error };
}
