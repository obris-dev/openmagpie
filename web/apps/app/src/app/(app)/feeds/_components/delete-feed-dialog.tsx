"use client";

import { useState } from "react";
import { useRouter } from "next/navigation";
import { RESULT, feedActions, webRoutes } from "@magpie/api-utils";
import { FeedInUseErrorSchema, type FeedView } from "@magpie/schema";
import { Button, ConfirmDialog, Dialog, formatCount, useNotification } from "@magpie/ui";

import { redirectIfUnauthenticated } from "@/app/_lib/ensure-ok";

// The refusal a feed delete gets while watches subscribe (409).
const FEED_IN_USE = "feed_in_use";

/** Delete a feed, after saying what goes with it. A feed a watch still uses
 * is refused: the dialog then names those watches instead of closing. */
export function DeleteFeedDialog({ feed, open, onClose }: { feed: FeedView; open: boolean; onClose: () => void }) {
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
      router.push(webRoutes.feeds);
      return;
    }
    const refusal = res.code === FEED_IN_USE ? FeedInUseErrorSchema.safeParse(res.body) : null;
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
      <p>
        {`Its ${formatCount(feed.source_count)} ${feed.source_count === 1 ? "source" : "sources"} and every item it has collected are deleted with it. This can't be undone.`}
      </p>
    </ConfirmDialog>
  );
}
