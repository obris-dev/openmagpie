"use client";

import { useEffect, useState } from "react";
import dynamic from "next/dynamic";
import { RESULT, activityActions, type ActivityView } from "@magpie/api-utils";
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

/** Recharts comes with the chart, after the page: the chart only draws once
 * the page is up and its series read, so the library isn't in the page's
 * first load. */
const BarSeries = dynamic(() => import("@magpie/ui/charts").then((charts) => charts.BarSeries), {
  ssr: false,
  loading: () => <ChartSkeleton />,
});

/** The picked figure over the range, a bar per day (an hour for a range of
 * two days or less), in the reader's own days: read in the browser with its
 * time zone (UTC when the server doesn't know it), once per range and watch
 * (the page keys it), while the figures and the list come with the page.
 * Every list but waiting, the queue now. */
export function ActivityChart({ list, view }: { list: ChartedList; view: ActivityView }) {
  const hydrated = useHydrated();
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
      else if (res.httpStatus === 400 && tz !== FALLBACK_ZONE) await load(FALLBACK_ZONE);
      else setFailed(true);
    }
    void load(Intl.DateTimeFormat().resolvedOptions().timeZone);
    return () => controller.abort();
  }, [hydrated, since, until, watch, attempt]);

  // The words come with the series (a range's hourly or daily bars); until
  // then the line holds its place.
  const label = series ? chartLabel(list, series) : null;
  return (
    <div className="px-4 pt-3 pb-2">
      <p className="mb-1 text-xs text-muted">{label ?? " "}</p>
      {failed ? (
        <div className="flex items-center" style={{ minHeight: HEIGHT }}>
          <ReadFailed
            words="Couldn't load the chart."
            onRetry={() => {
              setFailed(false);
              setAttempt((count) => count + 1);
            }}
            className="w-full py-3"
          />
        </div>
      ) : series === null || label === null ? (
        <ChartSkeleton />
      ) : (
        <BarSeries label={label} color={LISTS[list].color} height={HEIGHT} data={chartPoints(series, list)} />
      )}
    </div>
  );
}
