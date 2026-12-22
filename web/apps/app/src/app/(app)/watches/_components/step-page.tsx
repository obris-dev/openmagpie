import Link from "next/link";
import { webRoutes } from "@magpie/api-utils";
import type { WatchActionRunListResponse, WatchStepRunCounts, WatchView } from "@magpie/schema";
import { DescriptionList, MetaLine, StatusDot } from "@magpie/ui";

import { PAUSED } from "@/app/_lib/status";
import { ClampedText } from "../../_components/clamped-text";
import { MORE } from "../../_components/clamped-text-more";
import { PageFrame } from "../../_components/page-frame";
import { TAB_ROW_HEADING } from "../../_components/tabs";
import { rangeKey, type RangeQuery } from "@/app/_lib/range";
import type { RunRange } from "@/app/_lib/range";
import { bindStep, stepLabel, stepName, waitingOf, type OutcomeKey, type StepWire } from "../_lib/steps";
import { RangeExact, RangePicker } from "../../_components/range-picker";
import { Chips, NamedItemList } from "./named-list";
import { StepHeader } from "./step-header";
import { StepTabs } from "./step-tabs";

/** A step's page (DESIGN.md, "A step's activity"): "Step N: Label" under its
 * watch with the range its counts cover, its runs on a tab per outcome (Processed,
 * then the kind's outcomes with their counts), and its settings and
 * neighbours in Details, laid out like the watch page. */
export function StepPage({
  watch,
  index,
  initialKey,
  counts,
  asked,
  range,
  initialRuns,
}: {
  watch: WatchView;
  index: number;
  /** The tab the page opened on (an outcome key; null is Processed). */
  initialKey: OutcomeKey | null;
  /** This step's counts from the watch summary; null when it couldn't be read. */
  counts: WatchStepRunCounts | null;
  /** The range the URL asks for, kept by the links to the other steps. */
  asked: RangeQuery;
  /** The range the counts cover, which every tab's list is read with. */
  range: RunRange;
  /** The opening tab's first page. */
  initialRuns: WatchActionRunListResponse | null;
}) {
  const steps = watch.actions ?? [];
  const step = steps[index];
  if (!step) throw new Error(`no step ${index} on watch ${watch.id}`); // the page checked
  const bound = bindStep(step);
  const label = bound.label;
  const neighbour = (other: StepWire | undefined, offset: number) =>
    other ? (
      <Link href={webRoutes.watchStep(watch.id, other.id, asked)} className="text-accent hover:underline">
        {index + offset + 1}: {stepLabel(other)}
      </Link>
    ) : null;
  const previous = neighbour(steps[index - 1], -1);
  const next = neighbour(steps[index + 1], 1);
  const details = [
    ...bound.settings.map((setting) => ({
      label: setting.label,
      value:
        "list" in setting ? (
          <NamedItemList items={setting.list} label={setting.label} />
        ) : "chips" in setting ? (
          <Chips items={setting.chips} />
        ) : (
          // A long one (a filter's prompt) keeps Details bounded: four lines,
          // then the whole of it in a dialog.
          <ClampedText text={setting.value} label={setting.label} more={MORE.DIALOG} />
        ),
    })),
    ...(previous ? [{ label: "Previous step", value: previous }] : []),
    ...(next ? [{ label: "Next step", value: next }] : []),
  ];

  return (
    <PageFrame>
      <StepHeader
        watchId={watch.id}
        watchName={watch.name}
        step={step}
        name={stepName(index + 1, label)}
        number={index + 1}
        last={index === steps.length - 1}
        waiting={waitingOf(counts)}
        parent={{ label: watch.name, href: webRoutes.watch(watch.id, asked) }}
        description={<RangeExact />}
        // A paused watch says so once for the page, before the range picker.
        range={
          <MetaLine
            centered
            className="text-sm text-muted"
            items={[
              ...(watch.is_active ? [] : [{ key: "status", content: <StatusDot {...PAUSED} /> }]),
              // A new range drops an open run: it may not be in it.
              { key: "range", content: <RangePicker clears={["run"]} /> },
            ]}
          />
        }
      />
      {/* Details first in the document (a narrow screen reads the step's
          settings before its runs); from lg it moves to the right column. */}
      <div className="grid gap-x-12 gap-y-8 lg:grid-cols-[minmax(0,1fr)_16rem]">
        <aside aria-labelledby="step-details" className="lg:col-start-2 lg:row-start-1">
          <h2 id="step-details" className={TAB_ROW_HEADING}>
            Details
          </h2>
          <DescriptionList items={details} className="grid-cols-1 pt-4 sm:grid-cols-2 lg:grid-cols-1" />
        </aside>
        <div className="min-w-0 lg:col-start-1 lg:row-start-1">
          <StepTabs
            // A new range is a new list: each tab's pages were read for the old one.
            key={rangeKey(range)}
            watchId={watch.id}
            watchPaused={!watch.is_active}
            steps={steps}
            index={index}
            counts={counts}
            range={range}
            initialKey={initialKey}
            initialRuns={initialRuns}
          />
        </div>
      </div>
    </PageFrame>
  );
}
