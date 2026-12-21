"use client";

import { useState } from "react";

import { useDrawer } from "@/app/_lib/use-drawer";
import { RemoveStepDialog, type RemovedStep } from "./remove-step-dialog";
import { StepDrawer, type StepTarget } from "./step-drawer";

/** A step's controls, the same on the watch page and the step's own page:
 * Edit and, on the watch page, Add (the step drawer, for `target`) and
 * Remove (its confirm), shown by `StepEditors`. `onLeave` is where a page
 * goes once its step is gone (removed, or found deleted elsewhere): the
 * step's page back to its watch; left out, the page reads again. */
export function useStepControls({
  watchId,
  watchName,
  onLeave,
}: {
  watchId: string;
  watchName: string;
  onLeave?: () => void;
}) {
  const drawer = useDrawer();
  const [target, setTarget] = useState<StepTarget | null>(null);
  const [removing, setRemoving] = useState<RemovedStep | null>(null);
  return {
    watchId,
    watchName,
    onLeave,
    drawer,
    target,
    removing,
    setRemoving,
    open: (next: StepTarget) => {
      setTarget(next);
      drawer.show();
    },
    remove: (step: RemovedStep) => setRemoving(step),
  };
}

export type StepControls = ReturnType<typeof useStepControls>;

/** What a step's controls open: the step drawer, mounted while it's used, and
 * the remove confirm. */
export function StepEditors({ controls }: { controls: StepControls }) {
  const { watchId, watchName, onLeave, drawer, target, removing, setRemoving } = controls;
  return (
    <>
      {drawer.mounted && target && (
        <StepDrawer
          key={drawer.key}
          watchId={watchId}
          watchName={watchName}
          target={target}
          open={drawer.open}
          onClose={drawer.close}
          afterLeave={drawer.afterLeave}
          onGone={onLeave}
        />
      )}
      <RemoveStepDialog step={removing} onClose={() => setRemoving(null)} onRemoved={onLeave} />
    </>
  );
}
