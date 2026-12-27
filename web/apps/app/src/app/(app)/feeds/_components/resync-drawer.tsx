"use client";

import { useId, useState } from "react";
import { RESULT, fieldErrors, type ApiResult } from "@magpie/api-utils";
import { Button, Drawer, FormActions } from "@magpie/ui";

import { redirectIfUnauthenticated } from "@/app/_lib/ensure-ok";
import { COLLECT_FROM, fromChoice, fromProblems, seekValue, type FromChoice } from "../_lib/collect-from";
import { CollectFromField } from "./collect-from-field";

/** The drawer every resync is picked in: a time to collect posts from, and
 * the request that sends it (`send`). A refused time shows under the field
 * it was sent as (`field`); a 409 (the feed changed since the page read it)
 * also calls `onStale`; an answer goes to `onSent`, then the drawer closes. */
export function ResyncDrawer<T>({
  title,
  button,
  display,
  field,
  send,
  onSent,
  onStale,
  retentionDays,
  open,
  onClose,
  afterLeave,
}: {
  title: string;
  button: { idle: string; busy: string };
  /** What's resyncing, as the drawer names it ("r/selfhosted", "all 3 sources"). */
  display: string;
  field: string;
  send: (value: string) => Promise<ApiResult<T>>;
  onSent: (data: T, value: string) => void;
  /** The server said the feed changed since the page read it (a 409, as
   * when another tab paused it): the page reads it again. */
  onStale: () => void;
  /** How long the feed keeps items: the furthest back a resync can go. */
  retentionDays: number;
  open: boolean;
  onClose: () => void;
  afterLeave: () => void;
}) {
  const id = useId();
  // The clock as the drawer opened: the bounds a chosen time is checked against.
  const [openedAt] = useState(() => Date.now());
  const [choice, setChoice] = useState<FromChoice>(() => fromChoice(COLLECT_FROM.TODAY, openedAt, retentionDays));
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  // A typed time that can't be read is one of these, so the button waits on
  // them alone; the value sent is worked out at the click (`seekValue`).
  const problems = fromProblems(choice, retentionDays, openedAt);

  async function submit() {
    const value = seekValue(choice);
    setBusy(true);
    setError("");
    const res = await send(value);
    setBusy(false);
    if (redirectIfUnauthenticated(res)) return;
    if (res.status !== RESULT.OK) {
      setError(fieldErrors(res.body)[field] ?? res.message);
      if (res.httpStatus === 409) onStale();
      return;
    }
    onSent(res.data, value);
    onClose();
  }

  return (
    <Drawer
      open={open}
      onClose={busy ? () => {} : onClose}
      afterLeave={afterLeave}
      width="md"
      title={title}
      description={`For ${display}`}
      footer={
        <FormActions>
          <Button variant="outline" onClick={onClose} disabled={busy}>
            Cancel
          </Button>
          <Button loading={busy} disabled={Boolean(problems.ago || problems.at)} onClick={() => void submit()}>
            {busy ? button.busy : button.idle}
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
