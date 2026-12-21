"use client";

import type { MouseEvent } from "react";
import { RESULT, watchActions, type ApiResult, type StepRunsFilter } from "@magpie/api-utils";
import type { WatchActionRunListResponse } from "@magpie/schema";
import { EmptyState, LocalTime, MetaLine, RelativeTime, Skeleton, StatusDot, TIME_FORMAT, cn } from "@magpie/ui";

import { isPlainClick } from "@/app/_lib/plain-click";
import { ABOVE_ROW_LINK, LINK_ROW, ROW_LINK, ROW_LINK_ATTR } from "@/app/_lib/row-link";
import { useKeysetList } from "@/app/_lib/use-keyset-list";
import { ListFooter } from "../../_components/list-footer";
import { OutboundLink } from "../../_components/outbound-link";
import { RunNoteText } from "./run-note";
import { rowsOf, runTime, runTitle, type RunRow } from "../_lib/run-rows";
import { type BoundStep, type Outcome } from "../_lib/steps";

const RUN_NOUN = { one: "run", many: "runs" };

async function readRows(
  stepId: string,
  after: string | null,
  filter: StepRunsFilter,
): Promise<ApiResult<ReturnType<typeof rowsOf>>> {
  const res = await watchActions.stepRuns(stepId, after, filter);
  return res.status === RESULT.OK ? { status: RESULT.OK, data: rowsOf(res.data) } : res;
}

/** What an empty tab says: the range for a finished outcome and Processed, none
 * for the queue (it isn't bound by the range). */
function emptyTitle(outcome: Outcome | null, range: string): string {
  if (outcome === null) return `No runs processed ${range}`.trim();
  return outcome.finished ? `No runs ${outcome.label} ${range}`.trim() : `No runs ${outcome.label}`;
}

/** How a run's row opens its drawer: the link (`?run=<id>`, a real URL, so a
 * new tab works) and what a plain click does instead of navigating. */
export type RunOpener = { href: (runId: string) => string; open: (row: RunRow, href: string) => void };

/** A step's runs on one tab, newest first: the post (its title linking out
 * to it), its feed, source and the run's time, named ("Processed Dec 7, 10:08 PM"), one line from the
 * step's kind (a filter's score and reason, extract's values, a delivery's
 * HTTP status, or where a queued run stands), and its outcome as a dot and a
 * word. The rest of the row opens the run's drawer. Every page is read with
 * the tab's `filter`. */
export function StepRuns({
  step,
  outcome,
  range,
  filter,
  initialRuns,
  opener,
}: {
  step: BoundStep;
  outcome: Outcome | null;
  /** How the page's range ends a sentence ("in the last 7 days"), for an empty tab. */
  range: string;
  filter: StepRunsFilter;
  initialRuns: WatchActionRunListResponse | null;
  opener: RunOpener;
}) {
  // A tab the page didn't open on has no server page: it reads its own.
  const list = useKeysetList<RunRow>(
    initialRuns ? rowsOf(initialRuns) : null,
    (after) => readRows(step.step.id, after, filter),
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
            <RunItem key={row.run.id} step={step} row={row} opener={opener} />
          ))}
        </ul>
      )}
      <ListFooter shown={items?.length ?? 0} noun={RUN_NOUN} {...list} />
    </div>
  );
}

function RunItem({
  step,
  row,
  opener,
}: {
  step: BoundStep;
  row: RunRow;
  opener: RunOpener;
}) {
  const { run, post, feedName } = row;
  const status = step.status(run);
  const when = runTime(run);
  const title = runTitle(row);
  const href = opener.href(run.id);
  const open = (event: MouseEvent<HTMLAnchorElement>) => {
    if (!isPlainClick(event)) return;
    event.preventDefault();
    opener.open(row, href);
  };
  return (
    // The whole row opens the run's drawer (a link stretched over it); the
    // post's title, above it, leaves the app.
    <li className={cn(LINK_ROW, "flex min-w-0 items-start gap-4 py-3 first:pt-0")}>
      <a href={href} onClick={open} {...ROW_LINK_ATTR} className={ROW_LINK}>
        <span className="sr-only">Details: {title}</span>
      </a>
      <div className="min-w-0 flex-1">
        {/* Only the title's text leaves the app (`clamp` keeps the link as
            wide as its words); the space beside a short title opens the
            drawer. */}
        <p className="text-sm font-medium text-foreground [overflow-wrap:anywhere]">
          {post?.url ? (
            <OutboundLink href={post.url} clamp className={ABOVE_ROW_LINK}>
              {title}
            </OutboundLink>
          ) : (
            <span className="line-clamp-2">{title}</span>
          )}
        </p>
        <MetaLine
          className="mt-0.5 text-xs text-muted"
          items={[
            ...(feedName ? [{ key: "feed", content: feedName }] : []),
            ...(post?.source_label
              ? [{ key: "source", content: <span className="[overflow-wrap:anywhere]">{post.source_label}</span> }]
              : []),
            ...(when ? [{ key: "when", content: <RunWhen when={when} /> }] : []),
          ]}
        />
        <RunNoteText note={step.note(run)} label={title} className="mt-1 line-clamp-2 text-sm text-foreground [overflow-wrap:anywhere]" />
      </div>
      {status && <StatusDot className="shrink-0 pt-0.5 text-sm" {...status} />}
    </li>
  );
}

/** A row's time. A finished run's is the exact minute it finished, in the
 * reader's time zone (with the year only when it isn't this one): the page's
 * range filters on it, so the rows line up with the range ("Dec 1 to 7"). A
 * waiting run says how long it has waited. One piece that wraps whole, never
 * split across lines. */
export function RunWhen({ when }: { when: NonNullable<ReturnType<typeof runTime>> }) {
  return (
    <span className="whitespace-nowrap">
      {when.label}{" "}
      {when.finished ? (
        <LocalTime iso={when.iso} format={TIME_FORMAT.MOMENT} />
      ) : (
        <RelativeTime iso={when.iso} />
      )}
    </span>
  );
}
