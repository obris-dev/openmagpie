"use client";

import { useState } from "react";
import { useRouter } from "next/navigation";
import { FAILURE, RESULT, watchActions } from "@magpie/api-utils";
import { RemoveDialog, useNotification } from "@magpie/ui";

import { ensureOk } from "@/app/_lib/ensure-ok";
import { removeNote } from "../_lib/step-forms";

/** The step a remove is asked for: its id, its name ("Step 3: Webhook"), how
 * many of its runs are waiting (null when the counts couldn't be read) and
 * whether it's the last. */
export type RemovedStep = { id: string; name: string; waiting: number | null; last: boolean };

/** Remove a step, after a yes or no. On the watch page the page re-reads and
 * the step leaving the list is the confirmation; from the step's own page
 * (`onRemoved`), which leaves, a toast says it (DESIGN.md, Toasts: a delete
 * that leaves the page). One already gone (removed elsewhere) is what was
 * asked for: no error. */
export function RemoveStepDialog({
  step,
  onClose,
  onRemoved,
}: {
  step: RemovedStep | null;
  onClose: () => void;
  /** After the remove; by default the page re-reads (the watch page). The
   * step's own page goes back to its watch instead, being gone. */
  onRemoved?: () => void;
}) {
  const router = useRouter();
  const notify = useNotification();
  const [busy, setBusy] = useState(false);

  async function remove(target: RemovedStep) {
    setBusy(true);
    const res = await watchActions.removeStep(target.id);
    setBusy(false);
    const gone = res.status === RESULT.ERROR && res.reason === FAILURE.MISSING;
    if (!gone && !ensureOk(res, notify, "Couldn't remove the step")) return;
    onClose();
    if (onRemoved) {
      notify({ title: `Removed ${target.name}` });
      onRemoved();
    } else router.refresh();
  }

  return (
    <RemoveDialog
      target={step}
      onClose={onClose}
      noun="step"
      name={(target) => target.name}
      note={(target) => removeNote(target.waiting, { last: target.last })}
      busy={busy}
      onConfirm={(target) => void remove(target)}
    />
  );
}
