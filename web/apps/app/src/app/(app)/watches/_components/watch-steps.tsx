"use client";

import type { WatchStepRunCounts } from "@magpie/schema";
import { EmptyState, MetaLine, formatCount } from "@magpie/ui";

import { countOutcomes, describeStep, stepOutcomes, type StepBody, type StepWire } from "../_lib/steps";
import { useWatch, useWatchSummary } from "../_lib/watch-context";

/** The Steps tab: the watch's chain, in the order each post runs through it.
 * The numbers are that order. How each kind of step reads comes from the
 * step registry (`_lib/steps.ts`), never from this component. Under each,
 * what its runs came to (the watch summary), when that could be read. */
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
          <li key={step.id} className="flex gap-4 py-4 first:pt-0">
            <span
              aria-hidden
              className="flex size-6 shrink-0 items-center justify-center rounded-sm border border-hairline text-xs tabular-nums text-muted"
            >
              {index + 1}
            </span>
            <div className="min-w-0 flex-1 space-y-1.5">
              <div className="flex flex-wrap items-baseline gap-x-2.5 gap-y-1">
                <span className="font-semibold text-foreground">{shown.label}</span>
                <MetaLine
                  className="text-xs text-muted"
                  items={shown.facts.map((fact) => ({ key: fact, content: fact }))}
                />
              </div>
              <StepBodyView body={shown.body} />
              {counts && <StepRuns step={step} label={shown.label} counts={counts} />}
            </div>
          </li>
        );
      })}
    </ol>
  );
}

/** A step's runs as counts in its kind's words: "18 passed | 394 filtered
 * out | 0 failed | 3 waiting". */
function StepRuns({ step, label, counts }: { step: StepWire; label: string; counts: WatchStepRunCounts }) {
  return (
    <MetaLine
      label={`${label} runs`}
      className="text-[13px] text-muted"
      items={countOutcomes(stepOutcomes(step), counts).map((outcome) => ({
        key: outcome.key,
        // Non-breaking spaces keep a count with its words ("394 filtered out").
        content: (
          <>
            <span className="font-semibold tabular-nums text-foreground">{formatCount(outcome.count)}</span>
            {`\u00a0${outcome.label.replaceAll(" ", "\u00a0")}`}
          </>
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
