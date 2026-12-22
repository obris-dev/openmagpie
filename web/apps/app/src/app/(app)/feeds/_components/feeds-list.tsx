"use client";

import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { NEW_PARAM, feedActions, webRoutes } from "@magpie/api-utils";
import type { FeedListItem, FeedListResponse } from "@magpie/schema";
import { useState } from "react";
import { EllipsisHorizontalIcon } from "@heroicons/react/20/solid";
import {
  Button,
  Dropdown,
  DropdownButton,
  DropdownItem,
  DropdownMenu,
  EmptyState,
  MetaLine,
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

import { ROW_ICON_BUTTON } from "@/app/_lib/icon-button";
import { formatInterval } from "@/app/_lib/interval";
import { activeStatus } from "@/app/_lib/status";
import { useDrawer } from "@/app/_lib/use-drawer";
import { useKeysetList } from "@/app/_lib/use-keyset-list";
import { useOpenOnLoad } from "@/app/_lib/use-open-on-load";
import { ListFooter } from "../../_components/list-footer";
import { PAGE_WIDTH, PageFrame } from "../../_components/page-frame";
import { PageHeader } from "../../_components/page-header";
import { DeleteFeedDialog } from "./delete-feed-dialog";
import { FeedDrawer } from "./feed-drawer";

/** The account's feeds, newest first: the server's first page, then more by
 * keyset. Each name links to the feed's detail. */
const FEED_NOUN = { one: "feed", many: "feeds" };

export function FeedsList({ initialPage }: { initialPage: FeedListResponse }) {
  const list = useKeysetList<FeedListItem>(initialPage, (after) => feedActions.list(after));
  const feeds = list.items ?? [];
  const drawer = useDrawer();
  // The feed a row's menu is acting on: editing it (in the drawer), or
  // deleting it (asked first).
  const [editing, setEditing] = useState<FeedListItem | null>(null);
  const [deleting, setDeleting] = useState<FeedListItem | null>(null);

  function create() {
    setEditing(null);
    drawer.show();
  }

  // Opened from Activity's guide (`?new=1`): the New feed drawer at once.
  const params = useSearchParams();
  useOpenOnLoad(params.get(NEW_PARAM) !== null, create, webRoutes.feeds);

  function edit(feed: FeedListItem) {
    setEditing(feed);
    drawer.show();
  }

  return (
    <PageFrame width={PAGE_WIDTH.LIST}>
      <PageHeader
        title="Feeds"
        description="The places Magpie polls for new posts."
        actions={
          <Button size="sm" onClick={create}>
            New feed
          </Button>
        }
      />
      {feeds.length === 0 ? (
        <EmptyState
          title="No feeds yet"
          subtitle="A feed polls the places you follow, like subreddits, Hacker News, RSS, X and YouTube."
        >
          <Button size="sm" onClick={create}>
            New feed
          </Button>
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
                <TableHeader>
                  <span className="sr-only">Actions</span>
                </TableHeader>
              </TableRow>
            </TableHead>
            <TableBody>
              {feeds.map((feed) => {
                const status = activeStatus(feed.is_active);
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
                      <MetaLine
                        className="mt-0.5 text-xs text-muted md:hidden"
                        items={[
                          {
                            key: "sources",
                            // Non-breaking: a count keeps its word.
                            content: `${formatCount(feed.source_count)}\u00a0${feed.source_count === 1 ? "source" : "sources"}`,
                          },
                          { key: "interval", content: `Every ${formatInterval(feed.poll_interval_seconds)}` },
                          {
                            key: "polled",
                            content: feed.last_polled_at ? (
                              <>
                                Polled <RelativeTime iso={feed.last_polled_at} />
                              </>
                            ) : (
                              "Not polled yet"
                            ),
                          },
                        ]}
                      />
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
                    <TableCell className="w-0">
                      <Dropdown>
                        <DropdownButton className={ROW_ICON_BUTTON}>
                          <span className="sr-only">Actions for {feed.name}</span>
                          <EllipsisHorizontalIcon aria-hidden className="size-5" />
                        </DropdownButton>
                        <DropdownMenu className="w-40">
                          <DropdownItem onClick={() => edit(feed)}>Edit</DropdownItem>
                          <DropdownItem onClick={() => setDeleting(feed)} className="text-danger">
                            Delete
                          </DropdownItem>
                        </DropdownMenu>
                      </Dropdown>
                    </TableCell>
                  </TableRow>
                );
              })}
            </TableBody>
          </Table>
          <ListFooter shown={feeds.length} noun={FEED_NOUN} {...list} />
        </div>
      )}
      {drawer.mounted && (
        <FeedDrawer
          key={drawer.key}
          feed={editing ?? undefined}
          open={drawer.open}
          onClose={drawer.close}
          afterLeave={drawer.afterLeave}
          onSaved={() => list.reload()}
          onGone={() => list.reload()}
        />
      )}
      {deleting && (
        <DeleteFeedDialog
          feed={deleting}
          open
          onClose={() => setDeleting(null)}
          onCount={() => list.reload()}
          onDeleted={() => list.reload()}
        />
      )}
    </PageFrame>
  );
}
