"use client";

import { useRef, useState } from "react";
import Link from "next/link";
import { XMarkIcon } from "@heroicons/react/16/solid";
import { RESULT, watchActions, webRoutes } from "@magpie/api-utils";
import {
  EmptyState,
  StatusDot,
  RemoveDialog,
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
  formatCount,
  useNotification,
} from "@magpie/ui";

import { redirectIfUnauthenticated } from "@/app/_lib/ensure-ok";
import { REMOVE_ICON_BUTTON } from "@/app/_lib/icon-button";
import { activeStatus } from "@/app/_lib/status";
import { useUpdateWatch, useWatch } from "../_lib/watch-context";
import { WATCH_MAX_FEEDS, refusalLine, withFeed, withoutFeed } from "../_lib/watch-feeds";
import { AddFeedMenu, type PickedFeed } from "./add-feed-menu";

/** The Feeds tab: the feeds the watch reads, each linking to its feed and its
 * source count to the feed's Sources tab, with "Add a feed" (a searchable
 * menu) and a remove on each. They arrive with the watch (bounded by the server's cap
 * on a watch's feeds), so the tab never pages or re-reads; a change answers
 * with the watch. A feed added starts from now; one removed stops. */
export function WatchFeeds() {
  const watch = useWatch();
  const update = useUpdateWatch();
  const notify = useNotification();
  const feeds = watch.feeds ?? [];
  const [removing, setRemoving] = useState<PickedFeed | null>(null);
  const [removeBusy, setRemoveBusy] = useState(false);
  // Each change sends the whole feed set. Changes made before the last one
  // answers queue behind it and build on its answer, so none drops another,
  // and nothing is switched off while one saves (a control switched off
  // under the keyboard loses its focus). `pending` counts the queue; with
  // none, a change builds on the page's copy.
  const queue = useRef<Promise<unknown>>(Promise.resolve());
  const pending = useRef(0);
  const latest = useRef<string[]>([]);

  function change(next: (ids: string[]) => string[], failure: string): Promise<boolean> {
    const from = pending.current === 0 ? feeds.map((f) => f.id) : null;
    pending.current += 1;
    const before = queue.current;
    const run = (async () => {
      await before;
      const base = from ?? latest.current;
      const res = await watchActions.patch(watch.id, { feed_ids: next(base) });
      pending.current -= 1;
      latest.current = res.status === RESULT.OK ? (res.data.feed_ids ?? next(base)) : base;
      if (redirectIfUnauthenticated(res)) return false;
      if (res.status !== RESULT.OK) {
        // A refusal says why under its field (a feed gone, past the cap),
        // which the toast shows rather than the generic line.
        notify({ title: failure, body: refusalLine(res.body, res.message), isError: true });
        return false;
      }
      update(res.data);
      return true;
    })();
    queue.current = run;
    return run;
  }

  // The row coming or going is the confirmation; only a failure toasts.
  async function add(feed: PickedFeed) {
    await change((ids) => withFeed(ids, feed.id), "Couldn't add the feed");
  }

  async function remove(feed: PickedFeed) {
    setRemoveBusy(true);
    const removed = await change((ids) => withoutFeed(ids, feed.id), "Couldn't remove the feed");
    setRemoveBusy(false);
    if (removed) setRemoving(null);
  }

  // One place to add a feed, above the list (or above its empty state); at
  // the cap, the line that says so instead.
  const addFeed = (
    <div className="mb-4">
      {feeds.length >= WATCH_MAX_FEEDS ? (
        <p className="text-sm text-muted">At most {WATCH_MAX_FEEDS} feeds</p>
      ) : (
        <AddFeedMenu picked={feeds} onPick={(feed) => void add(feed)} />
      )}
    </div>
  );
  const confirm = (
    <RemoveDialog
      target={removing}
      onClose={() => setRemoving(null)}
      noun="feed"
      name={(feed) => feed.name}
      from=" from this watch"
      note={() => "New posts from it stop reaching this watch. Adding it back starts from then."}
      busy={removeBusy}
      onConfirm={(feed) => void remove(feed)}
    />
  );

  if (feeds.length === 0) {
    return (
      <>
        {addFeed}
        <EmptyState title="No feeds yet" />
        {confirm}
      </>
    );
  }

  return (
    <>
      {addFeed}
      <Table>
        <TableHead>
          <TableRow>
            {/* No top padding: the header labels sit 16px under the tab bar,
                level with the Details column's first label. */}
            <TableHeader className="pt-0">Feed</TableHeader>
            <TableHeader className="hidden pt-0 md:table-cell">Sources</TableHeader>
            <TableHeader className="pt-0">Status</TableHeader>
            <TableHeader className="pt-0">
              <span className="sr-only">Remove</span>
            </TableHeader>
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
                <TableCell className="w-0 text-right">
                  <button
                    type="button"
                    aria-label={`Remove ${feed.name} from this watch`}
                    onClick={() => setRemoving({ id: feed.id, name: feed.name })}
                    className={REMOVE_ICON_BUTTON}
                  >
                    <XMarkIcon aria-hidden className="size-4" />
                  </button>
                </TableCell>
              </TableRow>
            );
          })}
        </TableBody>
      </Table>
      {confirm}
    </>
  );
}
