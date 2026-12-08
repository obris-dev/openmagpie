"use client";

import { useEffect, useState, type ReactNode } from "react";
import { RESULT, watchActions } from "@magpie/api-utils";
import type { WatchActionRunView } from "@magpie/schema";
import {
  Button,
  DescriptionList,
  Drawer,
  LocalTime,
  MetaLine,
  RelativeTime,
  Skeleton,
  StatusDot,
  TIME_FORMAT,
} from "@magpie/ui";

import { redirectIfUnauthenticated } from "@/app/_lib/ensure-ok";
import { SLOW_READ_MS } from "@/app/_lib/slow-read";
import { OutboundLink } from "../../_components/outbound-link";
import { runTime, runTitle, type RunRow } from "../_lib/run-rows";
import { OUTCOME_TONE, RUN, outcomeTitle, runOutcome, type BoundStep, type Decision } from "../_lib/steps";
import { RunNoteText } from "./run-note";

const READ = { LOADING: "loading", SLOW: "slow", FAILED: "failed", DONE: "done" } as const;
type Read = (typeof READ)[keyof typeof READ];

/** A run's drawer (DESIGN.md, "A run's drawer"): why it went the way it did.
 * Open while the URL names a run (`runId`, the step page's `?run=`); the
 * last one stays mounted while the panel slides out. A run opened from its
 * row (`seed`) shows at once from what the row already holds, and the full
 * read (its attempts, the post's excerpt) fills in; one opened from a link
 * reads first, showing a skeleton only past `SLOW_READ_MS`. */
export function RunDrawer({
  step,
  stepNumber,
  runId,
  seed,
  onClose,
}: {
  step: BoundStep;
  stepNumber: number;
  runId: string | null;
  seed: RunRow | null;
  onClose: () => void;
}) {
  const [shownId, setShownId] = useState(runId);
  const [shownSeed, setShownSeed] = useState(seed);
  const [view, setView] = useState<WatchActionRunView | null>(null);
  const [read, setRead] = useState<Read>(READ.LOADING);

  // A new run: show it (and keep it while the panel leaves after a close).
  if (runId !== null && runId !== shownId) {
    setShownId(runId);
    setShownSeed(seed);
    setView(null);
    setRead(READ.LOADING);
  }

  // Read the run shown (again on Try again: `tries`). `read` is already
  // LOADING here: a new run starts there, and Try again sets it.
  const [tries, setTries] = useState(0);
  useEffect(() => {
    if (shownId === null) return;
    let cancelled = false;
    const slow = setTimeout(() => {
      if (!cancelled) setRead((now) => (now === READ.LOADING ? READ.SLOW : now));
    }, SLOW_READ_MS);
    async function load(id: string) {
      const res = await watchActions.run(id);
      clearTimeout(slow);
      if (cancelled || redirectIfUnauthenticated(res)) return;
      if (res.status !== RESULT.OK) {
        setRead(READ.FAILED);
        return;
      }
      setView(res.data);
      setRead(READ.DONE);
    }
    void load(shownId);
    return () => {
      cancelled = true;
      clearTimeout(slow);
    };
  }, [shownId, tries]);

  const row: RunRow | null =
    shownSeed ?? (view ? { run: view.run, post: view.feed_item ?? undefined, feedName: view.feed?.name } : null);

  return (
    <Drawer
      open={runId !== null}
      onClose={onClose}
      afterLeave={() => {
        setShownId(null);
        setShownSeed(null);
        setView(null);
      }}
      width="lg"
      wrapTitle
      above={row && <RunStatus step={step} stepNumber={stepNumber} row={row} />}
      title={row ? <RunTitle row={row} /> : "Run"}
      description={row && <RunMeta row={row} />}
    >
      {row ? (
        <RunBody step={step} row={row} view={view} />
      ) : read === READ.FAILED ? (
        <div className="space-y-3 text-sm">
          <p className="text-foreground">This run couldn&apos;t be loaded: it may no longer be here.</p>
          <Button
            variant="outline"
            size="sm"
            onClick={() => {
              setRead(READ.LOADING);
              setTries((n) => n + 1);
            }}
          >
            Try again
          </Button>
        </div>
      ) : read === READ.SLOW ? (
        <div className="space-y-3" role="status">
          <span className="sr-only">Loading the run…</span>
          <Skeleton className="h-5 w-2/3" />
          <Skeleton className="h-20 w-full" />
        </div>
      ) : null}
    </Drawer>
  );
}

/** The post's title, linking out to it (icon first, as its row's does). */
function RunTitle({ row }: { row: RunRow }) {
  const title = runTitle(row);
  return row.post?.url ? <OutboundLink href={row.post.url}>{title}</OutboundLink> : title;
}

/** The line over the title: the run's outcome as a dot and a word, and which
 * step it belongs to. */
function RunStatus({ step, stepNumber, row }: { step: BoundStep; stepNumber: number; row: RunRow }) {
  const outcome = runOutcome(step.step, row.run);
  return (
    <MetaLine
      items={[
        ...(outcome
          ? [{ key: "outcome", content: <StatusDot label={outcomeTitle(outcome)} tone={OUTCOME_TONE[outcome.key]} /> }]
          : []),
        { key: "step", content: `Step ${stepNumber}: ${step.label}` },
      ]}
    />
  );
}

/** The post's own line under its title: its feed, source and when it was
 * published (the post's time; the run's is under "Timing"). */
function RunMeta({ row }: { row: RunRow }) {
  const { post, feedName } = row;
  return (
    <MetaLine
      items={[
        ...(feedName ? [{ key: "feed", content: feedName }] : []),
        ...(post?.source_label ? [{ key: "source", content: post.source_label }] : []),
        ...(post?.occurred_at
          ? [{ key: "published", content: <>Published <RelativeTime iso={post.occurred_at} /></> }]
          : []),
      ]}
    />
  );
}

/** The drawer's body, one level of small labels and no section headings
 * (the status line already says how it went): where a run without a
 * decision stands (its note, or the error); the step's facts and the run's
 * time in one grid; extract's values; the reason; the post's own text. */
function RunBody({ step, row, view }: { step: BoundStep; row: RunRow; view: WatchActionRunView | null }) {
  const { run } = row;
  const decision = step.decision(run);
  const error = run.error?.trim();
  const finished = run.completed_at != null;
  const facts = [
    ...(decision?.facts.map((fact) => ({ label: fact.label, value: fact.value })) ?? []),
    ...timing(row, view),
  ];
  return (
    <div className="space-y-5">
      {decision ? null : !finished ? (
        <RunNoteText note={step.note(run)} className="text-sm text-foreground" />
      ) : run.state === RUN.skipped ? (
        <p className="text-sm text-foreground">Skipped</p>
      ) : (
        error && <p className="text-sm text-foreground [overflow-wrap:anywhere]">{error}</p>
      )}
      <DescriptionList items={facts} className="grid-cols-2" />
      {decision?.values && <FieldValues values={decision.values} />}
      {decision?.reason && <Labelled label="Reason">{decision.reason}</Labelled>}
      {view?.excerpt && (
        <Labelled label="The post">
          <span className="whitespace-pre-line">{view.excerpt}</span>
        </Labelled>
      )}
    </div>
  );
}

/** One full-width label / value pair, styled as `DescriptionList`'s. */
function Labelled({ label, children }: { label: string; children: ReactNode }) {
  return (
    <div className="text-sm">
      <p className="text-xs font-medium text-muted">{label}</p>
      <p className="mt-1 text-foreground [overflow-wrap:anywhere]">{children}</p>
    </div>
  );
}

/** Extract's values, every field ("not found" faint). */
function FieldValues({ values }: { values: NonNullable<Decision["values"]> }) {
  return (
    <dl className="divide-y divide-hairline text-sm">
      {values.map((field) => (
        <div key={field.name} className="flex gap-4 py-2 first:pt-0">
          <dt className="w-32 shrink-0 text-muted [overflow-wrap:anywhere]">{field.name}</dt>
          <dd className="min-w-0 [overflow-wrap:anywhere]">
            {field.value === null ? <span className="text-faint">not found</span> : field.value}
          </dd>
        </div>
      ))}
    </dl>
  );
}

/** The run's one time (`runTime`: Processed or Queued, as its row says it)
 * and how many tries (only past one). */
function timing(row: RunRow, view: WatchActionRunView | null) {
  const when = runTime(row.run);
  return [
    ...(when ? [{ label: when.label, value: <LocalTime iso={when.iso} format={TIME_FORMAT.MINUTE} /> }] : []),
    ...(view && view.attempts > 1 ? [{ label: "Attempts", value: String(view.attempts) }] : []),
  ];
}
