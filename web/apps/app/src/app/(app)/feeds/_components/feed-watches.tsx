"use client";

import { useEffect } from "react";
import Link from "next/link";
import { feedActions, webRoutes } from "@magpie/api-utils";
import type { WatchListResponse, WatchWire } from "@magpie/schema";
import {
  EmptyState,
  Skeleton,
  StatusDot,
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@magpie/ui";

import { activeStatus } from "@/app/_lib/status";
import { useKeysetList } from "@/app/_lib/use-keyset-list";
import { ListFooter } from "../../_components/list-footer";
import { useFeed, useUpdateFeed } from "../_lib/feed-context";

const WATCH_NOUN = { one: "watch", many: "watches" };

/** The Watches tab: the watches that read this feed, newest first, each
 * linking to its watch. The one place a feed's watches are listed (a refused
 * delete links here rather than listing them). */
export function FeedWatches({ initialWatches }: { initialWatches: WatchListResponse | null }) {
  const feed = useFeed();
  const list = useKeysetList<WatchWire>(initialWatches, (after) => feedActions.watches(feed.id, after));
  const { items, failed, hasMore } = list;
  const update = useUpdateFeed();

  // With every row loaded, the rows are the count: correct the page's (stale
  // after a watch changed elsewhere, or a page restored by Back), so the tab
  // label, Details and Delete agree with the list.
  const loaded = items !== null && !hasMore ? items.length : null;
  useEffect(() => {
    if (loaded !== null && loaded !== feed.watch_count) update({ ...feed, watch_count: loaded });
  }, [loaded, feed, update]);

  return (
    <div>
      {items === null && !failed && (
        <div className="space-y-3" role="status">
          <span className="sr-only">Loading watches…</span>
          <Skeleton className="h-5 w-full" />
          <Skeleton className="h-5 w-2/3" />
        </div>
      )}
      {items !== null && items.length === 0 && <EmptyState title="No watches read this feed" />}
      {items !== null && items.length > 0 && (
        <Table>
          <TableHead>
            <TableRow>
              {/* No top padding: the header labels sit 16px under the tab bar,
                  level with the Details column's first label. */}
              <TableHeader className="pt-0">Watch</TableHeader>
              <TableHeader className="pt-0">Status</TableHeader>
            </TableRow>
          </TableHead>
          <TableBody>
            {items.map((watch) => {
              const status = activeStatus(watch.is_active);
              return (
                <TableRow key={watch.id}>
                  <TableCell className="w-full max-w-0">
                    <Link
                      href={webRoutes.watch(watch.id)}
                      className="block truncate font-medium text-foreground hover:underline"
                    >
                      {watch.name}
                    </Link>
                  </TableCell>
                  <TableCell>
                    <StatusDot label={status.label} tone={status.tone} />
                  </TableCell>
                </TableRow>
              );
            })}
          </TableBody>
        </Table>
      )}
      <ListFooter shown={items?.length ?? 0} total={feed.watch_count} noun={WATCH_NOUN} {...list} />
    </div>
  );
}
