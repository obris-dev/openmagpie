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

/** Remove a step, after a yes or no, then re-read the page. One already
 * gone (removed elsewhere) is what was asked for: the dialog closes and the
 * page catches up, no error. */
export function RemoveStepDialog({ step, onClose }: { step: RemovedStep | null; onClose: () => void }) {
  const router = useRouter();
  const notify = useNotification();
  const [busy, setBusy] = useState(false);

  async function remove(target: RemovedStep) {
    setBusy(true);
    const res = await watchActions.removeStep(target.id);
    setBusy(false);
    const gone = res.status === RESULT.ERROR && res.reason === FAILURE.MISSING;
    if (!gone && !ensureOk(res, notify, "Couldn't remove the step")) return;
    // The step leaving the list is the confirmation.
    onClose();
    router.refresh();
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
