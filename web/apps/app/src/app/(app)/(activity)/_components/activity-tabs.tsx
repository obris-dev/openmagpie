"use client";

import { useSearchParams } from "next/navigation";
import { activityActions, webRoutes, type ActivityList } from "@magpie/api-utils";
import type { ActivityFigures, ActivityListResponse, ActivitySetup, ActivityWatchFigures } from "@magpie/schema";
import { cn } from "@magpie/ui";

import type { RunRange } from "@/app/_lib/range";
import { useRange } from "@/app/_lib/use-range";
import { useRunInUrl } from "@/app/_lib/use-run-in-url";
import { useTabPages } from "@/app/_lib/use-tab-pages";
import {
  ACTIVITY_LISTS,
  STAGE,
  isActivityList,
  isCharted,
  missingStep,
  stageLabel,
  type ActivityRow,
} from "../_lib/activity-rows";
import { ActivityChart, useActivitySeries } from "./activity-chart";
import { ActivityRunDrawer } from "./activity-run-drawer";
import { FigureStrip } from "./figure-strip";
import { ActivityRuns } from "./activity-runs";
import type { AddableWatch } from "./add-step-button";
import { WatchShares } from "./watch-shares";

/** Activity's lists, each opened by its figure (the range's count over its
 * word), as tabs open a step's lists. The open one is the URL's `?stage=`.
 * Switching stays on the page (`FigureStrip` `prepare`), as on a step's page: the next tab's first page is read while the current
 * list stays up, then the URL and the list change together; only a read
 * slower than `SLOW_READ_MS` dims the list meanwhile. Each tab's first page
 * is kept for the visit. */
export function ActivityTabs({
  list: initialList,
  watchId,
  counts,
  shares,
  range,
  watchPaused,
  setup,
  addable,
  initialPage,
}: {
  /** The tab the page opened on, and its first page. */
  list: ActivityList;
  watchId: string | undefined;
  /** The range's counts (one watch's when narrowed); null when unread. */
  counts: ActivityFigures | null;
  /** Each watch's share, for the card's By watch box, the page's watch selector. */
  shares: readonly ActivityWatchFigures[];
  /** The range the counts cover, which every tab's list is read with. */
  range: RunRange;
  /** Narrowed to a paused watch: its Waiting reads Paused. */
  watchPaused: boolean;
  /** What the account has set up, and the watches a missing step can go on
   * (for an empty list's what's-missing line). */
  setup: ActivitySetup | null;
  addable: readonly AddableWatch[];
  initialPage: ActivityListResponse | null;
}) {
  const params = useSearchParams();
  const shown = useRange();
  // The server checked the tab the page opened on; later ones come from these tabs (or Back to them).
  const raw = params.get("stage") || null;
  const list = raw !== null && isActivityList(raw) ? raw : initialList;
  const runId = params.get("run") || null;
  const view = { since: range.since, until: range.until ?? undefined, watch: watchId };
  const pageView = { ...shown.query, watch: watchId };
  // Waiting is the queue now, empty most of the time: its figure shows
  // while it holds runs (or when it's the list open).
  const tabs = ACTIVITY_LISTS.filter((key) => isCharted(key) || key === list || (counts?.waiting ?? 0) > 0).map(
    (key) => ({
      key,
      label: stageLabel(key, { watchPaused }).toLowerCase(),
      href: webRoutes.activity({ ...pageView, stage: key }),
      ...(counts ? { count: counts[key] ?? 0 } : {}),
      current: key === list,
      danger: key === STAGE.FAILED,
    }),
  );

  // Each tab's first page, read this visit (as a step's page does).
  const { pages, slow, prepare } = useTabPages<ActivityList, ActivityListResponse>(
    initialPage ? [initialList, initialPage] : null,
    (key, signal) => activityActions.list(key, null, view, signal),
  );

  // A run's drawer, open while the URL names it (`?run=`), as on a step's page.
  const drawer = useRunInUrl<ActivityRow>(runId, (id) =>
    webRoutes.activity({ ...pageView, stage: list, run: id ?? undefined }),
  );

  const series = useActivitySeries(view);

  return (
    // One block: the page frame spaces its children apart, and the card,
    // the list's heading and the list read as one.
    <div>
      {/* The card (DESIGN.md, "Activity"): the figures, the picked one over
          time (waiting is the queue now: no chart), and By watch, the watch
          selector, when there's more than one watch or the page is narrowed. */}
      <div className="divide-y divide-hairline overflow-hidden rounded-sm border border-hairline">
        <FigureStrip
          label="Activity"
          figures={tabs}
          prepare={(href, signal) => prepare(tabs.find((tab) => tab.href === href)?.key, signal)}
        />
        {isCharted(list) && <ActivityChart list={list} read={series} />}
        {(watchId || shares.length > 1) && (
          <WatchShares watches={shares} picked={list} watchId={watchId} view={{ ...shown.query, stage: list }} />
        )}
      </div>
      {/* The list's name, under the card: which figure's rows these are. */}
      <h2 className="pt-6 pb-3 text-sm font-semibold text-foreground">{stageLabel(list, { watchPaused })}</h2>
      <div aria-busy={slow} className={cn("transition-opacity", slow && "opacity-50")}>
        {/* Keyed by tab: the list reads its first page once, so a new tab
            mounts a new list rather than mixing pages. */}
        <ActivityRuns
          key={list}
          list={list}
          view={view}
          range={shown.text.phrase}
          rangeQuery={shown.query}
          watchPaused={watchPaused}
          missing={missingStep(list, setup)}
          addable={addable}
          // A finished list's count covers the same range as its rows; the
          // queue moves after it's counted, so Waiting's footer has no total.
          total={counts && isCharted(list) ? (counts[list] ?? 0) : undefined}
          initialPage={pages.get(list) ?? null}
          opener={drawer.opener}
        />
      </div>
      <ActivityRunDrawer runId={runId} seed={drawer.seed} onClose={drawer.close} />
    </div>
  );
}
