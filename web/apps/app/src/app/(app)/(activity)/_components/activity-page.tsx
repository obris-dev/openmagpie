import type { ActivityList } from "@magpie/api-utils";
import type {
  ActivityFigures,
  ActivityListResponse,
  ActivitySetup,
  ActivitySummary,
  ActivityWatchFigures,
} from "@magpie/schema";

import { rangeKey } from "@/app/_lib/range";
import { PageFrame, PAGE_WIDTH } from "../../_components/page-frame";
import { PageHeader } from "../../_components/page-header";
import { RangeExact, RangePicker } from "../../_components/range-picker";
import type { RunRange } from "@/app/_lib/range";
import type { GuideStep } from "../_lib/activity-guide";
import { ActivityGuide } from "./activity-guide";
import { ActivityTabs } from "./activity-tabs";
import type { AddableWatch } from "./add-step-button";

/** Activity until the account's first activity: the first-run guide in place
 * of the card and the list, with no range (there's nothing in one yet). */
export function ActivityGuidePage({ steps }: { steps: readonly GuideStep[] }) {
  return (
    <PageFrame width={PAGE_WIDTH.LIST}>
      <PageHeader title="Activity" />
      <ActivityGuide steps={steps} />
    </PageFrame>
  );
}

/** Activity (DESIGN.md, "Activity"): what happened across the account's
 * watches over the range, a tab per list with its count, narrowed to one
 * watch when asked. The range sits with the title; the watch is picked in
 * the card's By watch box. */
export function ActivityPage({
  setup,
  addable,
  list,
  watchId,
  watchRow,
  summary,
  range,
  initialPage,
}: {
  /** What the account has set up (an empty list says what's missing); null unread. */
  setup: ActivitySetup | null;
  /** The account's watches an empty list's button can add a missing step to
   * (the first page); narrowed, only that watch is offered. */
  addable: readonly AddableWatch[];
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
        setup={setup}
        addable={watchId ? (watchRow ? [{ id: watchRow.id, name: watchRow.name }] : []) : addable}
        initialPage={initialPage}
      />
    </PageFrame>
  );
}
