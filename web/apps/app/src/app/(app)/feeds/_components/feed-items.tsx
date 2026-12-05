"use client";

import { feedActions } from "@magpie/api-utils";
import type { FeedItemListResponse, FeedItemWire } from "@magpie/schema";
import { EmptyState, RelativeTime, Skeleton } from "@magpie/ui";

import { useKeysetList } from "@/app/_lib/use-keyset-list";
import { ListFooter } from "../../_components/list-footer";
import { useFeed } from "../_lib/feed-context";
import { itemHeadline } from "../_lib/format";

const ITEM_NOUN = { one: "item", many: "items" };

/** The Items tab: what polling produced, newest published first, each
 * linking out to its page on the source. The list ends where the feed's
 * retention does, and its last line says so. */
export function FeedItems({ initialItems }: { initialItems: FeedItemListResponse | null }) {
  const feed = useFeed();
  const retentionDays = feed.data?.retention_days;
  const list = useKeysetList<FeedItemWire>(initialItems, (after) => feedActions.items(feed.id, after));
  const { items, failed } = list;

  return (
    <div>
      {items === null && !failed && (
        <div className="space-y-3 pt-4" role="status">
          <span className="sr-only">Loading items…</span>
          <Skeleton className="h-5 w-full" />
          <Skeleton className="h-5 w-2/3" />
        </div>
      )}
      {items !== null && items.length === 0 && (
        <div className="pt-4">
          <EmptyState title="Nothing yet" subtitle="Items appear after the feed's next poll." />
        </div>
      )}
      {items !== null && items.length > 0 && (
        <ul className="divide-y divide-hairline">
          {items.map((item) => {
            const headline = itemHeadline(item);
            const url = item.data?.url;
            return (
              <li key={item.id} className="min-w-0 py-3">
                {url ? (
                  <a
                    href={url}
                    target="_blank"
                    rel="noopener noreferrer"
                    className="line-clamp-2 text-sm font-medium text-foreground [overflow-wrap:anywhere] hover:underline"
                  >
                    {headline}
                  </a>
                ) : (
                  <p className="line-clamp-2 text-sm font-medium text-foreground [overflow-wrap:anywhere]">{headline}</p>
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
      <ListFooter
        shown={items?.length ?? 0}
        noun={ITEM_NOUN}
        {...list}
        endNote={
          retentionDays === undefined
            ? undefined
            : `That's everything from the last ${retentionDays} days. Older items are cleared.`
        }
      />
    </div>
  );
}
