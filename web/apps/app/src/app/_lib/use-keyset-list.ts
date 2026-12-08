"use client";

import { useEffect, useEffectEvent, useRef, useState } from "react";
import { RESULT, type ApiResult } from "@magpie/api-utils";

import { redirectIfUnauthenticated } from "./ensure-ok";

type Page<T> = { items?: T[]; next_cursor?: string | null };

/** A keyset-paged list that starts from the server's first page. `items` is
 * null when no page has landed yet (a failed first read must not look like an
 * empty list); `failed` after any read that didn't land, and `retry` repeats
 * whichever it was. `fetchPage(after)` reads one page through an action.
 * With `loadFirst`, a list with no server page reads its first page itself
 * on mount (a list the browser switched to, like another tab of runs)
 * instead of waiting for a retry. */
export function useKeysetList<T>(
  initial: Page<T> | null,
  fetchPage: (after: string | null) => Promise<ApiResult<Page<T>>>,
  { loadFirst = false }: { loadFirst?: boolean } = {},
): {
  items: T[] | null;
  failed: boolean;
  hasMore: boolean;
  loading: boolean;
  retry: () => void;
  loadMore: () => void;
  reload: () => void;
} {
  const [items, setItems] = useState<T[] | null>(initial ? (initial.items ?? []) : null);
  const [cursor, setCursor] = useState<string | null>(initial?.next_cursor || null);
  const reading = initial === null && loadFirst;
  const [failed, setFailed] = useState(initial === null && !reading);
  const [loading, setLoading] = useState(reading);
  // A read that lands after a newer one started is superseded and touches nothing.
  const generation = useRef(0);

  async function read(after: string | null) {
    const mine = ++generation.current;
    setLoading(true);
    const res = await fetchPage(after);
    // Superseded: touch nothing, not even `loading`, which is the newer
    // read's (cleared here, "Load more" would come back with the old cursor).
    if (mine !== generation.current) return;
    setLoading(false);
    if (redirectIfUnauthenticated(res)) return;
    if (res.status !== RESULT.OK) {
      setFailed(true);
      return;
    }
    setFailed(false);
    const page = res.data.items ?? [];
    setItems((shown) => (after && shown ? [...shown, ...page] : page));
    // An empty-string cursor must read as done.
    setCursor(res.data.next_cursor || null);
  }

  // The first page, once, on mount (a new list is a new mount: a key).
  const firstRead = useRef(reading);
  const readFirst = useEffectEvent(() => void read(null));
  useEffect(() => {
    if (firstRead.current) readFirst();
  }, []);

  return {
    items,
    failed,
    hasMore: Boolean(cursor),
    loading,
    // Retry repeats the read that failed: the first page before any landed,
    // the next page after.
    retry: () => void read(items === null ? null : cursor),
    loadMore: () => {
      if (cursor && !loading) void read(cursor);
    },
    // From the first page again, after a change to the list (rows added or removed).
    reload: () => void read(null),
  };
}
