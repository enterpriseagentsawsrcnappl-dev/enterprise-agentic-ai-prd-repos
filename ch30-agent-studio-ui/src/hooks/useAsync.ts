import { useCallback, useEffect, useRef, useState, type Dispatch, type DependencyList, type SetStateAction } from 'react';
import { isForbidden } from '../api/client';

export interface AsyncState<T> {
  data: T | null;
  error: unknown;
  loading: boolean;
  forbidden: boolean;
  reload: () => void;
  setData: Dispatch<SetStateAction<T | null>>;
}

/**
 * Runs an async loader whenever deps change. Stale responses are ignored.
 * `silent` reloads (used by polling) do not flip the loading flag.
 */
export function useAsync<T>(loader: () => Promise<T>, deps: DependencyList): AsyncState<T> {
  const [data, setData] = useState<T | null>(null);
  const [error, setError] = useState<unknown>(null);
  const [loading, setLoading] = useState(true);
  const [tick, setTick] = useState(0);
  const seq = useRef(0);

  useEffect(() => {
    const current = ++seq.current;
    setLoading(true);
    loader()
      .then((value) => {
        if (current !== seq.current) return;
        setData(value);
        setError(null);
      })
      .catch((err: unknown) => {
        if (current !== seq.current) return;
        setError(err);
      })
      .finally(() => {
        if (current === seq.current) setLoading(false);
      });
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [...deps, tick]);

  const reload = useCallback(() => setTick((t) => t + 1), []);
  return { data, error, loading, forbidden: isForbidden(error), reload, setData };
}

/** Calls `fn` every `ms` milliseconds while mounted (and the tab is visible). */
export function usePolling(fn: () => void, ms: number): void {
  const ref = useRef(fn);
  ref.current = fn;
  useEffect(() => {
    const id = window.setInterval(() => {
      if (document.visibilityState === 'visible') ref.current();
    }, ms);
    return () => window.clearInterval(id);
  }, [ms]);
}
