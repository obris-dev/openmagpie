"use client";

import { useEffect, useEffectEvent, useState } from "react";
import { useRouter } from "next/navigation";
import { RESULT, feedActions, webRoutes } from "@magpie/api-utils";
import { FeedInUseResponseSchema, type FeedListItem } from "@magpie/schema";
import { Button, DeleteQuestion, Dialog, Skeleton, formatCount, useNotification } from "@magpie/ui";

import { LinkButton } from "@/app/_components/link-button";
import { redirectIfUnauthenticated } from "@/app/_lib/ensure-ok";

// The refusal's code, from the contract (its `error` literal).
const FEED_IN_USE = FeedInUseResponseSchema.shape.error.unwrap().value;

/** How long the dialog waits for the watch count before opening without it
 * (on a skeleton): a read that lands sooner opens straight on its answer, so
 * a fast one never flashes a loading state. */
const OPEN_WITHOUT_COUNT_MS = 200;

/** Delete a feed, after a yes or no (the `DeleteQuestion`). A feed watches
 * read can't be deleted, so the dialog opens straight on "in use": how many,
 * and a link to the feed's Watches tab, which lists them. The count the page
 * holds can be stale (a watch changed in another tab, a page restored by
 * Back), so opening reads it again first and hands it to `onCount`, which
 * updates the page. A refusal from the server (a watch subscribed in between)
 * does the same. One `Dialog` throughout, so loading, the confirm and "in
 * use" change in place. */
export function DeleteFeedDialog({
  feed,
  open,
  onClose,
  onCount,
  onDeleted,
}: {
  feed: FeedListItem;
  open: boolean;
  onClose: () => void;
  /** The feed's current watch count, read when the dialog opens or from a
   * refusal, so the page can show it. */
  onCount: (watchCount: number) => void;
  /** After the delete; by default, back to the Feeds list. */
  onDeleted?: () => void;
}) {
  const router = useRouter();
  const notify = useNotification();
  const [busy, setBusy] = useState(false);
  // The watch count read for this opening; null until it lands.
  const [watchCount, setWatchCount] = useState<number | null>(null);
  // The read has taken long enough that the dialog opens without it.
  const [slow, setSlow] = useState(false);
  // A new opening starts from nothing. Reset here, on the way in, not on
  // close, so the closing fade keeps what it showed.
  const [wasOpen, setWasOpen] = useState(open);
  if (open !== wasOpen) {
    setWasOpen(open);
    if (open) {
      setWatchCount(null);
      setSlow(false);
    }
  }

  const counted = useEffectEvent((count: number) => {
    setWatchCount(count);
    if (count !== feed.watch_count) onCount(count);
  });

  useEffect(() => {
    if (!open) return;
    let superseded = false;
    const timer = setTimeout(() => setSlow(true), OPEN_WITHOUT_COUNT_MS);
    async function check() {
      const res = await feedActions.get(feed.id);
      if (superseded || redirectIfUnauthenticated(res)) return;
      // A read that fails falls back to the page's count; the delete still
      // asks the server, which refuses a feed in use.
      counted(res.status === RESULT.OK ? res.data.watch_count : feed.watch_count);
    }
    void check();
    return () => {
      superseded = true;
      clearTimeout(timer);
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps -- read once per opening, not when the page's count changes
  }, [open, feed.id]);

  async function remove() {
    setBusy(true);
    const res = await feedActions.remove(feed.id);
    setBusy(false);
    if (redirectIfUnauthenticated(res)) return;
    if (res.status === RESULT.OK) {
      notify({ title: `Deleted ${feed.name}` });
      if (onDeleted) {
        onClose();
        onDeleted();
      } else router.push(webRoutes.feeds);
      return;
    }
    const refusal = res.code === FEED_IN_USE ? FeedInUseResponseSchema.safeParse(res.body) : null;
    if (refusal?.success) {
      // A refusal means at least one watch, whatever an older API's body says.
      const count = Math.max(refusal.data.watch_count ?? 0, refusal.data.watches?.length ?? 0, 1);
      setWatchCount(count);
      onCount(count);
      return;
    }
    notify({ title: "Couldn't delete the feed", body: res.message, isError: true });
  }

  const shown = open && (watchCount !== null || slow);
  const inUse = watchCount !== null && watchCount > 0;
  const close = busy ? () => {} : onClose;

  return (
    <Dialog
      open={shown}
      onClose={close}
      title={inUse ? "This feed is in use" : "Delete feed"}
      footer={
        inUse ? (
          <>
            <Button variant="outline" onClick={onClose}>
              Close
            </Button>
            <LinkButton href={webRoutes.feedWatches(feed.id)} onClick={onClose}>
              See its watches
            </LinkButton>
          </>
        ) : (
          <>
            <Button variant="outline" onClick={onClose} disabled={busy}>
              Cancel
            </Button>
            {/* Only once the count says the feed is free: while it loads, the
                answer may still be "in use", which has no Delete. */}
            {watchCount !== null && (
              <Button variant="danger" loading={busy} onClick={() => void remove()}>
                {busy ? "Deleting…" : "Delete"}
              </Button>
            )}
          </>
        )
      }
    >
      <div className="text-sm text-foreground">
        {watchCount === null ? (
          <div className="space-y-2 py-0.5" role="status">
            <span className="sr-only">Checking whether watches use this feed…</span>
            <Skeleton className="h-4 w-full" />
            <Skeleton className="h-4 w-1/2" />
          </div>
        ) : inUse ? (
          <p>
            <strong className="font-semibold">{feed.name}</strong> is used by{" "}
            {watchCount === 1 ? "a watch" : `${formatCount(watchCount)} watches`}. Remove it from{" "}
            {watchCount === 1 ? "that watch" : "them"}, then delete it.
          </p>
        ) : (
          <DeleteQuestion name={feed.name} />
        )}
      </div>
    </Dialog>
  );
}
