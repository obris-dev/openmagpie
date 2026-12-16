"use client";

import { useCallback, useEffect, useState } from "react";
import { RESULT, watchActions } from "@magpie/api-utils";
import type { StepInputsResponse, WatchActionKind } from "@magpie/schema";

import { redirectIfUnauthenticated } from "@/app/_lib/ensure-ok";

/** What a step of `kind` on the watch can take (the item's fields and every
 * step's outputs), read once as its form opens: for saved step `stepId`, its
 * own answer (itself left out), else the watch's for a new step. `retry`
 * reads it again after a failure, keeping the form as it is. */
export type StepInputsRead = Loaded & { retry: () => void };

type Loaded = { status: "loading" } | { status: "ok"; inputs: StepInputsResponse } | { status: "error" };

export function useStepInputs(watchId: string, kind: WatchActionKind, stepId: string | null): StepInputsRead {
  const [read, setRead] = useState<Loaded>({ status: "loading" });
  const [attempt, setAttempt] = useState(0);

  useEffect(() => {
    let live = true;
    async function load() {
      const res = stepId ? await watchActions.savedStepInputs(stepId) : await watchActions.stepInputs(watchId, kind);
      if (!live || redirectIfUnauthenticated(res)) return;
      setRead(res.status === RESULT.OK ? { status: "ok", inputs: res.data } : { status: "error" });
    }
    void load();
    return () => {
      live = false;
    };
  }, [watchId, kind, stepId, attempt]);

  const retry = useCallback(() => {
    setRead({ status: "loading" });
    setAttempt((count) => count + 1);
  }, []);
  return { ...read, retry };
}
