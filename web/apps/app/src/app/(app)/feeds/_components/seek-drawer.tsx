"use client";

import { feedActions } from "@magpie/api-utils";
import { useNotification } from "@magpie/ui";

import { RESYNC_BUTTON, RESYNC_LABEL } from "../_lib/resync";
import { ResyncDrawer } from "./resync-drawer";

/** What's resyncing: a feed's sources, all of them (no `ids`) or some, and
 * how to name them ("r/selfhosted", "3 sources", `allSourcesDisplay`). */
export type SeekTarget = { feedId: string; ids?: string[]; display: string };

/** Resync a running feed's sources from a time: the next poll collects posts
 * from then on. Going back collects posts again (ones already collected
 * aren't duplicated); going forward skips what was posted in between. */
export function SeekDrawer({
  target,
  ...drawer
}: {
  target: SeekTarget;
  retentionDays: number;
  open: boolean;
  onClose: () => void;
  afterLeave: () => void;
  onStale: () => void;
}) {
  const notify = useNotification();
  return (
    <ResyncDrawer
      {...drawer}
      title={RESYNC_LABEL.RESYNC}
      button={RESYNC_BUTTON.RESYNC}
      display={target.display}
      field="to"
      // One request for every source in the target.
      send={(value) => feedActions.seekFeed(target.feedId, value, { ids: target.ids })}
      // A resync doesn't show on the page, so it's toasted.
      onSent={() => notify({ title: "Resyncing" })}
    />
  );
}
