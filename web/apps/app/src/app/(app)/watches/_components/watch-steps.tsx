"use client";

import Link from "next/link";
import { webRoutes } from "@magpie/api-utils";
import type { WatchRunSummary, WatchStepRunCounts } from "@magpie/schema";
import { CompactCount, EmptyState, MetaLine, cn } from "@magpie/ui";

import { ABOVE_ROW_LINK, LINK_ROW, ROW_LINK, ROW_LINK_ATTR } from "@/app/_lib/row-link";
import { TOUCH_TARGET } from "@/app/_lib/touch";
import { bindStep, countOutcomes, shownOutcome, stepOutcomes, stepPrefix, type StepBody, type StepWire } from "../_lib/steps";
import type { RangeQuery } from "../_lib/range";
import { useWatch } from "../_lib/watch-context";
import { useRange } from "../_lib/use-range";
import { Chips } from "./named-list";
import { StepNumber } from "./step-number";

/** The Steps tab: the watch's chain, in the order each post runs through it.
 * The numbers are that order. How each kind of step reads comes from the
 * step registry (`_lib/steps/`), never from this component. Under each,
 * what its runs came to (the watch summary), when that could be read. The
 * whole row opens the step's own page (its runs). */
export function WatchSteps({ summary }: { summary: WatchRunSummary | null }) {
  const watch = useWatch();
  // The page's range: a step's page opens on the same one.
  const range = useRange().query;
  const steps = watch.actions ?? [];
  const runs = new Map(summary?.steps?.map((counts) => [counts.id, counts]));

  if (steps.length === 0) {
    return <EmptyState title="No steps yet" />;
  }

  return (
    <ol className="divide-y divide-hairline">
      {steps.map((step, index) => {
        const shown = bindStep(step).display;
        // A step the summary doesn't have (the chain changed between the two
        // reads) shows no counts rather than false zeros.
        const counts = runs.get(step.id);
        return (
          // The whole row opens the step's page: its label's link is stretched
          // over the row (one link per step for a screen reader, a large tap
          // target, the counts still readable on top of it).
          <li key={step.id} className={cn(LINK_ROW, "flex gap-4 py-4 first:pt-0")}>
            <StepNumber n={index + 1} />
            <div className="min-w-0 flex-1 space-y-1.5">
              <div className="flex flex-wrap items-baseline gap-x-2.5 gap-y-1">
                <Link
                  href={webRoutes.watchStep(watch.id, step.id, range)}
                  {...ROW_LINK_ATTR}
                  className={cn(ROW_LINK, "font-semibold text-foreground")}
                >
                  {/* The number beside it is hidden from screen readers, so
                      the link names its step: "Step 2: Webhook". */}
                  <span className="sr-only">{stepPrefix(index + 1)}</span>
                  {shown.label}
                </Link>
                <MetaLine
                  className="text-xs text-muted"
                  items={shown.facts.map((fact) => ({ key: fact, content: fact }))}
                />
              </div>
              <StepBodyView body={shown.body} />
              {counts && (
                <StepRuns
                  watchId={watch.id}
                  step={step}
                  label={shown.label}
                  counts={counts}
                  watchPaused={!watch.is_active}
                  range={range}
                />
              )}
            </div>
          </li>
        );
      })}
    </ol>
  );
}

/** A step's runs as counts in its kind's words: "18 passed | 394 filtered
 * out | 0 failed | 3 waiting". Each opens the step's page on its tab: above
 * the row's stretched link (`z-20` over its `z-10`), with a hit area. */
function StepRuns({
  watchId,
  step,
  label,
  counts,
  watchPaused,
  range,
}: {
  watchId: string;
  step: StepWire;
  label: string;
  counts: WatchStepRunCounts;
  watchPaused: boolean;
  /** The page's range, which each count's tab opens on. */
  range: RangeQuery;
}) {
  return (
    <MetaLine
      label={`${label} runs`}
      className="text-[13px] text-muted"
      items={countOutcomes(stepOutcomes(step), counts).map((outcome) => ({
        key: outcome.key,
        // Non-breaking spaces keep a count with its words ("394 filtered out").
        content: (
          <Link
            href={webRoutes.watchStep(watchId, step.id, { ...range, outcome: outcome.key })}
            className={cn(
              TOUCH_TARGET,
              ABOVE_ROW_LINK,
              "rounded-sm hover:text-foreground hover:underline",
            )}
          >
            <CompactCount n={outcome.count} className="font-semibold tabular-nums text-foreground" />
            {`\u00a0${shownOutcome(outcome, { watchPaused }).label.replaceAll(" ", "\u00a0")}`}
          </Link>
        ),
      }))}
    />
  );
}

function StepBodyView({ body }: { body: StepBody }) {
  switch (body.kind) {
    case "quote":
      return <p className="max-w-prose text-foreground">{body.text}</p>;
    case "code":
      return <p className="break-all font-mono text-[13px] text-foreground">{body.text}</p>;
    case "chips":
      return <Chips items={body.items} />;
    case "none":
      return null;
  }
}
