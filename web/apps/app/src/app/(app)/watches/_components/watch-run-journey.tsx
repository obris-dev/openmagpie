"use client";

import Link from "next/link";
import { webRoutes } from "@magpie/api-utils";
import type { RunJourneyStep } from "@magpie/schema";
import { StatusDot, cn } from "@magpie/ui";

import { LINK_ROW, ROW_LINK, ROW_LINK_ATTR } from "@/app/_lib/row-link";
import { OUTCOME_TONE, outcomeTitle, type ChainStep } from "../_lib/steps";
import { RunNoteText } from "./run-note";

const NUMBER_BOX = "flex size-6 shrink-0 items-center justify-center rounded-sm border text-xs tabular-nums";

/** A post's journey through its watch (DESIGN.md, "A run's drawer"): every
 * step of the chain in order, as the watch page numbers them, each with what
 * that step did with the post (its outcome as a dot and a word, and its
 * note) or "Didn't process" when it has no run for it (an earlier step
 * stopped the post, or the step came after it went by). A step's run opens on
 * its own step's page with its drawer; the run being read (`currentRunId`)
 * is the selected row instead (an accent-filled number, a held tint). A
 * step after one still holding the post reads "Not yet". Nothing here is drawer-only, so a post's own page can
 * show it too. */
export function WatchRunJourney({
  watchId,
  chain,
  journey,
  currentRunId,
}: {
  watchId: string;
  chain: ChainStep[];
  journey: RunJourneyStep[];
  currentRunId: string;
}) {
  const byId = new Map(chain.map((link) => [link.bound.step.id, link]));
  // A step with no run reads "Not yet" while an earlier step still holds the
  // post (waiting or running), and "Didn't process" once nothing upstream
  // will hand it on.
  const rows = journey.map((entry, index) => ({
    ...entry,
    pending: journey.slice(0, index).some((before) => before.run != null && before.run.completed_at == null),
  }));
  return (
    <div className="text-sm">
      <p className="text-xs font-medium text-muted">Journey</p>
      <ol className="mt-1 divide-y divide-hairline">
        {rows.map(({ step_id: stepId, run, pending }) => {
          // A step the page's chain doesn't have (the chain changed between
          // the two reads) is left out rather than shown unnamed.
          const link = byId.get(stepId);
          if (!link) return null;
          const { bound, number } = link;
          const outcome = run ? bound.outcome(run) : null;
          const current = run?.id === currentRunId;
          return (
            // The run being read is the selected row: its number filled with
            // the accent, and the tint a link row shows on hover, held.
            <li
              key={stepId}
              aria-current={current ? "step" : undefined}
              className={cn(
                "flex gap-3 py-2.5 first:pt-1.5",
                run && LINK_ROW,
                // The first row's tint stays under the "Journey" label, not over it.
                run && "first:before:top-0",
                current && "before:bg-wash",
              )}
            >
              <span
                aria-hidden
                className={cn(
                  NUMBER_BOX,
                  current ? "border-accent bg-accent font-semibold text-surface" : "border-hairline text-muted",
                )}
              >
                {number}
              </span>
              <div className="min-w-0 flex-1">
                <div className="flex items-baseline justify-between gap-3">
                  {run && !current ? (
                    <Link
                      href={webRoutes.watchStep(watchId, stepId, { run: run.id })}
                      {...ROW_LINK_ATTR}
                      className={cn(ROW_LINK, "font-medium text-foreground")}
                    >
                      <span className="sr-only">Step {number}: </span>
                      {bound.label}
                    </Link>
                  ) : (
                    <p className="font-medium text-foreground">
                      <span className="sr-only">Step {number}: </span>
                      {bound.label}
                      {current && <span className="sr-only"> (this run)</span>}
                    </p>
                  )}
                  {!run ? (
                    <span className="shrink-0 text-faint">{pending ? "Not yet" : "Didn't process"}</span>
                  ) : (
                    outcome && (
                      <StatusDot className="shrink-0" label={outcomeTitle(outcome)} tone={OUTCOME_TONE[outcome.key]} />
                    )
                  )}
                </div>
                {run && <RunNoteText note={bound.note(run)} className="mt-0.5 truncate text-foreground" />}
              </div>
            </li>
          );
        })}
      </ol>
    </div>
  );
}
