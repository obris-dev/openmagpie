"use client";

import { useEffect, useState } from "react";
import dynamic from "next/dynamic";
import { RESULT, activityActions, fieldErrors, type ActivityView } from "@magpie/api-utils";
import type { ActivitySeries } from "@magpie/schema";
import { Skeleton } from "@magpie/ui";

import { redirectIfUnauthenticated } from "@/app/_lib/ensure-ok";
import { useHydrated } from "@/app/_lib/use-hydrated";
import { ReadFailed } from "../../_components/read-failed";
import { chartLabel, chartPoints } from "../_lib/activity-figures";
import { LISTS, type ChartedList } from "../_lib/activity-rows";

/** The chart's height, in pixels; its loading and failed states hold it too. */
const HEIGHT = 160;
/** The zone a series falls back to when the server doesn't know the reader's. */
const FALLBACK_ZONE = "UTC";

function ChartSkeleton() {
  return (
    <div role="status" style={{ height: HEIGHT }}>
      <Skeleton className="h-full w-full" />
      <span className="sr-only">Loading the chart…</span>
    </div>
  );
}

/** The reader's time zone (the browser's), read once. */
function useReaderZone(): string {
  const [zone] = useState(() => Intl.DateTimeFormat().resolvedOptions().timeZone);
  return zone;
}

/** Recharts comes with the chart, after the page: the chart only draws once
 * the page is up and its series read, so the library isn't in the page's
 * first load. */
const BarSeries = dynamic(() => import("@magpie/ui/charts").then((charts) => charts.BarSeries), {
  ssr: false,
  loading: () => <ChartSkeleton />,
});

/** A series read: the points (null until in), or that the read failed. */
export type SeriesRead = { series: ActivitySeries | null; failed: boolean; retry: () => void };

/** The range's series, read in the browser with its time zone (UTC when the
 * server doesn't know it) once the page is up, once per range and watch.
 * Held by the card, not the chart, so the chart coming back after Waiting
 * (which has none) doesn't read it again. */
export function useActivitySeries(view: ActivityView): SeriesRead {
  const hydrated = useHydrated();
  const readerZone = useReaderZone();
  const [series, setSeries] = useState<ActivitySeries | null>(null);
  const [failed, setFailed] = useState(false);
  const [attempt, setAttempt] = useState(0);
  const { since, until, watch } = view;

  useEffect(() => {
    if (!hydrated) return;
    const controller = new AbortController();
    async function load(tz: string) {
      const res = await activityActions.series({ since, until, watch }, tz, controller.signal);
      if (controller.signal.aborted || redirectIfUnauthenticated(res)) return;
      if (res.status === RESULT.OK) setSeries(res.data);
      // Only a zone the server doesn't know falls back; any other refusal fails.
      else if (tz !== FALLBACK_ZONE && "tz" in fieldErrors(res.body)) await load(FALLBACK_ZONE);
      else setFailed(true);
    }
    void load(readerZone);
    return () => controller.abort();
  }, [hydrated, readerZone, since, until, watch, attempt]);

  return {
    series,
    failed,
    retry: () => {
      setFailed(false);
      setAttempt((count) => count + 1);
    },
  };
}

/** The picked figure over the range, a bar per day (an hour for a range of
 * two days or less), in the reader's own days (the series' zone when it fell
 * back to UTC). Every list but waiting, the queue now. */
export function ActivityChart({ list, read }: { list: ChartedList; read: SeriesRead }) {
  const readerZone = useReaderZone();
  const { series, failed, retry } = read;
  // The words come with the series (a range's hourly or daily bars); until
  // then the line holds its place. A screen reader gets them from the
  // chart's table instead.
  const label = series ? chartLabel(list, series) : null;
  return (
    <div className="px-4 pt-3 pb-2">
      <p aria-hidden className="mb-1 text-xs text-muted">
        {label ?? "\u00a0"}
      </p>
      {failed ? (
        <div className="flex items-center" style={{ minHeight: HEIGHT }}>
          <ReadFailed words="Couldn't load the chart." onRetry={retry} className="w-full py-3" />
        </div>
      ) : series === null || label === null ? (
        <ChartSkeleton />
      ) : (
        <BarSeries
          label={label}
          color={LISTS[list].color}
          height={HEIGHT}
          data={chartPoints(series, list, readerZone)}
        />
      )}
    </div>
  );
}
