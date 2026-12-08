"use client";

import { useEffect, useRef, useState } from "react";
import { useSearchParams } from "next/navigation";
import { RESULT, watchActions, webRoutes } from "@magpie/api-utils";
import type { WatchActionRunListResponse, WatchStepRunCounts } from "@magpie/schema";
import { cn } from "@magpie/ui";

import { SLOW_READ_MS } from "@/app/_lib/slow-read";
import { Tabs } from "../../_components/tabs";
import {
  isOutcomeKey,
  outcomeFilter,
  outcomeTabs,
  stepOutcome,
  type OutcomeKey,
  type RunRange,
  type StepWire,
} from "../_lib/steps";
import { StepRuns } from "./step-runs";

/** The cache key for a tab's first page (All has no outcome key). */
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
  step,
  label,
  counts,
  range,
  rangeLabel,
  initialKey,
  initialRuns,
}: {
  watchId: string;
  step: StepWire;
  label: string;
  /** This step's counts from the watch summary; null when it couldn't be read. */
  counts: WatchStepRunCounts | null;
  /** The range the counts cover, which every tab's list is read with. */
  range: RunRange;
  rangeLabel: string;
  /** The tab the page opened on (null is All), and its first page. */
  initialKey: OutcomeKey | null;
  initialRuns: WatchActionRunListResponse | null;
}) {
  // The server checked the key the page opened on (an unknown one is a 404);
  // later ones only come from these tabs (or Back to them).
  const raw = useSearchParams().get("outcome") || null;
  const outcome = raw !== null && isOutcomeKey(raw) ? stepOutcome(step, raw) : null;
  const key = outcome?.key ?? null;
  const filter = outcomeFilter(outcome, range);
  const tabs = outcomeTabs(step, counts, key).map((tab) => ({
    key: tab.key,
    label: tab.label,
    href: webRoutes.watchStep(watchId, step.id, { outcome: tab.key ?? undefined }),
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
   * the new list retries in place. */
  async function prepare(href: string) {
    const target = tabs.find((tab) => tab.href === href);
    const cacheKey = target ? (target.key ?? ALL) : null;
    if (!target || cacheKey === null || pages.has(cacheKey)) return;
    clearTimeout(slowTimer.current);
    slowTimer.current = setTimeout(() => setSlow(true), SLOW_READ_MS);
    const next = target.key === null ? null : stepOutcome(step, target.key);
    const res = await watchActions.stepRuns(step.id, null, outcomeFilter(next, range));
    clearTimeout(slowTimer.current);
    setSlow(false);
    if (res.status === RESULT.OK) setPages((had) => new Map(had).set(cacheKey, res.data));
  }

  return (
    <>
      <Tabs label={`${label} runs`} tabs={tabs} reveal prepare={prepare} />
      {/* Keyed by step, tab and range: the list reads its first page once,
          so a new tab, step or range mounts a new list rather than mixing
          pages. */}
      <div aria-busy={slow} className={cn("transition-opacity", slow && "opacity-50")}>
        <StepRuns
          key={[step.id, key ?? ALL, filter.completed_since, filter.completed_until].join(":")}
          step={step}
          outcome={outcome}
          range={rangeLabel}
          filter={filter}
          initialRuns={pages.get(key ?? ALL) ?? null}
        />
      </div>
    </>
  );
}
