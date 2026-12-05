"use client";

import { useState } from "react";
import Link from "next/link";
import { feedActions, webRoutes } from "@magpie/api-utils";
import type { FeedListItem } from "@magpie/schema";
import {
  Button,
  EmptyState,
  RelativeTime,
  StatusDot,
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
  useNotification,
} from "@magpie/ui";

import { ensureOk } from "@/app/_lib/ensure-ok";
import { PageFrame } from "../../_components/page-frame";
import { PageHeader } from "../../_components/page-header";
import { formatInterval } from "../_lib/format";
import { feedStatus } from "../_lib/status";

/** The account's feeds, newest first: the server's first page, then more by
 * keyset. Each name links to the feed's detail. */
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
    <PageFrame>
      <PageHeader title="Feeds" description="The places Magpie polls for new posts." />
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
        <div>
          <Table>
            <TableHead>
              <TableRow>
                <TableHeader>Name</TableHeader>
                <TableHeader className="hidden md:table-cell">Sources</TableHeader>
                <TableHeader className="hidden md:table-cell">Polls every</TableHeader>
                <TableHeader className="hidden md:table-cell">Last polled</TableHeader>
                <TableHeader>Status</TableHeader>
              </TableRow>
            </TableHead>
            <TableBody>
              {feeds.map((feed) => {
                const status = feedStatus(feed.is_active);
                return (
                  <TableRow key={feed.id}>
                    <TableCell className="w-full max-w-0">
                      <Link
                        href={webRoutes.feed(feed.id)}
                        className="block truncate font-medium text-foreground hover:underline"
                      >
                        {feed.name}
                      </Link>
                      {/* Below md the metadata columns fold into this line, so
                          a phone sees everything a desktop row shows. */}
                      <p className="mt-0.5 flex flex-wrap gap-x-2 text-xs text-muted md:hidden">
                        <span>
                          {feed.source_count} {feed.source_count === 1 ? "source" : "sources"}
                        </span>
                        <span aria-hidden>|</span>
                        <span>Every {formatInterval(feed.poll_interval_seconds)}</span>
                        <span aria-hidden>|</span>
                        <span>
                          {feed.last_polled_at ? (
                            <>
                              Polled <RelativeTime iso={feed.last_polled_at} />
                            </>
                          ) : (
                            "Not polled yet"
                          )}
                        </span>
                      </p>
                    </TableCell>
                    <TableCell className="hidden tabular-nums md:table-cell">{feed.source_count}</TableCell>
                    <TableCell className="hidden whitespace-nowrap md:table-cell">
                      {formatInterval(feed.poll_interval_seconds)}
                    </TableCell>
                    <TableCell className="hidden whitespace-nowrap md:table-cell">
                      {feed.last_polled_at ? <RelativeTime iso={feed.last_polled_at} /> : "Not yet"}
                    </TableCell>
                    <TableCell>
                      <StatusDot label={status.label} tone={status.tone} />
                    </TableCell>
                  </TableRow>
                );
              })}
            </TableBody>
          </Table>
          {nextCursor && (
            <div className="border-t border-hairline pt-3">
              <Button variant="outline" size="sm" loading={loadingMore} onClick={() => void loadMore()}>
                {loadingMore ? "Loading…" : "Load more"}
              </Button>
            </div>
          )}
        </div>
      )}
    </PageFrame>
  );
}
