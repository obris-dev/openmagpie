"use client";

import { useEffect, useState } from "react";
import { RESULT, activityActions, type ActivityView } from "@magpie/api-utils";
import type { ActivitySeries } from "@magpie/schema";
import { Skeleton, TIME_FORMAT, formatCount, formatMoment } from "@magpie/ui";
import { BarSeries } from "@magpie/ui/charts";

import { redirectIfUnauthenticated } from "@/app/_lib/ensure-ok";
import { useHydrated } from "@/app/_lib/use-hydrated";
import { ReadFailed } from "../../_components/read-failed";
import { FIGURE_COLOR, type ChartedList } from "../_lib/activity-figures";
import { ACTIVITY_TABS } from "../_lib/activity-rows";

/** The chart's height, the skeleton's too (`h-40`). */
const HEIGHT = 160;

/** The picked figure over the range, a bar per day (an hour for a range of
 * two days or less), in the reader's own days: read in the browser with its
 * time zone, once per range and watch (the page keys it), while the figures
 * and the list come with the page. Every list but waiting, the queue now. */
export function ActivityChart({ list, view }: { list: ChartedList; view: ActivityView }) {
  const hydrated = useHydrated();
  const [series, setSeries] = useState<ActivitySeries | null>(null);
  const [failed, setFailed] = useState(false);
  const [attempt, setAttempt] = useState(0);
  const { since, until, watch } = view;

  useEffect(() => {
    if (!hydrated) return;
    const controller = new AbortController();
    const tz = Intl.DateTimeFormat().resolvedOptions().timeZone;
    void activityActions.series({ since, until, watch }, tz, controller.signal).then((res) => {
      if (controller.signal.aborted || redirectIfUnauthenticated(res)) return;
      if (res.status === RESULT.OK) setSeries(res.data);
      else setFailed(true);
    });
    return () => controller.abort();
  }, [hydrated, since, until, watch, attempt]);

  const hourly = series?.step === "hour";
  const word = ACTIVITY_TABS[list].toLowerCase();
  const label = `${ACTIVITY_TABS[list]} per ${hourly ? "hour" : "day"}`;
  return (
    <div className="px-4 pt-3 pb-2">
      <p className="mb-1 text-xs text-muted">{label}</p>
      {failed ? (
        <ReadFailed
          words="Couldn't load the chart."
          onRetry={() => {
            setFailed(false);
            setAttempt((count) => count + 1);
          }}
          className="py-3"
        />
      ) : series === null ? (
        <Skeleton className="h-40 w-full" />
      ) : (
        <BarSeries
          label={label}
          color={FIGURE_COLOR[list]}
          height={HEIGHT}
          data={(series.points ?? []).map((point) => {
            const value = point[list] ?? 0;
            return {
              key: point.start,
              value,
              tick: formatMoment(point.start, hourly ? TIME_FORMAT.CLOCK : TIME_FORMAT.DAY),
              words: `${formatMoment(point.start, hourly ? TIME_FORMAT.MINUTE : TIME_FORMAT.DAY)}: ${formatCount(value)} ${word}`,
            };
          })}
        />
      )}
    </div>
  );
}
