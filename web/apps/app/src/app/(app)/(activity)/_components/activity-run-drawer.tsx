"use client";

import { useEffect, useMemo, useRef, useState } from "react";
import { useRouter } from "next/navigation";
import { RESULT, watchActions, webRoutes } from "@magpie/api-utils";
import type { WatchView } from "@magpie/schema";

import { redirectIfUnauthenticated } from "@/app/_lib/ensure-ok";
import { RunDrawer } from "../../watches/_components/run-drawer";
import type { RunRow } from "../../watches/_lib/run-rows";
import { bindChain, type ChainStep } from "../../watches/_lib/steps";

/** Where a run sits: its watch and its step. */
type Place = { watchId: string; stepId: string };

/** The drawer one run opens. */
type Shown = { watchId: string; chain: ChainStep[]; here: ChainStep };

/** A run's drawer on Activity: the same drawer a step's page opens, over
 * the run's watch's chain. Its watch is read when a run of it first opens
 * (then kept for the visit); a run opened from a link, with no row to say
 * where it sits, is read first for that. A run that's gone, or whose step
 * was removed since, closes again; a watch that can't be read sends the
 * reader to the run on its step's page, which says what's wrong. */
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
  const router = useRouter();
  const close = useRef(onClose);
  useEffect(() => {
    close.current = onClose;
  });

  const [places, setPlaces] = useState<Map<string, Place>>(() => new Map());
  const [watches, setWatches] = useState<Map<string, WatchView>>(() => new Map());
  const place: Place | null =
    runId === null
      ? null
      : seed?.run.id === runId
        ? { watchId: seed.run.watch_id, stepId: seed.run.action_id }
        : (places.get(runId) ?? null);
  const watchId = place?.watchId ?? null;
  const stepId = place?.stepId ?? null;

  // A run opened from a link: read where it sits.
  useEffect(() => {
    if (runId === null || watchId !== null) return;
    let cancelled = false;
    void watchActions.run(runId).then((res) => {
      if (cancelled || redirectIfUnauthenticated(res)) return;
      if (res.status === RESULT.OK) {
        const { watch_id, action_id } = res.data.run;
        setPlaces((had) => new Map(had).set(runId, { watchId: watch_id, stepId: action_id }));
      } else close.current();
    });
    return () => {
      cancelled = true;
    };
  }, [runId, watchId]);

  // The run's watch, once per visit.
  const watch = watchId === null ? undefined : watches.get(watchId);
  useEffect(() => {
    if (watchId === null || stepId === null || watch !== undefined) return;
    let cancelled = false;
    void watchActions.get(watchId).then((res) => {
      if (cancelled || redirectIfUnauthenticated(res)) return;
      if (res.status === RESULT.OK) setWatches((had) => new Map(had).set(watchId, res.data));
      else router.push(webRoutes.watchStep(watchId, stepId, { run: runId ?? undefined }));
    });
    return () => {
      cancelled = true;
    };
  }, [watchId, stepId, watch, runId, router]);

  const chain = useMemo(
    () => (watch ? bindChain(watch.actions ?? [], { watchPaused: !watch.is_active }) : null),
    [watch],
  );
  const here = chain?.find((step) => step.bound.step.id === stepId);

  // A step removed since: its runs have no drawer here.
  useEffect(() => {
    if (chain && runId !== null && here === undefined) close.current();
  }, [chain, here, runId]);

  // The run shown, kept while the panel leaves after a close.
  const [shown, setShown] = useState<Shown | null>(null);
  if (chain && here && watchId !== null && (shown?.here !== here || shown.chain !== chain)) {
    setShown({ watchId, chain, here });
  }
  if (shown === null) return null;
  return (
    <RunDrawer
      watchId={shown.watchId}
      chain={shown.chain}
      here={shown.here}
      // Open once its chain is ready (the row stays on the list meanwhile).
      runId={here ? runId : null}
      seed={seed}
      onClose={onClose}
    />
  );
}
