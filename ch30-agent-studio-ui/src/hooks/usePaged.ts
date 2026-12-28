import { useCallback, useEffect, useRef, useState, type DependencyList } from 'react';
import type { Page } from '../api/types';
import { isForbidden } from '../api/client';
import { mergePage, nextPageParams } from '../lib/helpers';

export interface PagedState<T> {
  items: T[];
  loading: boolean;
  loadingMore: boolean;
  error: unknown;
  forbidden: boolean;
  hasMore: boolean;
  loadMore: () => void;
  reload: () => void;
}

/**
 * Cursor-paged list. `fetcher` receives the cursor params for the next page
 * (undefined for the first page). Items are de-duplicated by `keyOf`.
 */
export function usePaged<T>(
  fetcher: (params: { limit: number; cursor?: string }) => Promise<Page<T>>,
  keyOf: (item: T) => string,
  deps: DependencyList,
  limit = 25,
): PagedState<T> {
  const [items, setItems] = useState<T[]>([]);
  const [nextCursor, setNextCursor] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [loadingMore, setLoadingMore] = useState(false);
  const [error, setError] = useState<unknown>(null);
  const [tick, setTick] = useState(0);
  const gen = useRef(0);

  useEffect(() => {
    const current = ++gen.current;
    setLoading(true);
    setError(null);
    fetcher({ limit })
      .then((page) => {
        if (current !== gen.current) return;
        setItems(mergePage([], page, keyOf));
        setNextCursor(page.next_cursor);
      })
      .catch((err: unknown) => {
        if (current === gen.current) setError(err);
      })
      .finally(() => {
        if (current === gen.current) setLoading(false);
      });
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [...deps, tick]);

  const loadMore = useCallback(() => {
    const params = nextPageParams(nextCursor, limit);
    if (!params || loadingMore) return;
    const current = gen.current;
    setLoadingMore(true);
    fetcher(params)
      .then((page) => {
        if (current !== gen.current) return;
        setItems((prev) => mergePage(prev, page, keyOf));
        setNextCursor(page.next_cursor);
      })
      .catch((err: unknown) => {
        if (current === gen.current) setError(err);
      })
      .finally(() => setLoadingMore(false));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [nextCursor, loadingMore, limit, ...deps]);

  const reload = useCallback(() => setTick((t) => t + 1), []);
  return {
    items,
    loading,
    loadingMore,
    error,
    forbidden: isForbidden(error),
    hasMore: nextCursor !== null,
    loadMore,
    reload,
  };
}
