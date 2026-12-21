"use client";

import { useRef, useState } from "react";
import { useRouter } from "next/navigation";
import { FAILURE, RESULT, isGone, watchActions } from "@magpie/api-utils";
import { useNotification } from "@magpie/ui";

import { redirectIfUnauthenticated } from "@/app/_lib/ensure-ok";
import { deletedTitle } from "@/app/_lib/form-copy";
import { MOVE_REFUSED, moveRefusal, refusedSteps, shownSteps, withoutFailed, type PendingMove } from "./step-forms";
import { stepLabel, stepName, stepTitle, type StepWire } from "./steps";
import { useWatch } from "./watch-context";

const NONE: ReadonlySet<string> = new Set();

/** Moving the watch page's steps. The page's watch (its last read) stays the
 * order the server has; the moves made since are laid over it (`steps`, what
 * the list shows), so a move shows at once, and one made while another saves
 * counts from the order on screen. The saves go one at a time, in turn, each
 * saying where its step was (a step moved elsewhere meanwhile, by another
 * tab, is refused rather than sent somewhere it wasn't dropped); once the
 * last is answered the page reads again, and that read takes over from the
 * moves it has. One that doesn't save goes back with the moves made over it,
 * says why in an error toast, and the steps in its way (`refused`) are tinted
 * until the toast closes. No toast for a move that saves: the order is the
 * confirmation, and `said` tells a screen reader where the step went. */
export function useStepMove(): {
  steps: StepWire[];
  move: (id: string, rank: number) => void;
  refused: ReadonlySet<string>;
  said: string;
} {
  const router = useRouter();
  const notify = useNotification();
  const watch = useWatch();
  const [moves, setMoves] = useState<PendingMove[]>([]);
  // A new read of the watch has every move saved before it was asked for.
  const [read, setRead] = useState(watch);
  if (watch !== read) {
    setRead(watch);
    setMoves((prev) => prev.filter((move) => !move.saved));
  }
  const steps = shownSteps(watch.actions ?? [], moves);
  const [refused, setRefused] = useState<ReadonlySet<string>>(NONE);
  const [said, setSaid] = useState("");
  const queue = useRef<Promise<void>>(Promise.resolve());
  const made = useRef(0);
  const waiting = useRef(0);
  // Moves up to this turn went back with one that didn't save: not sent.
  const cancelledUpTo = useRef(0);
  const tinted = useRef(0);
  // Whether to read the page once the moves are answered: not when the
  // server can't be reached (that read would fail too, over the page).
  const readAfter = useRef(true);

  async function save(move: PendingMove, before: StepWire[]) {
    if (move.key <= cancelledUpTo.current) return;
    const from = before.findIndex((step) => step.id === move.id);
    const res = await watchActions.moveStep(move.id, move.rank, from);
    if (redirectIfUnauthenticated(res)) return;
    // An answer off the contract still means the server took it: shown as
    // made, and the read after says what it has.
    if (res.status === RESULT.OK || res.reason === FAILURE.CONTRACT) {
      setMoves((prev) => prev.map((m) => (m.key === move.key ? { ...m, saved: true } : m)));
      return;
    }
    const upTo = made.current;
    cancelledUpTo.current = upTo;
    setMoves((prev) => withoutFailed(prev, move.key, upTo));
    if (res.reason === FAILURE.UNREACHABLE) readAfter.current = false;
    if (isGone(res)) {
      notify({ title: deletedTitle(stepTitle(from + 1)) });
      return;
    }
    const named = before.map((step, index) => ({ id: step.id, name: stepName(index + 1, stepLabel(step)) }));
    const turn = ++tinted.current;
    setRefused(new Set(refusedSteps(res)));
    notify({
      title: MOVE_REFUSED,
      body: moveRefusal(named, move.id, move.rank, res),
      isError: true,
      onClose: () => {
        if (tinted.current === turn) setRefused(NONE);
      },
    });
  }

  return {
    steps,
    move: (id, rank) => {
      const move = { key: ++made.current, id, rank, saved: false };
      const before = steps;
      const from = before.findIndex((step) => step.id === id);
      setMoves((prev) => [...prev, move]);
      const step = before[from];
      if (step) setSaid(`${stepName(from + 1, stepLabel(step))} is now ${stepTitle(rank + 1).toLowerCase()}`);
      waiting.current += 1;
      queue.current = queue.current
        .then(() => save(move, before))
        // A move that throws still lets the next go, and says so loudly.
        .catch((error: unknown) => reportError(error))
        .finally(() => {
          waiting.current -= 1;
          if (waiting.current > 0) return;
          // The server's order, and the counts with it, once nothing waits.
          if (readAfter.current) router.refresh();
          readAfter.current = true;
        });
    },
    refused,
    said,
  };
}
