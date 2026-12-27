"use client";

import { feedActions } from "@magpie/api-utils";
import type { FeedView } from "@magpie/schema";
import { useNotification } from "@magpie/ui";

import { RESYNC_BUTTON, RESYNC_LABEL, resumeNotice } from "../_lib/resync";
import { ResyncDrawer } from "./resync-drawer";

/** Resume a paused feed and resync every source from a time, in one step:
 * `onResumed` gets the feed as it now is. */
export function ResumeResyncDrawer({
  feedId,
  display,
  onResumed,
  ...drawer
}: {
  feedId: string;
  /** Its sources, as the drawer names them (`allSourcesDisplay`). */
  display: string;
  onResumed: (feed: FeedView) => void;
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
      title={RESYNC_LABEL.RESUME_AND_RESYNC}
      button={RESYNC_BUTTON.RESUME_AND_RESYNC}
      display={display}
      field="resync_from"
      send={(value) => feedActions.resume(feedId, value)}
      onSent={(resumed, value) => {
        // The resume shows on the page (Resume becomes Pause), as a watch's
        // start does: no toast, unless its sources weren't moved.
        onResumed(resumed);
        const notice = resumeNotice(resumed.resynced_to, value);
        if (notice) notify(notice);
      }}
    />
  );
}
