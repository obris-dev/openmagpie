"use client";

import { useEffect, useId, useState } from "react";
import { RESULT, fieldErrors, watchActions } from "@magpie/api-utils";
import type { WatchView } from "@magpie/schema";
import { Button, Dialog, useNotification } from "@magpie/ui";

import { redirectIfUnauthenticated } from "@/app/_lib/ensure-ok";
import { AGO_DEFAULT, type AgoAmount } from "@/app/_lib/time-ago";
import { TimeAgoField } from "../../_components/time-ago-field";
import { occurredSinceProblem, occurredSinceValue } from "../_lib/occurred-since";
import { START_EARLIER, startNotice } from "../_lib/start";

/** Start a paused watch with earlier posts too: the posts its feeds already
 * have from up to a day back, then new ones (the header's "Start with
 * earlier posts…"; its plain Start judges new posts only). */
export function StartWatchDialog({
  watchId,
  open,
  onClose,
  onStarted,
  onStale,
  afterLeave,
}: {
  watchId: string;
  open: boolean;
  onClose: () => void;
  onStarted: (watch: WatchView) => void;
  /** The server said the watch changed since the page read it (a 409, as
   * when another tab started it): the page reads it again. */
  onStale: () => void;
  afterLeave?: () => void;
}) {
  const id = useId();
  const notify = useNotification();
  const formId = `${id}-form`;
  const amountId = `${id}-since`;
  const [since, setSince] = useState<AgoAmount>(AGO_DEFAULT);
  const [busy, setBusy] = useState(false);
  // The amount's problem shows from the first Start it stops on, as a
  // form's checks do, and follows edits after that; each stop moves the
  // focus to it. The server's refusal about the amount shows there too; any
  // other (the watch is running, has no steps) in the footer.
  const [tries, setTries] = useState(0);
  const [refusedSince, setRefusedSince] = useState("");
  const [refused, setRefused] = useState("");
  const problem = (tries ? occurredSinceProblem(since) : "") || refusedSince;
  useEffect(() => {
    if (tries) document.getElementById(amountId)?.focus();
  }, [tries, amountId]);

  function change(next: AgoAmount) {
    setSince(next);
    setRefusedSince("");
  }

  async function start() {
    setRefused("");
    if (occurredSinceProblem(since)) {
      setTries((count) => count + 1);
      return;
    }
    setBusy(true);
    const value = occurredSinceValue(since);
    const res = await watchActions.start(watchId, value);
    setBusy(false);
    if (redirectIfUnauthenticated(res)) return;
    if (res.status !== RESULT.OK) {
      const onField = fieldErrors(res.body).occurred_since;
      if (onField) {
        setRefusedSince(onField);
        setTries((count) => count + 1);
      } else {
        setRefused(res.message);
        if (res.status === RESULT.ERROR && res.httpStatus === 409) onStale();
      }
      return;
    }
    onStarted(res.data);
    const notice = startNotice(res.data.backfill_id, value);
    if (notice) notify(notice);
    onClose();
  }

  return (
    <Dialog
      open={open}
      onClose={busy ? () => {} : onClose}
      afterLeave={afterLeave}
      title={START_EARLIER}
      footerNote={
        refused ? (
          <p role="alert" className="text-danger">
            {refused}
          </p>
        ) : undefined
      }
      footer={
        <>
          <Button type="button" variant="outline" onClick={onClose} disabled={busy}>
            Cancel
          </Button>
          <Button type="submit" form={formId} loading={busy}>
            {busy ? "Starting…" : "Start"}
          </Button>
        </>
      }
    >
      <form
        id={formId}
        noValidate
        onSubmit={(event) => {
          event.preventDefault();
          void start();
        }}
      >
        <TimeAgoField id={amountId} value={since} onChange={change} problem={problem} autoFocus />
      </form>
    </Dialog>
  );
}
