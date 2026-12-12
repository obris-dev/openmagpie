"use client";

import { useState } from "react";
import Link from "next/link";
import { XMarkIcon } from "@heroicons/react/16/solid";
import { watchActions, webRoutes } from "@magpie/api-utils";
import {
  ConfirmDialog,
  EmptyState,
  StatusDot,
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
  formatCount,
  useNotification,
} from "@magpie/ui";

import { ensureOk } from "@/app/_lib/ensure-ok";
import { REMOVE_ICON_BUTTON } from "@/app/_lib/icon-button";
import { activeStatus } from "@/app/_lib/status";
import { useUpdateWatch, useWatch } from "../_lib/watch-context";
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
  // A change saving now. Each sends the whole feed set built from the page's
  // copy, so a second one started before the first answers would drop it:
  // adding and removing wait while one saves (a fraction of a second).
  const [saving, setSaving] = useState<"add" | "remove" | null>(null);

  async function setFeeds(ids: string[], kind: "add" | "remove", failure: string): Promise<boolean> {
    setSaving(kind);
    const res = await watchActions.patch(watch.id, { feed_ids: ids });
    setSaving(null);
    if (!ensureOk(res, notify, failure)) return false;
    update(res.data);
    return true;
  }

  // The row coming or going is the confirmation; only a failure toasts.
  async function add(feed: PickedFeed) {
    await setFeeds([...feeds.map((f) => f.id), feed.id], "add", "Couldn't add the feed");
  }

  async function remove(feed: PickedFeed) {
    const ids = feeds.filter((f) => f.id !== feed.id).map((f) => f.id);
    if (await setFeeds(ids, "remove", "Couldn't remove the feed")) setRemoving(null);
  }

  // One place to add a feed, above the list (or above its empty state).
  const addFeed = (
    <div className="mb-4">
      <AddFeedMenu picked={feeds} onPick={(feed) => void add(feed)} disabled={saving !== null} />
    </div>
  );
  const confirm = (
    <ConfirmDialog
      open={removing !== null}
      onClose={() => setRemoving(null)}
      title={removing ? `Remove ${removing.name} from this watch?` : ""}
      confirmLabel="Remove feed"
      busyLabel="Removing…"
      busy={saving === "remove"}
      onConfirm={() => removing && void remove(removing)}
    >
      <p>New posts from it stop reaching this watch. Adding it back starts from then.</p>
    </ConfirmDialog>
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
                    disabled={saving !== null}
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
