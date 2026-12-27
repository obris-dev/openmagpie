"use client";

import { useId, useState } from "react";
import { RESULT, feedActions, fieldErrors, type ApiResult } from "@magpie/api-utils";
import type { FeedView } from "@magpie/schema";
import { Button, Drawer, FormActions, useNotification } from "@magpie/ui";

import { redirectIfUnauthenticated } from "@/app/_lib/ensure-ok";
import { COLLECT_FROM, fromChoice, fromProblems, seekValue, type FromChoice } from "../_lib/collect-from";
import { RESYNC_BUTTON, RESYNC_LABEL, resumeNotice, tally } from "../_lib/resync";
import { CollectFromField } from "./collect-from-field";

/** What's resyncing: a feed's sources, all of them (no `ids`) or some, and
 * how to name them ("r/selfhosted", "3 sources", `allSourcesDisplay`). */
export type SeekTarget = { feedId: string; ids?: string[]; display: string };

/** Resync sources from a time: the next poll collects posts from then on.
 * Going back collects posts again (ones already collected aren't
 * duplicated); going forward skips what was posted in between. With
 * `resume`, a paused feed is resumed in the same step ("Resume and
 * resync"), and `onResumed` gets the feed as it now is. */
export function SeekDrawer({
  target,
  retentionDays,
  open,
  onClose,
  afterLeave,
  resume = false,
  onResumed,
  onStale,
}: {
  target: SeekTarget;
  /** How long the feed keeps items: the furthest back a resync can go. */
  retentionDays: number;
  open: boolean;
  onClose: () => void;
  afterLeave: () => void;
  resume?: boolean;
  onResumed?: (feed: FeedView) => void;
  /** The server said the feed changed since the page read it (a 409, as
   * when another tab paused it): the page reads it again. */
  onStale: () => void;
}) {
  const id = useId();
  const notify = useNotification();
  // The clock as the drawer opened: the bounds a chosen time is checked against.
  const [openedAt] = useState(() => Date.now());
  const [choice, setChoice] = useState<FromChoice>(() => fromChoice(COLLECT_FROM.TODAY, openedAt, retentionDays));
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  // A typed time that can't be read is one of these, so Resync waits on them
  // alone; the value sent is worked out at the click (`seekValue`).
  const problems = fromProblems(choice, retentionDays, openedAt);

  // Whether the request went through; if not, the refusal is shown, a
  // refused time under the field it was sent as (e.g. older than the feed
  // keeps items).
  function landed<T>(res: ApiResult<T>, field: string): res is Extract<ApiResult<T>, { status: typeof RESULT.OK }> {
    setBusy(false);
    if (redirectIfUnauthenticated(res)) return false;
    if (res.status === RESULT.OK) return true;
    setError(fieldErrors(res.body)[field] ?? res.message);
    if (res.httpStatus === 409) onStale();
    return false;
  }

  async function resync() {
    const value = seekValue(choice);
    setBusy(true);
    setError("");
    // One request for every source in the target.
    if (resume) {
      const res = await feedActions.resume(target.feedId, value);
      if (!landed(res, "resync_from")) return;
      // The resume shows on the page (Resume becomes Pause), as a watch's
      // start does: no toast, unless its sources weren't moved.
      onResumed?.(res.data);
      const notice = resumeNotice(res.data.resynced_to, value);
      if (notice) notify(notice);
    } else {
      const res = await feedActions.seekFeed(target.feedId, value, { ids: target.ids });
      if (!landed(res, "to")) return;
      // A resync's tally isn't on the page, so it's toasted.
      notify({ title: "Resyncing", body: tally(res.data) });
    }
    onClose();
  }

  const subject = target.display;
  return (
    <Drawer
      open={open}
      onClose={busy ? () => {} : onClose}
      afterLeave={afterLeave}
      width="md"
      title={resume ? RESYNC_LABEL.RESUME_AND_RESYNC : RESYNC_LABEL.RESYNC}
      description={`For ${subject}`}
      footer={
        <FormActions>
          <Button variant="outline" onClick={onClose} disabled={busy}>
            Cancel
          </Button>
          <Button loading={busy} disabled={Boolean(problems.ago || problems.at)} onClick={() => void resync()}>
            {RESYNC_BUTTON[resume ? "RESUME_AND_RESYNC" : "RESYNC"][busy ? "busy" : "idle"]}
          </Button>
        </FormActions>
      }
    >
      <div className="space-y-4">
        <CollectFromField
          label="Resync from"
          choice={choice}
          onChange={(next) => {
            setChoice(next);
            setError("");
          }}
          retentionDays={retentionDays}
          openedAt={openedAt}
          problems={problems}
          idPrefix={id}
        />
        <p className="text-sm text-muted">
          The next poll collects posts from this time on. Going back collects posts again; ones already collected
          aren&apos;t duplicated. Going forward skips what was posted in between.
        </p>
        {error && (
          <p role="alert" className="text-sm text-danger">
            {error}
          </p>
        )}
      </div>
    </Drawer>
  );
}
