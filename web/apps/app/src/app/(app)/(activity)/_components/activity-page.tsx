import type { ActivityList } from "@magpie/api-utils";
import type { ActivityFigures, ActivityListResponse, ActivitySummary } from "@magpie/schema";
import { MetaLine } from "@magpie/ui";

import { rangeKey } from "@/app/_lib/range";
import { PageFrame, PAGE_WIDTH } from "../../_components/page-frame";
import { PageHeader } from "../../_components/page-header";
import { RangeExact, RangePicker } from "../../_components/range-picker";
import type { RunRange } from "../../watches/_lib/steps";
import { ActivityTabs } from "./activity-tabs";
import { WatchFilter } from "./watch-filter";

/** Activity (DESIGN.md, "Activity"): the range's runs across the account's
 * watches, a tab per list with its count, narrowed to one watch when asked.
 * The range and the watch filter sit with the title. */
export function ActivityPage({
  list,
  watchId,
  watchSummary,
  summary,
  range,
  initialPage,
}: {
  list: ActivityList;
  /** The watch the page is narrowed to, if any. */
  watchId: string | undefined;
  /** That watch's own summary (its figures and their changes), when narrowed. */
  watchSummary: ActivitySummary | null;
  /** The range's figures; null when they couldn't be read (the tabs go without counts). */
  summary: ActivitySummary | null;
  range: RunRange;
  initialPage: ActivityListResponse | null;
}) {
  const shares = summary?.watches ?? [];
  const asked = watchSummary?.watches?.[0];
  const watches = [...shares, ...(asked && !shares.some((w) => w.id === asked.id) ? [asked] : [])];
  // The figures the card shows: the watch's own when narrowed, else the account's.
  const shown = watchId ? watchSummary : summary;
  const counts: ActivityFigures | null = shown?.figures ?? null;
  return (
    <PageFrame width={PAGE_WIDTH.LIST}>
      <PageHeader
        title="Activity"
        description={<RangeExact />}
        range={
          <MetaLine
            centered
            className="text-sm text-muted"
            items={[
              // A new range or watch drops an open run: it may not be in it.
              { key: "range", content: <RangePicker clears={["run"]} /> },
              { key: "watch", content: <WatchFilter watchId={watchId} watches={watches} /> },
            ]}
          />
        }
      />
      <ActivityTabs
        // A new range or watch is a new list: each tab's pages were read for the old one.
        key={`${rangeKey(range)}:${watchId ?? ""}`}
        list={list}
        watchId={watchId}
        counts={counts}
        previous={shown?.previous ?? null}
        shares={shares}
        range={range}
        initialPage={initialPage}
      />
    </PageFrame>
  );
}
