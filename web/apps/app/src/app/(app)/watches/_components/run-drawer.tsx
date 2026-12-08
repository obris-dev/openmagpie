"use client";

import { useEffect, useState } from "react";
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
import { Section } from "../../_components/section";
import { runTitle, type RunRow } from "../_lib/run-rows";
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
      title={row ? runTitle(row) : "Run"}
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

/** The post's feed, source and when the run happened (the row's meta line). */
function RunMeta({ row }: { row: RunRow }) {
  const { run, post, feedName } = row;
  const when = run.completed_at ?? run.started_at ?? run.created_at;
  return (
    <MetaLine
      items={[
        ...(feedName ? [{ key: "feed", content: feedName }] : []),
        ...(post?.source_label ? [{ key: "source", content: post.source_label }] : []),
        ...(when ? [{ key: "when", content: <RelativeTime iso={when} /> }] : []),
      ]}
    />
  );
}

/** The drawer's sections, in the mockup's order: the post's link, what the
 * step decided (or where the run stands, or what went wrong), the post's
 * text, and timing. */
function RunBody({ step, row, view }: { step: BoundStep; row: RunRow; view: WatchActionRunView | null }) {
  const { run, post } = row;
  const decision = step.decision(run);
  const error = run.error?.trim();
  const finished = run.completed_at != null;
  return (
    <div className="space-y-6">
      {post?.url && (
        <OutboundLink href={post.url} className="text-sm font-medium text-accent">
          Open post
        </OutboundLink>
      )}
      {decision ? (
        <Section title={step.decisionHeading}>
          <DecisionView decision={decision} />
        </Section>
      ) : !finished ? (
        <Section title="Where it stands">
          <RunNoteText note={step.note(run)} className="pt-3 text-sm text-foreground" />
        </Section>
      ) : run.state === RUN.skipped ? (
        <Section title="Where it stands">
          <p className="pt-3 text-sm text-foreground">Skipped</p>
        </Section>
      ) : (
        error && (
          <Section title="What went wrong">
            <p className="pt-3 text-sm text-foreground [overflow-wrap:anywhere]">{error}</p>
          </Section>
        )
      )}
      {view?.excerpt && (
        <Section title="The post">
          <p className="pt-3 text-sm whitespace-pre-line text-foreground [overflow-wrap:anywhere]">{view.excerpt}</p>
        </Section>
      )}
      <Section title="Timing">
        <DescriptionList items={timing(row, view)} className="grid-cols-2 pt-3" />
      </Section>
    </div>
  );
}

/** A step's decision: its facts as label / value pairs, the values it
 * produced (extract's fields, "not found" faint), and its reason. */
function DecisionView({ decision }: { decision: Decision }) {
  return (
    <div className="space-y-4 pt-3">
      {decision.facts.length > 0 && (
        <DescriptionList
          items={decision.facts.map((fact) => ({ label: fact.label, value: fact.value }))}
          className="grid-cols-2"
        />
      )}
      {decision.values && (
        <dl className="divide-y divide-hairline text-sm">
          {decision.values.map((field) => (
            <div key={field.name} className="flex gap-4 py-2 first:pt-0">
              <dt className="w-32 shrink-0 text-muted [overflow-wrap:anywhere]">{field.name}</dt>
              <dd className="min-w-0 [overflow-wrap:anywhere]">
                {field.value === null ? <span className="text-faint">not found</span> : field.value}
              </dd>
            </div>
          ))}
        </dl>
      )}
      {decision.reason && (
        <div className="text-sm">
          <p className="text-xs font-medium text-muted">Reason</p>
          <p className="mt-1 text-foreground [overflow-wrap:anywhere]">{decision.reason}</p>
        </div>
      )}
    </div>
  );
}

/** When the post was published, when the run was queued and finished, and
 * how many tries (only past one). No "took": a run's start and finish are
 * stamped with its drain tick's one clock reading, so the gap between them
 * isn't how long it took. */
function timing(row: RunRow, view: WatchActionRunView | null) {
  const { run, post } = row;
  const at = (iso: string | null | undefined) =>
    iso ? <LocalTime iso={iso} format={TIME_FORMAT.MINUTE} /> : <span className="text-muted">Not yet</span>;
  return [
    ...(post?.occurred_at ? [{ label: "Published", value: at(post.occurred_at) }] : []),
    { label: "Queued", value: at(run.created_at) },
    { label: "Finished", value: at(run.completed_at) },
    ...(view && view.attempts > 1 ? [{ label: "Attempts", value: String(view.attempts) }] : []),
  ];
}
