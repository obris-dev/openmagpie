"use client";

import { useState } from "react";
import { useRouter } from "next/navigation";
import { RESULT, watchActions } from "@magpie/api-utils";
import { ConfirmDialog, useNotification } from "@magpie/ui";

import { redirectIfUnauthenticated } from "@/app/_lib/ensure-ok";
import { removeNote } from "../_lib/step-forms";

/** The step a remove is asked for: its id, its name ("Step 3: Webhook"), how
 * many of its runs are waiting (null when the counts couldn't be read) and
 * whether it's the last. */
export type RemovedStep = { id: string; name: string; waiting: number | null; last: boolean };

/** Remove a step, after a yes or no, then re-read the page. */
export function RemoveStepDialog({ step, onClose }: { step: RemovedStep | null; onClose: () => void }) {
  const router = useRouter();
  const notify = useNotification();
  const [busy, setBusy] = useState(false);

  async function remove(target: RemovedStep) {
    setBusy(true);
    const res = await watchActions.removeStep(target.id);
    setBusy(false);
    if (redirectIfUnauthenticated(res)) return;
    if (res.status !== RESULT.OK) {
      notify({ title: "Couldn't remove the step", body: res.message, isError: true });
      return;
    }
    // The step leaving the list is the confirmation.
    onClose();
    router.refresh();
  }

  return (
    <ConfirmDialog
      open={step !== null}
      onClose={onClose}
      title={step ? `Remove ${step.name}?` : ""}
      confirmLabel="Remove step"
      busyLabel="Removing…"
      busy={busy}
      onConfirm={() => step && void remove(step)}
    >
      {step && <p>{removeNote(step.waiting, { last: step.last })}</p>}
    </ConfirmDialog>
  );
}
