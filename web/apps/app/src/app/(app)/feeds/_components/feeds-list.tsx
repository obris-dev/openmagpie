"use client";

import { useState } from "react";
import Link from "next/link";
import { feedActions, webRoutes } from "@magpie/api-utils";
import type { FeedListItem } from "@magpie/schema";
import { Button, EmptyState, RelativeTime, useNotification } from "@magpie/ui";

import { ensureOk } from "@/app/_lib/ensure-ok";
import { StatusPill } from "../../_components/status-pill";
import { formatInterval } from "../_lib/format";
import { feedStatus } from "../_lib/status";
import { FeedsPageFrame } from "./feeds-page-frame";

/** The account's feeds, newest first: the server's first page, then more by
 * keyset. Each row links to the feed's detail. */
export function FeedsList({
  initialFeeds,
  initialNextCursor,
}: {
  initialFeeds: FeedListItem[];
  initialNextCursor: string | null;
}) {
  const notify = useNotification();
  const [feeds, setFeeds] = useState(initialFeeds);
  const [nextCursor, setNextCursor] = useState(initialNextCursor);
  const [loadingMore, setLoadingMore] = useState(false);

  async function loadMore() {
    if (!nextCursor || loadingMore) return;
    setLoadingMore(true);
    const res = await feedActions.list(nextCursor);
    setLoadingMore(false);
    if (!ensureOk(res, notify, "Couldn't load more feeds")) return;
    setFeeds((shown) => [...shown, ...(res.data.items ?? [])]);
    // An empty-string cursor must read as done.
    setNextCursor(res.data.next_cursor || null);
  }

  return (
    <FeedsPageFrame>
      <h1 className="text-2xl font-bold text-foreground">Feeds</h1>
      {feeds.length === 0 ? (
        <EmptyState
          title="No feeds yet"
          subtitle={
            <>
              A feed polls the places you follow, like subreddits, Hacker News, RSS, X and YouTube. Create one with{" "}
              <code className="font-mono text-foreground">magpie feed create</code>.
            </>
          }
        />
      ) : (
        <div className="overflow-hidden rounded-lg bg-surface shadow">
          <table className="w-full text-left text-sm">
            <thead className="whitespace-nowrap text-xs uppercase tracking-wide text-faint">
              <tr>
                <th scope="col" className="px-4 py-3 font-medium">
                  Name
                </th>
                <th scope="col" className="hidden px-4 py-3 font-medium sm:table-cell">
                  Sources
                </th>
                <th scope="col" className="hidden px-4 py-3 font-medium md:table-cell">
                  Polls every
                </th>
                <th scope="col" className="hidden px-4 py-3 font-medium md:table-cell">
                  Last polled
                </th>
                <th scope="col" className="px-4 py-3 font-medium">
                  <span className="sr-only">Status</span>
                </th>
              </tr>
            </thead>
            <tbody className="divide-y divide-hairline">
              {feeds.map((feed) => {
                const status = feedStatus(feed.is_active);
                return (
                  <tr key={feed.id}>
                    <td className="w-full max-w-0 px-4 py-3">
                      <Link
                        href={webRoutes.feed(feed.id)}
                        className="block truncate font-medium text-foreground hover:text-signal"
                      >
                        {feed.name}
                      </Link>
                    </td>
                    <td className="hidden whitespace-nowrap px-4 py-3 text-muted sm:table-cell">{feed.source_count}</td>
                    <td className="hidden whitespace-nowrap px-4 py-3 text-muted md:table-cell">
                      {formatInterval(feed.poll_interval_seconds)}
                    </td>
                    <td className="hidden whitespace-nowrap px-4 py-3 text-muted md:table-cell">
                      {feed.last_polled_at ? <RelativeTime iso={feed.last_polled_at} /> : "Not yet"}
                    </td>
                    <td className="whitespace-nowrap px-4 py-3 text-right">
                      <StatusPill label={status.label} tone={status.tone} />
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
          {nextCursor && (
            <div className="border-t border-hairline p-3 text-center">
              <Button variant="ghost" size="sm" loading={loadingMore} onClick={() => void loadMore()}>
                {loadingMore ? "Loading…" : "Load more"}
              </Button>
            </div>
          )}
        </div>
      )}
    </FeedsPageFrame>
  );
}
