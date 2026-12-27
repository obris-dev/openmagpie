"use client";

import { useId, useState } from "react";
import { RESULT, feedActions, fieldErrors } from "@magpie/api-utils";
import { Button, Drawer, FormActions, useNotification } from "@magpie/ui";

import { redirectIfUnauthenticated } from "@/app/_lib/ensure-ok";
import { COLLECT_FROM, fromChoice, fromProblems, seekValue, type FromChoice } from "../_lib/collect-from";
import { RESYNC_BUTTON, RESYNC_LABEL, tally } from "../_lib/resync";
import { CollectFromField } from "./collect-from-field";

/** What's resyncing: a feed's sources, all of them (no `ids`) or some, and
 * how to name them ("r/selfhosted", "3 sources", `allSourcesDisplay`). */
export type SeekTarget = { feedId: string; ids?: string[]; display: string };

/** Resync sources from a time: the next poll collects posts from then on.
 * Going back collects posts again (ones already collected aren't
 * duplicated); going forward skips what was posted in between. With
 * `resume`, a paused feed is resumed in the same step ("Resume and
 * resync"), and `onResumed` runs once it has. */
export function SeekDrawer({
  target,
  retentionDays,
  open,
  onClose,
  afterLeave,
  resume = false,
  onResumed,
}: {
  target: SeekTarget;
  /** How long the feed keeps items: the furthest back a resync can go. */
  retentionDays: number;
  open: boolean;
  onClose: () => void;
  afterLeave: () => void;
  resume?: boolean;
  onResumed?: () => void;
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

  async function resync() {
    const value = seekValue(choice);
    setBusy(true);
    setError("");
    // One request for every source in the target.
    const res = await feedActions.seekFeed(target.feedId, value, resume ? { resume: true } : { ids: target.ids });
    setBusy(false);
    if (redirectIfUnauthenticated(res)) return;
    if (res.status !== RESULT.OK) {
      // A refused time is keyed under `to` (e.g. older than the feed keeps items).
      setError(fieldErrors(res.body).to ?? res.message);
      return;
    }
    // A resume shows on the page (Resume becomes Pause), as a watch's start
    // does: no toast. A resync's tally isn't on the page, so it's toasted.
    if (resume) onResumed?.();
    else notify({ title: "Resyncing", body: tally(res.data) });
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
