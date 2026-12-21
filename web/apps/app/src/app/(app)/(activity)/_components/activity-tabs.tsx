"use client";

import { useEffect, useRef, useState } from "react";
import { useSearchParams } from "next/navigation";
import { RESULT, activityActions, webRoutes, type ActivityList } from "@magpie/api-utils";
import type { ActivityFigures, ActivityListResponse, ActivityWatchFigures } from "@magpie/schema";
import { cn } from "@magpie/ui";

import { SLOW_READ_MS } from "@/app/_lib/slow-read";
import { useRange } from "@/app/_lib/use-range";
import type { RunRange } from "../../watches/_lib/steps";
import { ACTIVITY_LISTS, ACTIVITY_TABS, isActivityList, type ActivityRow } from "../_lib/activity-rows";
import { figureChange } from "../_lib/activity-figures";
import { ActivityChart } from "./activity-chart";
import { ActivityRunDrawer } from "./activity-run-drawer";
import { FigureStrip } from "./figure-strip";
import { ActivityRuns, type ActivityOpener } from "./activity-runs";
import { WatchShares } from "./watch-shares";

/** Activity's lists, each opened by its figure (the range's count over its
 * word), as tabs open a step's lists. The open one is the URL's `?outcome=`.
 * Switching stays on the page (`FigureStrip` `prepare`), as on a step's page: the next tab's first page is read while the current
 * list stays up, then the URL and the list change together; only a read
 * slower than `SLOW_READ_MS` dims the list meanwhile. Each tab's first page
 * is kept for the visit. */
export function ActivityTabs({
  list: initialList,
  watchId,
  counts,
  previous,
  shares,
  range,
  initialPage,
}: {
  /** The tab the page opened on, and its first page. */
  list: ActivityList;
  watchId: string | undefined;
  /** The range's counts (one watch's when narrowed); null when unread. */
  counts: ActivityFigures | null;
  /** The same figures over the range before, for each one's change; null when unread or out of reach. */
  previous: ActivityFigures | null;
  /** Each watch's share, for the card's By watch box, the page's watch selector. */
  shares: readonly ActivityWatchFigures[];
  /** The range the counts cover, which every tab's list is read with. */
  range: RunRange;
  initialPage: ActivityListResponse | null;
}) {
  const params = useSearchParams();
  const shown = useRange();
  // The server checked the tab the page opened on; later ones come from these tabs (or Back to them).
  const raw = params.get("outcome") || null;
  const list = raw !== null && isActivityList(raw) ? raw : initialList;
  const runId = params.get("run") || null;
  const view = { since: range.since, until: range.until ?? undefined, watch: watchId };
  const pageView = { ...shown.query, watch: watchId };
  // Waiting is the queue now, empty most of the time: its figure shows
  // while it holds runs (or when it's the list open).
  const tabs = ACTIVITY_LISTS.filter((key) => key !== "waiting" || key === list || (counts?.waiting ?? 0) > 0).map(
    (key) => ({
      key,
      label: ACTIVITY_TABS[key].toLowerCase(),
      href: webRoutes.activity({ ...pageView, outcome: key }),
      ...(counts ? { count: counts[key] ?? 0 } : {}),
      change: key === "waiting" || !counts ? null : figureChange(counts[key] ?? 0, previous?.[key]),
      current: key === list,
      danger: key === "failed",
    }),
  );

  const [pages, setPages] = useState<Map<ActivityList, ActivityListResponse>>(
    () => new Map(initialPage ? [[initialList, initialPage]] : []),
  );
  const [slow, setSlow] = useState(false);
  const slowTimer = useRef<ReturnType<typeof setTimeout>>(undefined);
  useEffect(() => () => clearTimeout(slowTimer.current), []);

  /** Get a tab ready: its first page, unless it was read this visit. A
   * failed read still lets it switch: the new list retries in place. */
  async function prepare(href: string, signal: AbortSignal) {
    const target = tabs.find((tab) => tab.href === href);
    if (!target || pages.has(target.key)) return;
    clearTimeout(slowTimer.current);
    slowTimer.current = setTimeout(() => setSlow(true), SLOW_READ_MS);
    const res = await activityActions.list(target.key, null, view, signal);
    if (signal.aborted) return;
    clearTimeout(slowTimer.current);
    setSlow(false);
    if (res.status === RESULT.OK) setPages((had) => new Map(had).set(target.key, res.data));
  }

  // A run's drawer, open while the URL names it (`?run=`), as on a step's
  // page: a row opens it in place and hands over what it shows; closing goes
  // Back when this page opened it, else drops `run` from the current entry.
  const [seeds, setSeeds] = useState<Map<string, ActivityRow>>(() => new Map());
  const openedHere = useRef(false);
  useEffect(() => {
    if (runId === null) openedHere.current = false;
  }, [runId]);
  const opener: ActivityOpener = {
    href: (id) => webRoutes.activity({ ...pageView, outcome: list, run: id }),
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
    window.history.replaceState(null, "", webRoutes.activity({ ...pageView, outcome: list }));
  }

  return (
    // One block: the page frame spaces its children apart, and the figures
    // sit on their list.
    <div>
      {/* The card (DESIGN.md, "Activity"): the figures, the picked one over
          time (waiting is the queue now: no chart), and By watch, the watch
          selector, when there's more than one watch or the page is narrowed. */}
      <div className="divide-y divide-hairline overflow-hidden rounded-sm border border-hairline">
        <FigureStrip label="Activity" figures={tabs} prepare={prepare} />
        {list !== "waiting" && <ActivityChart list={list} view={view} />}
        {(watchId || shares.length > 1) && (
          <WatchShares watches={shares} picked={list} watchId={watchId} view={{ ...shown.query, outcome: list }} />
        )}
      </div>
      {/* The list's name, under the card: which figure's runs these are. */}
      <h2 className="pt-6 pb-3 text-sm font-semibold text-foreground">{ACTIVITY_TABS[list]}</h2>
      <div aria-busy={slow} className={cn("transition-opacity", slow && "opacity-50")}>
        {/* Keyed by tab: the list reads its first page once, so a new tab
            mounts a new list rather than mixing pages. */}
        <ActivityRuns
          key={list}
          list={list}
          view={view}
          range={shown.text.phrase}
          rangeQuery={shown.query}
          total={counts ? (counts[list] ?? 0) : undefined}
          initialPage={pages.get(list) ?? null}
          opener={opener}
        />
      </div>
      <ActivityRunDrawer runId={runId} seed={runId ? (seeds.get(runId) ?? null) : null} onClose={closeRun} />
    </div>
  );
}
