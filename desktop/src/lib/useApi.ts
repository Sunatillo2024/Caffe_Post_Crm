// Minimal data-fetching hook: runs a loader, exposes loading/error state and a
// reload trigger. Every page that reads the API uses this instead of ad-hoc
// useEffect + fetch plumbing.

import { useCallback, useEffect, useState, type DependencyList } from "react";
import { ApiError } from "./api";

export interface AsyncResult<T> {
  data: T | null;
  error: ApiError | null;
  loading: boolean;
  reload: () => void;
}

export function useApi<T>(load: () => Promise<T>, deps: DependencyList = []): AsyncResult<T> {
  const [data, setData] = useState<T | null>(null);
  const [error, setError] = useState<ApiError | null>(null);
  const [loading, setLoading] = useState(true);
  const [tick, setTick] = useState(0);

  const reload = useCallback(() => setTick((t) => t + 1), []);

  useEffect(() => {
    let alive = true;
    setLoading(true);
    setError(null);
    load().then(
      (result) => {
        if (!alive) return;
        setData(result);
        setLoading(false);
      },
      (err: unknown) => {
        if (!alive) return;
        setError(
          err instanceof ApiError
            ? err
            : new ApiError(0, "UNKNOWN_ERROR", err instanceof Error ? err.message : String(err)),
        );
        setLoading(false);
      },
    );
    return () => {
      alive = false;
    };
    // `load` is intentionally excluded: callers pass an inline closure and
    // describe its inputs through `deps`.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [...deps, tick]);

  return { data, error, loading, reload };
}
