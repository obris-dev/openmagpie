import type { ActivityList } from "@magpie/api-utils";
import type { ActivityFigures, ActivityListResponse, ActivitySummary, ActivityWatchFigures } from "@magpie/schema";

import { rangeKey } from "@/app/_lib/range";
import { PageFrame, PAGE_WIDTH } from "../../_components/page-frame";
import { PageHeader } from "../../_components/page-header";
import { RangeExact, RangePicker } from "../../_components/range-picker";
import type { RunRange } from "@/app/_lib/range";
import { ActivityTabs } from "./activity-tabs";

/** Activity (DESIGN.md, "Activity"): what happened across the account's
 * watches over the range, a tab per list with its count, narrowed to one
 * watch when asked. The range sits with the title; the watch is picked in
 * the card's By watch box. */
export function ActivityPage({
  list,
  watchId,
  watchRow,
  summary,
  range,
  initialPage,
}: {
  list: ActivityList;
  /** The watch the page is narrowed to, if any. */
  watchId: string | undefined;
  /** That watch's row (its name and figures), when narrowed; null unread. */
  watchRow: ActivityWatchFigures | null;
  /** The range's figures; null when they couldn't be read (the tabs go without counts). */
  summary: ActivitySummary | null;
  range: RunRange;
  initialPage: ActivityListResponse | null;
}) {
  const shares = summary?.watches ?? [];
  const watches = [...shares, ...(watchRow && !shares.some((w) => w.id === watchRow.id) ? [watchRow] : [])];
  // The figures the card shows: the watch's own row when narrowed, else the account's.
  const counts: ActivityFigures | null = (watchId ? watchRow?.figures : summary?.figures) ?? null;
  return (
    <PageFrame width={PAGE_WIDTH.LIST}>
      <PageHeader
        title="Activity"
        description={<RangeExact />}
        // A new range drops an open run: it may not be in it.
        range={<RangePicker clears={["run"]} />}
      />
      <ActivityTabs
        // A new range or watch is a new list: each tab's pages were read for the old one.
        key={`${rangeKey(range)}:${watchId ?? ""}`}
        list={list}
        watchId={watchId}
        counts={counts}
        shares={watches}
        range={range}
        watchPaused={watchRow?.is_active === false}
        initialPage={initialPage}
      />
    </PageFrame>
  );
}
