import type { ActivityList } from "@magpie/api-utils";
import { ActivitySeriesBucketSchema, type ActivitySeries, type ActivityWatchFigures } from "@magpie/schema";
import { TIME_FORMAT, formatCount, formatMoment, matchesWords } from "@magpie/ui";
import type { BarDatum } from "@magpie/ui/charts";

import { LISTS, STAGE, type ChartedList } from "./activity-rows";

/** A series bucket's width, by name. */
export const BUCKET = ActivitySeriesBucketSchema.enum;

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

/** Names in one fixed collation, so the server's render and the browser's
 * sort ties alike whatever either's locale. */
const NAMES = new Intl.Collator("en-US");

/** The watches in By watch's order: most of the picked figure first (the
 * chart above shows that figure), then most entered, then by name. */
export function sortShares(watches: readonly ActivityWatchFigures[], picked: ActivityList): ActivityWatchFigures[] {
  const of = (watch: ActivityWatchFigures, key: ActivityList) => watch.figures?.[key] ?? 0;
  return [...watches].sort(
    (a, b) =>
      of(b, picked) - of(a, picked) || of(b, STAGE.ENTERED) - of(a, STAGE.ENTERED) || NAMES.compare(a.name, b.name),
  );
}

/** By watch's rows: every watch matching the search (all, with none typed),
 * most of the picked figure first, the watch the page is narrowed to kept on
 * top (in view however long the box), at most `SHARES_CAP` of them, and how
 * many more matched. */
export function shareRows(
  watches: readonly ActivityWatchFigures[],
  picked: ActivityList,
  watchId: string | undefined,
  query: string,
): { shown: ActivityWatchFigures[]; unshown: number } {
  const rows = sortShares(watches, picked)
    .filter((watch) => !query.trim() || matchesWords(watch.name, query))
    .sort((a, b) => Number(b.id === watchId) - Number(a.id === watchId));
  return { shown: rows.slice(0, SHARES_CAP), unshown: Math.max(0, rows.length - SHARES_CAP) };
}

/** A chart's words for a series: "Entered per day" (or per hour). */
export function chartLabel(list: ChartedList, series: ActivitySeries): string {
  return `${LISTS[list].label} per ${series.bucket === BUCKET.hour ? "hour" : "day"}`;
}

/** A series' points as a bar chart draws them, in the series' time zone
 * (the reader's, or the UTC fallback's): each bar's count of the list, its
 * tick (the day, or the hour), and its words ("Dec 7: 17 entered"). */
export function chartPoints(series: ActivitySeries, list: ChartedList, readerZone: string): BarDatum[] {
  const hourly = series.bucket === BUCKET.hour;
  // Buckets in another zone than the reader's (the UTC fallback) read in that
  // zone, so a day's bar is labeled with its own day (an hour names its zone).
  const zone = series.tz === readerZone ? undefined : series.tz;
  const word = LISTS[list].label.toLowerCase();
  return (series.points ?? []).map((point) => {
    const value = point[list] ?? 0;
    return {
      key: point.start,
      value,
      tick: formatMoment(point.start, hourly ? TIME_FORMAT.CLOCK : TIME_FORMAT.DAY, zone),
      words: `${formatMoment(point.start, hourly ? TIME_FORMAT.MINUTE : TIME_FORMAT.DAY, zone)}: ${formatCount(value)} ${word}`,
    };
  });
}

