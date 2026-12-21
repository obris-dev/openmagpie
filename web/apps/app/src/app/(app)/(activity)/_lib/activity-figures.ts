import type { ActivityList } from "@magpie/api-utils";
import type { ActivityFigures, ActivityWatchFigures } from "@magpie/schema";
import { formatCount } from "@magpie/ui";

/** The lists a chart draws: every one but waiting, which is the queue now. */
export type ChartedList = Exclude<ActivityList, "waiting">;

/** Each charted list's color, a theme token: what's sent and what failed in
 * their status colors, what was filtered out muted, judging in the accent. */
export const FIGURE_COLOR: Record<ChartedList, string> = {
  judged: "var(--role-accent)",
  filtered_out: "color-mix(in oklab, var(--role-muted) 45%, transparent)",
  delivered: "var(--role-success)",
  failed: "var(--role-danger)",
};

/** A figure's change against the same figure over the range before, as a
 * percent ("▲ 18%", "▼ 2%", "0%"); null when there's nothing before to
 * compare against (unread, or 0). Shown muted: up is good for some figures
 * and bad for others. */
export function figureChange(now: number, before: number | undefined): string | null {
  if (!before) return null;
  const percent = Math.round(((now - before) / before) * 100);
  if (percent === 0) return "0%";
  return `${percent > 0 ? "▲" : "▼"} ${Math.abs(percent)}%`;
}

/** One watch's share as its row reads it: how much of what its filters
 * judged they held back, as a whole percent (null when nothing was judged). */
export function filteredShare(figures: ActivityFigures): number | null {
  const judged = figures.judged ?? 0;
  return judged > 0 ? Math.round((100 * (figures.filtered_out ?? 0)) / judged) : null;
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
 * chart above shows that figure), then most judged, then by name. */
export function sortShares(watches: readonly ActivityWatchFigures[], picked: ActivityList): ActivityWatchFigures[] {
  const of = (watch: ActivityWatchFigures, key: ActivityList) => watch.figures?.[key] ?? 0;
  return [...watches].sort(
    (a, b) => of(b, picked) - of(a, picked) || of(b, "judged") - of(a, "judged") || a.name.localeCompare(b.name),
  );
}
