"use client";

import { useEffect, useMemo, useState } from "react";
import { RESULT, isGone, watchActions } from "@magpie/api-utils";
import type { WatchView } from "@magpie/schema";
import { Drawer, Skeleton } from "@magpie/ui";

import { redirectIfUnauthenticated } from "@/app/_lib/ensure-ok";
import { SLOW_READ_MS } from "@/app/_lib/slow-read";
import { ReadFailed } from "../../_components/read-failed";
import { RunDrawer } from "../../watches/_components/run-drawer";
import type { RunRow } from "../../watches/_lib/run-rows";
import { bindChain, type ChainStep } from "../../watches/_lib/steps";

/** Where a run sits (its watch and step), and the row its own read gave when
 * it was opened from a link. */
type Place = { watchId: string; stepId: string; row: RunRow | null };

/** The drawer one run opens. */
type Shown = { watchId: string; chain: ChainStep[]; here: ChainStep; row: RunRow | null };

/** Why a run's drawer can't open yet, or at all. */
const WAIT = { LOADING: "loading", SLOW: "slow", GONE: "gone", STEP_GONE: "step_gone", FAILED: "failed" } as const;
type Wait = (typeof WAIT)[keyof typeof WAIT];

/** A run's drawer on Activity: the same drawer a step's page opens, over the
 * run's watch's chain. Its watch is read when a run of it first opens (then
 * kept for the visit); a run opened from a link, with no row to say where it
 * sits, is read first for that, and its read starts the drawer full. Until
 * both are in, a drawer of its own says what's happening: nothing at first,
 * a skeleton past `SLOW_READ_MS`, "no longer here" for a run that's gone,
 * which step was removed for a run whose step was, and Couldn't load with
 * Retry for a read that failed. */
export function ActivityRunDrawer({
  runId,
  seed,
  onClose,
}: {
  runId: string | null;
  /** The row the run was opened from, if any: it says where the run sits
   * and starts the drawer full. */
  seed: RunRow | null;
  onClose: () => void;
}) {
  const [places, setPlaces] = useState<Map<string, Place>>(() => new Map());
  const [watches, setWatches] = useState<Map<string, WatchView>>(() => new Map());
  const [wait, setWait] = useState<Wait>(WAIT.LOADING);
  const [tries, setTries] = useState(0);
  const place: Place | null =
    runId === null
      ? null
      : seed?.run.id === runId
        ? { watchId: seed.run.watch_id, stepId: seed.run.action_id, row: seed }
        : (places.get(runId) ?? null);
  const watchId = place?.watchId ?? null;
  const stepId = place?.stepId ?? null;
  const watch = watchId === null ? undefined : watches.get(watchId);

  // A new run, or Retry: waiting again (past SLOW_READ_MS, a skeleton).
  const opening = runId === null ? null : `${runId}:${tries}`;
  const [waitingFor, setWaitingFor] = useState(opening);
  if (opening !== null && opening !== waitingFor) {
    setWaitingFor(opening);
    setWait(WAIT.LOADING);
  }
  useEffect(() => {
    if (runId === null) return;
    const slow = setTimeout(() => setWait((now) => (now === WAIT.LOADING ? WAIT.SLOW : now)), SLOW_READ_MS);
    return () => clearTimeout(slow);
  }, [runId, tries]);

  // A run opened from a link: read where it sits (and what it is).
  useEffect(() => {
    if (runId === null || watchId !== null) return;
    let cancelled = false;
    async function load(id: string) {
      const res = await watchActions.run(id);
      if (cancelled || redirectIfUnauthenticated(res)) return;
      if (res.status !== RESULT.OK) {
        setWait(isGone(res) ? WAIT.GONE : WAIT.FAILED);
        return;
      }
      const { run, feed_item, feed } = res.data;
      const row: RunRow = { run, post: feed_item ?? undefined, feedName: feed?.name };
      setPlaces((had) => new Map(had).set(id, { watchId: run.watch_id, stepId: run.action_id, row }));
    }
    void load(runId);
    return () => {
      cancelled = true;
    };
  }, [runId, watchId, tries]);

  // The run's watch, once per visit.
  useEffect(() => {
    if (watchId === null || watch !== undefined) return;
    let cancelled = false;
    async function load(id: string) {
      const res = await watchActions.get(id);
      if (cancelled || redirectIfUnauthenticated(res)) return;
      if (res.status !== RESULT.OK) {
        setWait(isGone(res) ? WAIT.GONE : WAIT.FAILED);
        return;
      }
      setWatches((had) => new Map(had).set(id, res.data));
    }
    void load(watchId);
    return () => {
      cancelled = true;
    };
  }, [watchId, watch, tries]);

  const chain = useMemo(
    () => (watch ? bindChain(watch.actions ?? [], { watchPaused: !watch.is_active }) : null),
    [watch],
  );
  const here = chain?.find((step) => step.bound.step.id === stepId);
  // A step removed since: its runs have no drawer here (their rows don't link).
  const stepGone = chain !== null && runId !== null && here === undefined;

  // The run shown, kept while the panel leaves after a close.
  const [shown, setShown] = useState<Shown | null>(null);
  if (chain && here && watchId !== null && (shown?.here !== here || shown.chain !== chain)) {
    setShown({ watchId, chain, here, row: place?.row ?? null });
  }
  const ready = shown !== null && here !== undefined && runId !== null;
  return (
    <>
      {shown && (
        <RunDrawer
          watchId={shown.watchId}
          chain={shown.chain}
          here={shown.here}
          // Open once its chain is ready (the row stays on the list meanwhile).
          runId={ready ? runId : null}
          seed={shown.row}
          onClose={onClose}
        />
      )}
      <Drawer
        open={runId !== null && !ready && (stepGone || wait !== WAIT.LOADING)}
        onClose={onClose}
        width="lg"
        title="Run"
      >
        {stepGone ? (
          <p className="text-sm text-foreground">This run&apos;s step was removed.</p>
        ) : wait === WAIT.GONE ? (
          <p className="text-sm text-foreground">This run is no longer here.</p>
        ) : wait === WAIT.FAILED ? (
          <ReadFailed words="Couldn't load the run." onRetry={() => setTries((n) => n + 1)} />
        ) : (
          <div className="space-y-3" role="status">
            <span className="sr-only">Loading the run…</span>
            <Skeleton className="h-5 w-2/3" />
            <Skeleton className="h-20 w-full" />
          </div>
        )}
      </Drawer>
    </>
  );
}
