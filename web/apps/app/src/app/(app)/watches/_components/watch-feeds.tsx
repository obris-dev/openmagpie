"use client";

import Link from "next/link";
import { webRoutes } from "@magpie/api-utils";
import {
  EmptyState,
  StatusDot,
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
  formatCount,
} from "@magpie/ui";

import { activeStatus } from "@/app/_lib/status";
import { useWatch } from "../_lib/watch-context";

/** The Feeds tab: the feeds the watch reads, each linking to its feed and its
 * source count to the feed's Sources tab. They arrive with the watch (bounded
 * by the server's cap on a watch's feeds), so the tab never pages or re-reads. */
export function WatchFeeds() {
  const watch = useWatch();
  const feeds = watch.feeds ?? [];

  if (feeds.length === 0) {
    return <EmptyState title="No feeds yet" />;
  }

  return (
    <Table>
      <TableHead>
        <TableRow>
          {/* No top padding: the header labels sit 16px under the tab bar,
              level with the Details column's first label. */}
          <TableHeader className="pt-0">Feed</TableHeader>
          <TableHeader className="hidden pt-0 md:table-cell">Sources</TableHeader>
          <TableHeader className="pt-0">Status</TableHeader>
        </TableRow>
      </TableHead>
      <TableBody>
        {feeds.map((feed) => {
          const status = activeStatus(feed.is_active);
          const sources = `${formatCount(feed.source_count)} ${feed.source_count === 1 ? "source" : "sources"}`;
          return (
            <TableRow key={feed.id}>
              <TableCell className="w-full max-w-0">
                <Link href={webRoutes.feed(feed.id)} className="block truncate font-medium text-foreground hover:underline">
                  {feed.name}
                </Link>
                {/* Below md the Sources column folds into this line. */}
                <p className="mt-0.5 text-xs md:hidden">
                  <Link href={webRoutes.feedSources(feed.id)} className="text-accent hover:underline">
                    {sources}
                  </Link>
                </p>
              </TableCell>
              <TableCell className="hidden tabular-nums md:table-cell">
                <Link href={webRoutes.feedSources(feed.id)} className="text-accent hover:underline">
                  {formatCount(feed.source_count)}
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
  );
}
