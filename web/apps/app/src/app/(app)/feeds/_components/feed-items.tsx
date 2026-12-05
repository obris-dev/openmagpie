"use client";

import type { FeedItemListResponse } from "@magpie/schema";
import { Button, RelativeTime, Skeleton } from "@magpie/ui";

import { itemHeadline } from "../_lib/format";
import { useFeedItems } from "./use-feed-items";

/** What polling produced, newest first, each linking out to its page on the
 * source. */
export function FeedItems({ feedId, initialItems }: { feedId: string; initialItems: FeedItemListResponse | null }) {
  const { items, failed, hasMore, loading, retry, loadMore } = useFeedItems(feedId, initialItems);

  return (
    <section aria-labelledby="feed-items" className="rounded-lg bg-surface shadow">
      <h2 id="feed-items" className="border-b border-hairline px-4 py-3 text-sm font-semibold text-foreground">
        Recent items
      </h2>
      {items === null && !failed && (
        <div className="space-y-3 p-4" role="status">
          <span className="sr-only">Loading items…</span>
          <Skeleton className="h-5 w-full" />
          <Skeleton className="h-5 w-2/3" />
        </div>
      )}
      {items !== null && items.length === 0 && (
        <p className="px-4 py-6 text-sm text-muted">Nothing yet. Items appear after the feed&apos;s next poll.</p>
      )}
      {items !== null && items.length > 0 && (
        <ul className="divide-y divide-hairline">
          {items.map((item) => {
            const headline = itemHeadline(item);
            const url = item.data?.url;
            return (
              <li key={item.id} className="min-w-0 px-4 py-3">
                {url ? (
                  <a
                    href={url}
                    target="_blank"
                    rel="noopener noreferrer"
                    className="line-clamp-2 font-medium text-foreground [overflow-wrap:anywhere] hover:text-signal"
                  >
                    {headline}
                  </a>
                ) : (
                  <p className="line-clamp-2 font-medium text-foreground [overflow-wrap:anywhere]">{headline}</p>
                )}
                <p className="mt-0.5 flex flex-wrap gap-x-2 text-xs text-muted">
                  <span className="[overflow-wrap:anywhere]">{item.source_label}</span>
                  {item.occurred_at && (
                    <>
                      <span aria-hidden>|</span>
                      <RelativeTime iso={item.occurred_at} />
                    </>
                  )}
                </p>
              </li>
            );
          })}
        </ul>
      )}
      {failed && (
        <div className="flex items-center justify-between gap-3 border-t border-hairline px-4 py-3 text-sm">
          <p className="text-danger">Items couldn&apos;t be loaded.</p>
          <Button variant="ghost" size="sm" loading={loading} onClick={retry}>
            Retry
          </Button>
        </div>
      )}
      {!failed && hasMore && (
        <div className="border-t border-hairline p-3 text-center">
          <Button variant="ghost" size="sm" loading={loading} onClick={loadMore}>
            {loading ? "Loading…" : "Load more"}
          </Button>
        </div>
      )}
    </section>
  );
}
