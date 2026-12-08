"use client";

import { RESULT, watchActions, type ApiResult, type StepRunsFilter } from "@magpie/api-utils";
import type { WatchActionRunListResponse } from "@magpie/schema";
import { EmptyState, MetaLine, RelativeTime, Skeleton, StatusDot } from "@magpie/ui";

import { useKeysetList } from "@/app/_lib/use-keyset-list";
import { ListFooter } from "../../_components/list-footer";
import { OutboundLink } from "../../_components/outbound-link";
import { RunValues } from "./named-list";
import { rowsOf, runTitle, type RunRow } from "../_lib/run-rows";
import { OUTCOME_TONE, outcomeTitle, runNote, runOutcome, type Outcome, type StepWire } from "../_lib/steps";

const RUN_NOUN = { one: "run", many: "runs" };

async function readRows(
  stepId: string,
  after: string | null,
  filter: StepRunsFilter,
): Promise<ApiResult<ReturnType<typeof rowsOf>>> {
  const res = await watchActions.stepRuns(stepId, after, filter);
  return res.status === RESULT.OK ? { status: RESULT.OK, data: rowsOf(res.data) } : res;
}

/** What an empty tab says: the range for a finished outcome and All, none
 * for the queue (it isn't bound by the range). */
function emptyTitle(outcome: Outcome | null, range: string): string {
  if (outcome === null) return `No runs in the ${range.toLowerCase()}`;
  return outcome.finished ? `No runs ${outcome.label} in the ${range.toLowerCase()}` : `No runs ${outcome.label}`;
}

/** A step's runs on one tab, newest first: the post (linking out to it), its
 * feed, source and when the run happened, one line from the step's kind (a
 * filter's score and reason, extract's values, a delivery's HTTP status, or
 * where a queued run stands), and its outcome as a dot and a word. Every page
 * is read with the tab's `filter`. */
export function StepRuns({
  step,
  outcome,
  range,
  filter,
  initialRuns,
}: {
  step: StepWire;
  outcome: Outcome | null;
  range: string;
  filter: StepRunsFilter;
  initialRuns: WatchActionRunListResponse | null;
}) {
  // A tab the page didn't open on has no server page: it reads its own.
  const list = useKeysetList<RunRow>(
    initialRuns ? rowsOf(initialRuns) : null,
    (after) => readRows(step.id, after, filter),
    { loadFirst: true },
  );
  const { items, failed } = list;

  return (
    <div>
      {items === null && !failed && (
        <div className="space-y-3" role="status">
          <span className="sr-only">Loading runs…</span>
          <Skeleton className="h-5 w-full" />
          <Skeleton className="h-5 w-2/3" />
        </div>
      )}
      {items !== null && items.length === 0 && <EmptyState title={emptyTitle(outcome, range)} />}
      {items !== null && items.length > 0 && (
        <ul className="divide-y divide-hairline">
          {items.map((row) => (
            <RunItem key={row.run.id} step={step} row={row} />
          ))}
        </ul>
      )}
      <ListFooter shown={items?.length ?? 0} noun={RUN_NOUN} {...list} />
    </div>
  );
}

function RunItem({ step, row }: { step: StepWire; row: RunRow }) {
  const { run, post, feedName } = row;
  const outcome = runOutcome(step, run);
  const note = runNote(step, run);
  const when = run.completed_at ?? run.started_at ?? run.created_at;
  const title = runTitle(row);
  return (
    <li className="flex min-w-0 items-start gap-4 py-3 first:pt-0">
      <div className="min-w-0 flex-1">
        {post?.url ? (
          <OutboundLink
            href={post.url}
            className="line-clamp-2 text-sm font-medium text-foreground [overflow-wrap:anywhere]"
          >
            {title}
          </OutboundLink>
        ) : (
          <p className="line-clamp-2 text-sm font-medium text-foreground [overflow-wrap:anywhere]">{title}</p>
        )}
        <MetaLine
          className="mt-0.5 text-xs text-muted"
          items={[
            ...(feedName ? [{ key: "feed", content: feedName }] : []),
            ...(post?.source_label
              ? [{ key: "source", content: <span className="[overflow-wrap:anywhere]">{post.source_label}</span> }]
              : []),
            ...(when ? [{ key: "when", content: <RelativeTime iso={when} /> }] : []),
          ]}
        />
        {typeof note === "string" ? (
          note && <p className="mt-1 line-clamp-2 text-sm text-foreground [overflow-wrap:anywhere]">{note}</p>
        ) : "values" in note ? (
          <RunValues values={note.values} />
        ) : (
          // "Sending in 24m", "Retrying in 4m: <error>"; once due, "Sending
          // now" (the exact time on hover).
          <p className="mt-1 line-clamp-2 text-sm text-foreground [overflow-wrap:anywhere]">
            {note.lead} <RelativeTime iso={note.at} pastLabel="now" />
            {note.rest && `: ${note.rest}`}
          </p>
        )}
      </div>
      {outcome && (
        <StatusDot
          className="shrink-0 pt-0.5 text-sm"
          label={outcomeTitle(outcome)}
          tone={OUTCOME_TONE[outcome.key]}
        />
      )}
    </li>
  );
}
