"use client";

import { useRef, useState } from "react";
import { feedActions, RESULT, type ApiResult } from "@magpie/api-utils";
import type { FeedItemListResponse, FeedItemWire } from "@magpie/schema";

import { redirectIfUnauthenticated } from "@/app/_lib/ensure-ok";

/** A feed's items: the server's first page, then more by keyset. `items` is
 * null when no page has landed yet (a failed first read must not look like
 * an empty feed); `failed` after any read that didn't land, and `retry`
 * repeats whichever it was. */
export function useFeedItems(
  feedId: string,
  initial: FeedItemListResponse | null,
): {
  items: FeedItemWire[] | null;
  failed: boolean;
  hasMore: boolean;
  loading: boolean;
  retry: () => void;
  loadMore: () => void;
} {
  const [items, setItems] = useState<FeedItemWire[] | null>(initial ? (initial.items ?? []) : null);
  const [cursor, setCursor] = useState<string | null>(initial?.next_cursor || null);
  const [failed, setFailed] = useState(initial === null);
  const [loading, setLoading] = useState(false);
  // A read that lands after a newer one started is superseded and touches nothing.
  const generation = useRef(0);

  async function read(after: string | null) {
    const mine = ++generation.current;
    setLoading(true);
    const res: ApiResult<FeedItemListResponse> = await feedActions.items(feedId, after);
    setLoading(false);
    if (mine !== generation.current) return;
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
  };
}
