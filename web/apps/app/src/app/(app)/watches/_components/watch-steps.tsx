"use client";

import Link from "next/link";
import { webRoutes } from "@magpie/api-utils";
import type { WatchStepRunCounts } from "@magpie/schema";
import { CompactCount, EmptyState, MetaLine, cn } from "@magpie/ui";

import { TOUCH_TARGET } from "@/app/_lib/touch";
import { countOutcomes, describeStep, stepOutcomes, type StepBody, type StepWire } from "../_lib/steps";
import { useWatch, useWatchSummary } from "../_lib/watch-context";

/** The Steps tab: the watch's chain, in the order each post runs through it.
 * The numbers are that order. How each kind of step reads comes from the
 * step registry (`_lib/steps/`), never from this component. Under each,
 * what its runs came to (the watch summary), when that could be read. The
 * whole row opens the step's own page (its runs). */
export function WatchSteps() {
  const watch = useWatch();
  const summary = useWatchSummary();
  const steps = watch.actions ?? [];
  const runs = new Map(summary?.steps?.map((counts) => [counts.id, counts]));

  if (steps.length === 0) {
    return <EmptyState title="No steps yet" />;
  }

  return (
    <ol className="divide-y divide-hairline">
      {steps.map((step, index) => {
        const shown = describeStep(step);
        // A step the summary doesn't have (the chain changed between the two
        // reads) shows no counts rather than false zeros.
        const counts = runs.get(step.id);
        return (
          // The whole row opens the step's page: its label's link is stretched
          // over the row (one link per step for a screen reader, a large tap
          // target, the counts still readable on top of it). Hovered, the row
          // tints (a soft `wash`, behind its content): a little wider than the
          // column and inside the hairlines, so the text and lines don't move.
          <li
            key={step.id}
            className={cn(
              "group relative isolate flex gap-4 py-4 first:pt-0",
              "before:absolute before:inset-y-1 before:-inset-x-3 before:-z-10 before:rounded-sm before:content-['']",
              "first:before:-top-3 hover:before:bg-wash/60",
            )}
          >
            <span
              aria-hidden
              className="flex size-6 shrink-0 items-center justify-center rounded-sm border border-hairline text-xs tabular-nums text-muted"
            >
              {index + 1}
            </span>
            <div className="min-w-0 flex-1 space-y-1.5">
              <div className="flex flex-wrap items-baseline gap-x-2.5 gap-y-1">
                <Link
                  href={webRoutes.watchStep(watch.id, step.id)}
                  className={cn(
                    "font-semibold text-foreground",
                    // Stretched over the tinted area, above the facts and counts
                    // (their items are positioned), with the focus ring drawn round it.
                    "after:absolute after:inset-y-1 after:-inset-x-3 after:z-10 after:rounded-sm after:content-['']",
                    "group-first:after:-top-3",
                    "focus-visible:outline-none focus-visible:after:outline-2 focus-visible:after:outline-focus",
                  )}
                >
                  {/* The number beside it is hidden from screen readers, so
                      the link names its step: "Step 2: Webhook". */}
                  <span className="sr-only">Step {index + 1}: </span>
                  {shown.label}
                </Link>
                <MetaLine
                  className="text-xs text-muted"
                  items={shown.facts.map((fact) => ({ key: fact, content: fact }))}
                />
              </div>
              <StepBodyView body={shown.body} />
              {counts && <StepRuns watchId={watch.id} step={step} label={shown.label} counts={counts} />}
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
}: {
  watchId: string;
  step: StepWire;
  label: string;
  counts: WatchStepRunCounts;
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
            href={webRoutes.watchStep(watchId, step.id, { outcome: outcome.key })}
            className={cn(
              TOUCH_TARGET,
              "z-20 rounded-sm hover:text-foreground hover:underline",
            )}
          >
            <CompactCount n={outcome.count} className="font-semibold tabular-nums text-foreground" />
            {`\u00a0${outcome.label.replaceAll(" ", "\u00a0")}`}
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
      return (
        <ul className="flex flex-wrap gap-1.5">
          {body.items.map((item) => (
            <li key={item} className="rounded-sm border border-hairline px-2 text-xs leading-5 text-foreground">
              {item}
            </li>
          ))}
        </ul>
      );
    case "none":
      return null;
  }
}
