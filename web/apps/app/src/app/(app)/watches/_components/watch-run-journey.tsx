"use client";

import Link from "next/link";
import { webRoutes } from "@magpie/api-utils";
import type { WatchRunJourneyStep } from "@magpie/schema";
import { StatusDot, cn } from "@magpie/ui";

import { LINK_ROW, ROW_LINK, ROW_LINK_ATTR, SELECTED_ROW } from "@/app/_lib/row-link";
import { journeyRows } from "../_lib/journey";
import { stepPrefix, type ChainStep } from "../_lib/steps";
import { RunNoteText } from "./run-note";
import { useRange } from "@/app/_lib/use-range";
import { StepNumber } from "./step-number";

/** A post's journey through its watch (DESIGN.md, "A run's drawer"): every
 * step of the page's chain in order, numbered as the watch page numbers
 * them, each with what that step did with the post (its outcome as a dot
 * and a word, its note on one line). A step's run is a link row to that run
 * on its own step's page, with its drawer open; the run being read
 * (`currentRunId`) is the selected row instead (its number filled with the
 * accent, the tint held). A step with no run for the post reads "Not yet"
 * while an earlier step still holds it, else "Didn't process"
 * (`journeyRows`). Each run's status is its bound step's `status`, as its row
 * and drawer read it (a chain bound paused reads an unfinished run "Paused"). The list alone, under a caller's label ("Journey");
 * nothing here is drawer-only, so a post's own page can show it too. */
export function WatchRunJourney({
  watchId,
  chain,
  journey,
  currentRunId,
}: {
  watchId: string;
  chain: ChainStep[];
  journey: WatchRunJourneyStep[];
  currentRunId: string;
}) {
  // A step's run opens on the page's range, as the rest of the page does.
  const range = useRange().query;
  return (
    <ol className="divide-y divide-hairline text-sm">
      {journeyRows(chain, journey, currentRunId).map(({ link, run, current, upstreamWaiting }) => {
        const { bound, number } = link;
        const status = run ? bound.status(run) : null;
        const linked = run !== null && !current;
        return (
          <li
            key={bound.step.id}
            className={cn(
              "flex gap-3 py-2.5 first:pt-1.5",
              linked && LINK_ROW,
              current && SELECTED_ROW,
              // Under a label: the first row's tint starts at the row, not 12px above it.
              "first:before:top-0",
            )}
          >
            <StepNumber n={number} current={current} />
            <div className="min-w-0 flex-1">
              <div className="flex items-baseline justify-between gap-3">
                {linked ? (
                  <Link
                    href={webRoutes.watchStep(watchId, bound.step.id, { ...range, run: run.id })}
                    {...ROW_LINK_ATTR}
                    // The link's area matches the tint (not 12px above the first row).
                    className={cn(ROW_LINK, "group-first:after:top-0 font-medium text-foreground")}
                  >
                    <span className="sr-only">{stepPrefix(number)}</span>
                    {bound.label}
                  </Link>
                ) : (
                  <p className="font-medium text-foreground">
                    <span className="sr-only">{stepPrefix(number)}</span>
                    {bound.label}
                    {current && <span className="sr-only"> (this run)</span>}
                  </p>
                )}
                {run === null ? (
                  <span className="shrink-0 text-faint">{upstreamWaiting ? "Not yet" : "Didn't process"}</span>
                ) : (
                  status && <StatusDot className="shrink-0" {...status} />
                )}
              </div>
              {run && <RunNoteText note={bound.note(run)} oneLine className="mt-0.5 truncate text-foreground" />}
            </div>
          </li>
        );
      })}
    </ol>
  );
}
