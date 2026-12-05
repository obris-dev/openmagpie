"use client";

import Link from "next/link";
import { feedActions, webRoutes } from "@magpie/api-utils";
import type { FeedListItem, FeedListResponse } from "@magpie/schema";
import {
  EmptyState,
  RelativeTime,
  StatusDot,
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
  formatCount,
} from "@magpie/ui";

import { LinkButton } from "@/app/_components/link-button";
import { useKeysetList } from "@/app/_lib/use-keyset-list";
import { ListFooter } from "../../_components/list-footer";
import { PageFrame } from "../../_components/page-frame";
import { PageHeader } from "../../_components/page-header";
import { formatInterval } from "../_lib/format";
import { feedStatus } from "../_lib/status";

/** The account's feeds, newest first: the server's first page, then more by
 * keyset. Each name links to the feed's detail. */
const FEED_NOUN = { one: "feed", many: "feeds" };

export function FeedsList({ initialPage }: { initialPage: FeedListResponse }) {
  const list = useKeysetList<FeedListItem>(initialPage, (after) => feedActions.list(after));
  const feeds = list.items ?? [];

  return (
    <PageFrame>
      <PageHeader
        title="Feeds"
        description="The places Magpie polls for new posts."
        actions={
          <LinkButton href={webRoutes.feedNew} size="sm">
            New feed
          </LinkButton>
        }
      />
      {feeds.length === 0 ? (
        <EmptyState
          title="No feeds yet"
          subtitle="A feed polls the places you follow, like subreddits, Hacker News, RSS, X and YouTube."
        >
          <LinkButton href={webRoutes.feedNew} size="sm">
            New feed
          </LinkButton>
        </EmptyState>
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
                          {formatCount(feed.source_count)} {feed.source_count === 1 ? "source" : "sources"}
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
                    <TableCell className="hidden tabular-nums md:table-cell">{formatCount(feed.source_count)}</TableCell>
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
          <ListFooter shown={feeds.length} noun={FEED_NOUN} {...list} />
        </div>
      )}
    </PageFrame>
  );
}
