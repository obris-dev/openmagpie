"use client";

import { EmptyState } from "@magpie/ui";

import { describeStep, type StepBody } from "../_lib/steps";
import { useWatch } from "../_lib/watch-context";

/** The Steps tab: the watch's chain, in the order each post runs through it.
 * The numbers are that order. How each kind of step reads comes from the
 * step registry (`_lib/steps.ts`), never from this component. */
export function WatchSteps() {
  const watch = useWatch();
  const steps = watch.actions ?? [];

  if (steps.length === 0) {
    return <EmptyState title="No steps yet" />;
  }

  return (
    <ol className="divide-y divide-hairline">
      {steps.map((step, index) => {
        const shown = describeStep(step);
        return (
          <li key={step.id} className="flex gap-4 py-4 first:pt-0">
            <span
              aria-hidden
              className="flex size-6 shrink-0 items-center justify-center rounded-sm border border-hairline text-xs tabular-nums text-muted"
            >
              {index + 1}
            </span>
            <div className="min-w-0 flex-1 space-y-1.5">
              <p className="flex flex-wrap items-baseline gap-x-2.5 gap-y-1">
                <span className="font-semibold text-foreground">{shown.label}</span>
                {shown.facts.length > 0 && (
                  <span className="flex flex-wrap gap-x-2 text-xs text-muted">
                    {shown.facts.map((fact, i) => (
                      <span key={fact} className="flex gap-x-2">
                        {i > 0 && <span aria-hidden>|</span>}
                        {fact}
                      </span>
                    ))}
                  </span>
                )}
              </p>
              <StepBodyView body={shown.body} />
            </div>
          </li>
        );
      })}
    </ol>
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
