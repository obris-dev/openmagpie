"use client";

import { useEffect, useMemo, useRef, useState } from "react";
import { useSearchParams } from "next/navigation";
import { RESULT, watchActions, webRoutes } from "@magpie/api-utils";
import type { WatchActionRunListResponse, WatchStepRunCounts } from "@magpie/schema";
import { cn } from "@magpie/ui";

import { SLOW_READ_MS } from "@/app/_lib/slow-read";
import { Tabs } from "../../_components/tabs";
import {
  bindChain,
  isOutcomeKey,
  outcomeFilter,
  outcomeTabs,
  shownOutcome,
  stepOutcome,
  type OutcomeKey,
  type RunRange,
  type StepWire,
} from "../_lib/steps";
import { type RunRow } from "../_lib/run-rows";
import { RunDrawer } from "./run-drawer";
import { useRange } from "@/app/_lib/use-range";
import { StepRuns, type RunOpener } from "./step-runs";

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

  // Each tab's first page, read this visit.
  const [pages, setPages] = useState<Map<string, WatchActionRunListResponse>>(
    () => new Map(initialRuns ? [[initialKey ?? ALL, initialRuns]] : []),
  );
  const [slow, setSlow] = useState(false);
  const slowTimer = useRef<ReturnType<typeof setTimeout>>(undefined);
  useEffect(() => () => clearTimeout(slowTimer.current), []);

  /** Get a tab ready: its first page, unless it was read this visit. `Tabs`
   * changes the URL when this resolves. A failed read still lets it switch:
   * the new list retries in place. Every switch first ends the one before's
   * dimming (its read is dropped). */
  async function prepare(href: string, signal: AbortSignal) {
    clearTimeout(slowTimer.current);
    setSlow(false);
    const target = tabs.find((tab) => tab.href === href);
    const cacheKey = target ? (target.key ?? ALL) : null;
    if (!target || cacheKey === null || pages.has(cacheKey)) return;
    slowTimer.current = setTimeout(() => setSlow(true), SLOW_READ_MS);
    const next = target.key === null ? null : stepOutcome(step, target.key);
    const res = await watchActions.stepRuns(step.id, null, outcomeFilter(next, range), signal);
    // Dropped (a newer click, or the page left): the newer switch owns the
    // dimming now, and this page's read is thrown away.
    if (signal.aborted) return;
    clearTimeout(slowTimer.current);
    setSlow(false);
    if (res.status === RESULT.OK) setPages((had) => new Map(had).set(cacheKey, res.data));
  }

  // A run's drawer, open while the URL names it (`?run=`). A row opens it in
  // place and hands over what it already shows (`seeds`), so the drawer
  // starts full; closing goes Back when this page opened it (Back would have
  // closed it anyway), else drops `run` from the current entry (a copied link
  // has nothing to go back to, and Back must not reopen it).
  const [seeds, setSeeds] = useState<Map<string, RunRow>>(() => new Map());
  const openedHere = useRef(false);
  useEffect(() => {
    if (runId === null) openedHere.current = false;
  }, [runId]);
  const opener: RunOpener = {
    href: (id) => webRoutes.watchStep(watchId, step.id, { ...shown.query, outcome: key ?? undefined, run: id }),
    open: (row, href) => {
      setSeeds((had) => new Map(had).set(row.run.id, row));
      openedHere.current = true;
      window.history.pushState(null, "", href);
    },
  };
  function closeRun() {
    if (openedHere.current) {
      openedHere.current = false;
      window.history.back();
      return;
    }
    // Opened from a link: no entry of ours to go back to, so this one loses
    // `run` in place (a new entry would let Back reopen the drawer).
    window.history.replaceState(
      null,
      "",
      webRoutes.watchStep(watchId, step.id, { ...shown.query, outcome: key ?? undefined }),
    );
  }

  return (
    <>
      <Tabs label={`${bound.label} runs`} tabs={tabs} reveal prepare={prepare} />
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
          opener={opener}
        />
      </div>
      <RunDrawer
        watchId={watchId}
        chain={chain}
        here={here}
        runId={runId}
        seed={runId ? (seeds.get(runId) ?? null) : null}
        onClose={closeRun}
      />
    </>
  );
}
