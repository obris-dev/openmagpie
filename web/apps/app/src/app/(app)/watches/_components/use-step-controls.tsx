"use client";

import { useEffect, useRef, useState, type ReactNode } from "react";
import { useRouter } from "next/navigation";
import { RESULT, isGone, watchActions } from "@magpie/api-utils";
import { ERROR_TOAST_MS, useNotification } from "@magpie/ui";

import { redirectIfUnauthenticated } from "@/app/_lib/ensure-ok";
import { deletedTitle } from "@/app/_lib/form-copy";
import { useDrawer } from "@/app/_lib/use-drawer";
import { MOVE_REFUSED, moveFailure, refusedSteps, reordered } from "../_lib/step-forms";
import { useUpdateWatch, useWatch } from "../_lib/watch-context";
import { RemoveStepDialog, type RemovedStep } from "./remove-step-dialog";
import { StepDrawer, type StepTarget } from "./step-drawer";

/** A step's controls, the same on the watch page and the step's own page:
 * Edit and Add (the step drawer, for `target`) and Remove (its confirm), and
 * what's mounted for them (`editors`). `onLeave` is where a page goes once
 * its step is gone (removed, or found deleted elsewhere): the step's page
 * back to its watch; left out, the page reads again. */
export function useStepControls({
  watchId,
  watchName,
  onLeave,
}: {
  watchId: string;
  watchName: string;
  onLeave?: () => void;
}): {
  open: (target: StepTarget) => void;
  remove: (step: RemovedStep) => void;
  editors: ReactNode;
} {
  const drawer = useDrawer();
  const [target, setTarget] = useState<StepTarget | null>(null);
  const [removing, setRemoving] = useState<RemovedStep | null>(null);
  const editors = (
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
  return {
    open: (next) => {
      setTarget(next);
      drawer.show();
    },
    remove: setRemoving,
    editors,
  };
}

/** Moving the watch page's steps: `move(id, rank)` shows the new order at
 * once and saves it (no toast: the order is the confirmation), then reads the
 * page again. One that doesn't save goes back, says why in an error toast,
 * and the steps it names (`refused`) are tinted for as long as the toast
 * shows. A move made while one saves waits its turn. */
export function useStepMove(): { move: (id: string, rank: number) => void; refused: ReadonlySet<string> } {
  const router = useRouter();
  const notify = useNotification();
  const watch = useWatch();
  const update = useUpdateWatch();
  const [refused, setRefused] = useState<ReadonlySet<string>>(new Set());
  // The last move's save: the next one waits for it.
  const saving = useRef<Promise<void>>(Promise.resolve());
  // The watch as the last move (or the page's last read) left it, so a move
  // queued behind another reorders that.
  const latest = useRef(watch);
  useEffect(() => {
    latest.current = watch;
  }, [watch]);
  const untint = useRef<ReturnType<typeof setTimeout> | null>(null);

  function tint(ids: string[]) {
    if (untint.current) clearTimeout(untint.current);
    setRefused(new Set(ids));
    untint.current = setTimeout(() => setRefused(new Set()), ERROR_TOAST_MS);
  }

  async function save(id: string, rank: number) {
    const before = latest.current;
    const moved = { ...before, actions: reordered(before.actions ?? [], id, rank) };
    latest.current = moved;
    update(moved);
    tint([]);
    const res = await watchActions.moveStep(id, rank);
    if (redirectIfUnauthenticated(res)) return;
    if (res.status === RESULT.ERROR) {
      latest.current = before;
      update(before);
      if (isGone(res)) {
        const number = (before.actions ?? []).findIndex((step) => step.id === id) + 1;
        notify({ title: deletedTitle(`Step ${number}`) });
      } else {
        notify({ title: MOVE_REFUSED, body: moveFailure(res), isError: true });
        tint(refusedSteps(res));
      }
    }
    // The server's order, and the counts with it.
    router.refresh();
  }

  return {
    move: (id, rank) => {
      saving.current = saving.current.then(() => save(id, rank));
    },
    refused,
  };
}
