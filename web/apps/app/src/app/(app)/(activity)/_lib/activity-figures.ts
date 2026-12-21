import type { ActivityList } from "@magpie/api-utils";
import type { ActivityFigures, ActivityWatchFigures } from "@magpie/schema";
import { formatCount } from "@magpie/ui";

/** The lists a chart draws: every one but waiting, which is the queue now. */
export type ChartedList = Exclude<ActivityList, "waiting">;

/** Each charted list's color, a theme token: what's sent and what failed in
 * their status colors, what was filtered out muted, what entered in the accent. */
export const FIGURE_COLOR: Record<ChartedList, string> = {
  entered: "var(--role-accent)",
  filtered_out: "color-mix(in oklab, var(--role-muted) 45%, transparent)",
  delivered: "var(--role-success)",
  failed: "var(--role-danger)",
};

/** One watch's share as its row reads it: how many of the posts that
 * entered it were filtered out, as a whole percent (null when none entered).
 * A post is filtered out of a watch at most once (a filter stops its chain). */
export function filteredShare(figures: ActivityFigures): number | null {
  const entered = figures.entered ?? 0;
  return entered > 0 ? Math.round((100 * (figures.filtered_out ?? 0)) / entered) : null;
}

/** How many rows the card's By watch box holds before it scrolls; with more
 * watches than that, it gets a search. */
export const SHARES_SHOWN = 5;

/** The most rows the By watch box lists at once, as the Add a feed menu
 * lists one page: the search covers every watch, so typing finds the rest. */
export const SHARES_CAP = 50;

/** How many watches By watch lists, beside its search: all of them ("12
 * watches"), or when a search or the cap leaves some out, how many it shows
 * ("3 of 12 watches"), so it's clear when there's more to find. */
export function sharesCount(shown: number, total: number): string {
  const noun = total === 1 ? "watch" : "watches";
  return shown < total ? `${formatCount(shown)} of ${formatCount(total)} ${noun}` : `${formatCount(total)} ${noun}`;
}

/** The watches in By watch's order: most of the picked figure first (the
 * chart above shows that figure), then most entered, then by name. */
export function sortShares(watches: readonly ActivityWatchFigures[], picked: ActivityList): ActivityWatchFigures[] {
  const of = (watch: ActivityWatchFigures, key: ActivityList) => watch.figures?.[key] ?? 0;
  return [...watches].sort(
    (a, b) => of(b, picked) - of(a, picked) || of(b, "entered") - of(a, "entered") || a.name.localeCompare(b.name),
  );
}
