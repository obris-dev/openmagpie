import Link from "next/link";
import { webRoutes } from "@magpie/api-utils";
import type { WatchActionRunListResponse, WatchView } from "@magpie/schema";
import { DescriptionList } from "@magpie/ui";

import { PageFrame } from "../../_components/page-frame";
import { PageHeader } from "../../_components/page-header";
import { TAB_ROW_HEADING } from "../../_components/tabs";
import { describeStep, stepSettings, type StepWire } from "../_lib/steps";
import { NamedItemList } from "./named-list";
import { StepRuns } from "./step-runs";

/** A step's page (DESIGN.md, "A step's activity"): "Step N: Label" under its
 * watch, its runs newest first, and its settings and neighbours in Details,
 * laid out like the watch page. */
export function StepPage({
  watch,
  index,
  initialRuns,
}: {
  watch: WatchView;
  index: number;
  initialRuns: WatchActionRunListResponse | null;
}) {
  const steps = watch.actions ?? [];
  const step = steps[index];
  if (!step) throw new Error(`no step ${index} on watch ${watch.id}`); // the page checked
  const label = describeStep(step).label;
  const neighbour = (other: StepWire | undefined, offset: number) =>
    other ? (
      <Link href={webRoutes.watchStep(watch.id, other.id)} className="text-accent hover:underline">
        {index + offset + 1}: {describeStep(other).label}
      </Link>
    ) : null;
  const previous = neighbour(steps[index - 1], -1);
  const next = neighbour(steps[index + 1], 1);
  const details = [
    ...stepSettings(step).map((setting) => ({
      label: setting.label,
      value: "list" in setting ? <NamedItemList items={setting.list} /> : setting.value,
    })),
    ...(previous ? [{ label: "Previous step", value: previous }] : []),
    ...(next ? [{ label: "Next step", value: next }] : []),
  ];

  return (
    <PageFrame>
      <PageHeader parent={{ label: watch.name, href: webRoutes.watch(watch.id) }} title={`Step ${index + 1}: ${label}`} />
      {/* Details first in the document (a narrow screen reads the step's
          settings before its runs); from lg it moves to the right column. */}
      <div className="grid gap-x-12 gap-y-8 lg:grid-cols-[minmax(0,1fr)_16rem]">
        <aside aria-labelledby="step-details" className="lg:col-start-2 lg:row-start-1">
          <h2 id="step-details" className={TAB_ROW_HEADING}>
            Details
          </h2>
          <DescriptionList items={details} className="grid-cols-1 pt-4 sm:grid-cols-2 lg:grid-cols-1" />
        </aside>
        <section aria-labelledby="step-runs" className="min-w-0 lg:col-start-1 lg:row-start-1">
          <h2 id="step-runs" className={TAB_ROW_HEADING}>
            Runs
          </h2>
          <div className="pt-4">
            <StepRuns key={step.id} step={step} initialRuns={initialRuns} />
          </div>
        </section>
      </div>
    </PageFrame>
  );
}
