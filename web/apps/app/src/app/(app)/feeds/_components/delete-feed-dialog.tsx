"use client";

import { useState } from "react";
import { useRouter } from "next/navigation";
import { RESULT, feedActions, webRoutes } from "@magpie/api-utils";
import { FeedInUseResponseSchema, type FeedListItem } from "@magpie/schema";
import { Button, ConfirmDialog, Dialog, formatCount, useNotification } from "@magpie/ui";

import { redirectIfUnauthenticated } from "@/app/_lib/ensure-ok";

// The refusal a feed delete gets while watches subscribe (409).
// The refusal's code, from the contract (its `error` literal).
const FEED_IN_USE = FeedInUseResponseSchema.shape.error.unwrap().value;

/** Delete a feed, after saying what goes with it. A feed a watch still uses
 * is refused: the dialog then names those watches instead of closing. */
export function DeleteFeedDialog({
  feed,
  open,
  onClose,
  onDeleted,
}: {
  feed: FeedListItem;
  open: boolean;
  onClose: () => void;
  /** After the delete; by default, back to the Feeds list. */
  onDeleted?: () => void;
}) {
  const router = useRouter();
  const notify = useNotification();
  const [busy, setBusy] = useState(false);
  const [usedBy, setUsedBy] = useState<{ id: string; name: string }[] | null>(null);

  function close() {
    setUsedBy(null);
    onClose();
  }

  async function remove() {
    setBusy(true);
    const res = await feedActions.remove(feed.id);
    setBusy(false);
    if (redirectIfUnauthenticated(res)) return;
    if (res.status === RESULT.OK) {
      notify({ title: `Deleted ${feed.name}` });
      if (onDeleted) {
        close();
        onDeleted();
      } else router.push(webRoutes.feeds);
      return;
    }
    const refusal = res.code === FEED_IN_USE ? FeedInUseResponseSchema.safeParse(res.body) : null;
    if (refusal?.success) {
      setUsedBy(refusal.data.watches ?? []);
      return;
    }
    notify({ title: "Couldn't delete the feed", body: res.message, isError: true });
  }

  if (usedBy) {
    return (
      <Dialog
        open={open}
        onClose={close}
        title="This feed is in use"
        footer={
          <Button variant="outline" onClick={close}>
            Close
          </Button>
        }
      >
        <div className="space-y-3 text-sm text-foreground">
          <p>
            {usedBy.length === 1 ? "A watch reads" : `${formatCount(usedBy.length)} watches read`} this feed. Remove the
            feed from {usedBy.length === 1 ? "it" : "them"} first, then delete it.
          </p>
          <ul className="list-disc space-y-1 pl-5">
            {usedBy.map((watch) => (
              <li key={watch.id}>
                {watch.name} <code className="font-mono text-xs text-muted">magpie watch edit {watch.id}</code>
              </li>
            ))}
          </ul>
        </div>
      </Dialog>
    );
  }

  return (
    <ConfirmDialog
      open={open}
      onClose={close}
      title={`Delete ${feed.name}?`}
      confirmLabel="Delete"
      busyLabel="Deleting…"
      busy={busy}
      onConfirm={() => void remove()}
    >
      <p>Its sources and collected items are deleted too. This can&apos;t be undone.</p>
    </ConfirmDialog>
  );
}
