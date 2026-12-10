import type { WatchRunJourneyStep } from "@magpie/schema";

import type { ChainStep, RunWire } from "./steps";

/** One row of a post's journey: a step of the page's chain, the post's run
 * there (or null), whether it's the run being read, for a step with no run
 * whether an earlier step still holds the post. */
export type JourneyRow = {
  link: ChainStep;
  run: RunWire | null;
  current: boolean;
  upstreamWaiting: boolean;
};

/** A post's journey as rows, in the page's chain order (the one source of
 * order and numbers: a step the server's journey lacks reads as no run, one
 * it has that the page doesn't know is left out). A step with no run is
 * "Not yet" while an earlier step still holds the post (its run unfinished:
 * waiting, running or retrying), else "Didn't process". */
export function journeyRows(
  chain: ChainStep[],
  journey: WatchRunJourneyStep[],
  currentRunId: string,
): JourneyRow[] {
  const runs = new Map(journey.map((entry) => [entry.id, entry.run ?? null]));
  let held = false;
  return chain.map((link) => {
    const run = runs.get(link.bound.step.id) ?? null;
    const row = { link, run, current: run?.id === currentRunId, upstreamWaiting: held };
    if (run && run.completed_at == null) held = true;
    return row;
  });
}
