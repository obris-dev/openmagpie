"use client";

import { useMemo } from "react";
import { useSearchParams } from "next/navigation";
import { watchActions, webRoutes } from "@magpie/api-utils";
import type { WatchActionRunListResponse, WatchStepRunCounts } from "@magpie/schema";
import { cn } from "@magpie/ui";

import type { RunRange } from "@/app/_lib/range";
import { useRunInUrl } from "@/app/_lib/use-run-in-url";
import { useTabPages } from "@/app/_lib/use-tab-pages";
import { Tabs } from "../../_components/tabs";
import {
  bindChain,
  isOutcomeKey,
  outcomeFilter,
  outcomeTabs,
  shownOutcome,
  stepOutcome,
  type OutcomeKey,
  type StepWire,
} from "../_lib/steps";
import { type RunRow } from "../_lib/run-rows";
import { RunDrawer } from "./run-drawer";
import { useRange } from "@/app/_lib/use-range";
import { StepRuns } from "./step-runs";

/** The cache key for a tab's first page (Processed has no outcome key). */
const ALL = "all";

/** A step's runs on a tab per outcome. The open tab is the URL's
 * `?outcome=`. Switching tabs stays on the page (`Tabs` `prepare`): the next
 * tab's first page is read while the current list stays up, then the URL and
 * the list change together (no flash of an empty list); only a read slower
 * than `SLOW_READ_MS` dims the list meanwhile.
 *
 * A tab's first page comes from one of two places. Here: the server's, for
 * the tab the page opened on, and one read before a switch, both kept for
 * the visit (going back to a tab is instant). Or the list itself
 * (`StepRuns`, `useKeysetList`'s `loadFirst`), when it has none: Back or
 * Forward to a tab not read yet (the URL changes without a click here), or
 * a server read that failed. */
export function StepTabs({
  watchId,
  watchPaused,
  steps,
  index,
  counts,
  range,
  initialKey,
  initialRuns,
}: {
  watchId: string;
  /** The watch is paused: its waiting runs say so, since none of them runs. */
  watchPaused: boolean;
  /** The watch's whole chain: a run drawer names this step by its place in
   * it, and shows a post's journey through every step. */
  steps: StepWire[];
  /** This step's place in `steps` (the page found it there). */
  index: number;
  /** This step's counts from the watch summary; null when it couldn't be read. */
  counts: WatchStepRunCounts | null;
  /** The range the counts cover, which every tab's list is read with. */
  range: RunRange;
  /** The tab the page opened on (null is Processed), and its first page. */
  initialKey: OutcomeKey | null;
  initialRuns: WatchActionRunListResponse | null;
}) {
  // The chain read once for every row and drawer this page shows (the page
  // read this step too, on the server, for its header and Details: a bound
  // step's readers are functions, which can't cross to the browser).
  const chain = useMemo(() => bindChain(steps, { watchPaused }), [steps, watchPaused]);
  const here = chain[index];
  if (!here) throw new Error(`no step ${index} in the chain`); // the page found it there
  const bound = here.bound;
  const step = bound.step;
  const params = useSearchParams();
  // The range the page's URL asks for: every link this page builds keeps it.
  const shown = useRange();
  // The server checked the key the page opened on (an unknown one is a 404);
  // later ones only come from these tabs (or Back to them).
  const raw = params.get("outcome") || null;
  const runId = params.get("run") || null;
  const outcome = raw !== null && isOutcomeKey(raw) ? stepOutcome(step, raw) : null;
  const key = outcome?.key ?? null;
  const filter = outcomeFilter(outcome, range);
  // A paused watch's queue isn't waiting to go, it's held: the tab and its
  // empty state say so (the same runs and count).
  const tabs = outcomeTabs(step, counts, key, { watchPaused }).map((tab) => ({
    key: tab.key,
    label: tab.label,
    href: webRoutes.watchStep(watchId, step.id, { ...shown.query, outcome: tab.key ?? undefined }),
    count: tab.count,
    current: tab.key === key,
  }));

  // Each tab's first page, read this visit (Processed's under ALL).
  const { pages, slow, prepare } = useTabPages<OutcomeKey | typeof ALL, WatchActionRunListResponse>(
    initialRuns ? [initialKey ?? ALL, initialRuns] : null,
    (cacheKey, signal) => {
      const next = cacheKey === ALL ? null : stepOutcome(step, cacheKey);
      return watchActions.stepRuns(step.id, null, outcomeFilter(next, range), signal);
    },
  );

  // A run's drawer, open while the URL names it (`?run=`).
  const drawer = useRunInUrl<RunRow>(runId, (id) =>
    webRoutes.watchStep(watchId, step.id, { ...shown.query, outcome: key ?? undefined, run: id ?? undefined }),
  );

  return (
    <>
      <Tabs
        label={`${bound.label} runs`}
        tabs={tabs}
        reveal
        prepare={(href, signal) => {
          const target = tabs.find((tab) => tab.href === href);
          return prepare(target ? (target.key ?? ALL) : undefined, signal);
        }}
      />
      {/* Keyed by step, tab and range: the list reads its first page once,
          so a new tab, step or range mounts a new list rather than mixing
          pages. */}
      <div aria-busy={slow} className={cn("transition-opacity", slow && "opacity-50")}>
        <StepRuns
          key={[step.id, key ?? ALL, filter.completed_since, filter.completed_until].join(":")}
          step={bound}
          outcome={outcome && shownOutcome(outcome, { watchPaused })}
          range={shown.text.phrase}
          filter={filter}
          initialRuns={pages.get(key ?? ALL) ?? null}
          opener={drawer.opener}
        />
      </div>
      <RunDrawer
        watchId={watchId}
        chain={chain}
        here={here}
        runId={runId}
        seed={drawer.seed}
        onClose={drawer.close}
      />
    </>
  );
}
