"use client";

import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { FAILURE, RESULT, watchActions, webRoutes } from "@magpie/api-utils";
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
import { ClampedText } from "../../_components/clamped-text";
import { OutboundLink } from "../../_components/outbound-link";
import { carriedLabel, deliveryFacts } from "../_lib/run-delivery";
import { rangeOf } from "../_lib/range";
import { runTime, runTitle, type RunRow } from "../_lib/run-rows";
import { stepName, type BoundStep, type ChainStep } from "../_lib/steps";
import { NamedValueList } from "./named-list";
import { RunNoteText } from "./run-note";
import { WatchRunJourney } from "./watch-run-journey";

const READ = { LOADING: "loading", SLOW: "slow", MISSING: "missing", FAILED: "failed", DONE: "done" } as const;
type Read = (typeof READ)[keyof typeof READ];

/** A run's drawer (DESIGN.md, "A run's drawer"): why it went the way it did.
 * Open while the URL names a run (`runId`, the step page's `?run=`); the
 * last one stays mounted while the panel slides out. A run opened from its
 * row (`seed`) shows at once from what the row already holds, until the
 * read lands and replaces it (the run as it is now, the post's excerpt and
 * its journey); one opened from a link reads first, showing a skeleton only
 * past `SLOW_READ_MS`. */
export function RunDrawer({
  watchId,
  chain,
  here,
  runId,
  seed,
  onClose,
}: {
  watchId: string;
  /** The watch's chain bound once (with its paused state: a run's status,
   * note and journey all read it from here) (a post's journey names every step). */
  chain: ChainStep[];
  /** This page's step in it: the runs it opens are this step's. */
  here: ChainStep;
  runId: string | null;
  seed: RunRow | null;
  onClose: () => void;
}) {
  const step = here.bound;
  const [shownId, setShownId] = useState(runId);
  const [shownSeed, setShownSeed] = useState(seed);
  const [view, setView] = useState<WatchActionRunView | null>(null);
  const [read, setRead] = useState<Read>(READ.LOADING);
  const router = useRouter();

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
        setRead(res.status === RESULT.ERROR && res.reason === FAILURE.MISSING ? READ.MISSING : READ.FAILED);
        return;
      }
      // A run of another step (a hand-edited link): open it on its own step's
      // page rather than read it with this step's settings.
      const { run } = res.data;
      if (run.action_id !== step.step.id) {
        // On the page's range (read from the URL now: not a dependency).
        const range = rangeOf(new URLSearchParams(window.location.search));
        router.replace(webRoutes.watchStep(run.watch_id, run.action_id, { ...range, run: run.id }));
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
  }, [shownId, tries, step.step.id, router]);

  // The read wins once it lands: the row's copy is only what the list read
  // earlier (a waiting run may have finished since), so it covers the gap
  // until then and no longer.
  const row: RunRow | null = view
    ? { run: view.run, post: view.feed_item ?? undefined, feedName: view.feed?.name }
    : shownSeed;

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
      above={row && <RunStatus here={here} row={row} />}
      title={row ? <RunTitle row={row} /> : "Run"}
      description={row && <RunMeta row={row} />}
    >
      {row ? (
        // Keyed by run: an expanded list or value ("Show all", "Show more")
        // starts folded for the next run, not carried over from this one.
        <RunBody key={row.run.id} watchId={watchId} chain={chain} step={step} row={row} view={view} />
      ) : read === READ.MISSING ? (
        // Gone (deleted, or a wrong link): asking again won't bring it back.
        <p className="text-sm text-foreground">This run is no longer here.</p>
      ) : read === READ.FAILED ? (
        // As a list's failed page reads (ListFooter): the error, and Retry.
        <div className="flex items-center justify-between gap-3 text-sm">
          <p role="alert" className="text-danger">
            The run couldn&apos;t be loaded.
          </p>
          <Button
            variant="outline"
            size="sm"
            onClick={() => {
              setRead(READ.LOADING);
              setTries((n) => n + 1);
            }}
          >
            Retry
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
  return row.post?.url ? (
    <OutboundLink href={row.post.url} clamp>
      {title}
    </OutboundLink>
  ) : (
    <span className="line-clamp-2">{title}</span>
  );
}

/** The line over the title: the run's outcome as a dot and a word, and which
 * step it belongs to. */
function RunStatus({ here, row }: { here: ChainStep; row: RunRow }) {
  const { bound: step, number: stepNumber } = here;
  const status = step.status(row.run);
  return (
    <MetaLine
      items={[
        ...(status ? [{ key: "outcome", content: <StatusDot {...status} /> }] : []),
        { key: "step", content: stepName(stepNumber, step.label) },
      ]}
    />
  );
}

/** The post's own line under its title: its feed, source and when it was
 * published (the post's time; the run's is in the body, "Processed" or
 * "Queued"). */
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
 * (the status line already says how it went): where a waiting run stands
 * (its note, as its row says it); one grid of the step's facts, the run's
 * time, then where a delivery went (it comes with the full read, so it adds
 * a row below); extract's values; what a delivery sent (or tried to); the
 * reason (a filter's, or a failure's error); the post's own text; and last
 * its journey through the watch. */
function RunBody({
  watchId,
  chain,
  step,
  row,
  view,
}: {
  watchId: string;
  chain: ChainStep[];
  step: BoundStep;
  row: RunRow;
  view: WatchActionRunView | null;
}) {
  const { run } = row;
  const decision = step.decision(run);
  const facts = [
    ...(decision?.facts.map((fact) => ({ label: fact.label, value: fact.value })) ?? []),
    ...timing(row),
    // After the time: the delivery comes with the full read, so it adds a row
    // below rather than moving what the drawer opened with.
    ...deliveryFacts(view?.delivery ?? null),
  ];
  // What its delivery sent for this post, as it went (read from the stored
  // body; OpenBower's columns, a webhook's fields).
  const delivered = view?.delivery?.item;
  const sent = delivered ? Object.entries(delivered).map(([name, value]) => ({ name, value })) : null;
  // The post's way through the watch (none from an API older than the field).
  const journey = view?.journey ?? [];
  // Full width, one under the other: the step's long facts (a log's line),
  // its reason, and the post's own text.
  const prose = [
    // A long line (a log's, every field it sends) cuts at a few lines.
    ...(decision?.lines ?? []).map((line) => ({ label: line.label, value: <ClampedText text={line.value} label={line.label} /> })),
    ...(decision?.reason ? [{ label: "Reason", value: decision.reason }] : []),
    ...(view?.excerpt ? [{ label: "The post", value: view.excerpt }] : []),
  ];
  return (
    <div className="space-y-5">
      {/* No decision (still waiting): the run's note, the same words as its
          row (nothing for a plain wait: the status says it). */}
      {!decision && <RunNoteText note={step.note(run)} className="text-sm text-foreground [overflow-wrap:anywhere]" />}
      <DescriptionList items={facts} className="grid-cols-2" />
      {decision?.values && <NamedValueList values={decision.values} label="the fields it looked for" />}
      {sent && sent.length > 0 && (
        <DescriptionList
          items={[
            {
              label: carriedLabel(view?.delivery ?? null),
              value: <NamedValueList values={sent} label={carriedLabel(view?.delivery ?? null)} missing="empty" />,
            },
          ]}
          // One track that can shrink, so a long value wraps inside the drawer.
          className="grid-cols-1"
        />
      )}
      {prose.length > 0 && <DescriptionList items={prose} />}
      {/* Last, below the post's capped text: where the post has been and
          where it can go next, for a waiting run too (a way to the other
          steps' runs). */}
      {journey.length > 0 && (
        <DescriptionList
          items={[
            {
              label: "Journey",
              value: <WatchRunJourney
                  watchId={watchId}
                  chain={chain}
                  journey={journey}
                  currentRunId={run.id}
                />,
            },
          ]}
          // One track that can shrink: a long note cuts short instead of
          // widening the list past the drawer.
          className="grid-cols-1"
        />
      )}
    </div>
  );
}

/** The run's one time (`runTime`: Processed or Queued, as its row says it).
 * No count of tries: a retry that went through is the server's business,
 * and one still coming or given up says so in its note or reason. */
function timing(row: RunRow) {
  const when = runTime(row.run);
  return when ? [{ label: when.label, value: <LocalTime iso={when.iso} format={TIME_FORMAT.MOMENT} /> }] : [];
}
