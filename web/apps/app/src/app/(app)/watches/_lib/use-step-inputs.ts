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

/** Where the read stands. */
export const STEP_INPUTS_READ = { LOADING: "loading", OK: "ok", ERROR: "error" } as const;

/** Where the fields would be listed, when the read failed (with Retry). */
export const STEP_INPUTS_UNREAD = "Couldn't load the fields.";

type Loaded =
  | { status: typeof STEP_INPUTS_READ.LOADING }
  | { status: typeof STEP_INPUTS_READ.OK; inputs: StepInputsResponse }
  | { status: typeof STEP_INPUTS_READ.ERROR };

export function useStepInputs(watchId: string, kind: WatchActionKind, stepId: string | null): StepInputsRead {
  const [read, setRead] = useState<Loaded>({ status: STEP_INPUTS_READ.LOADING });
  const [attempt, setAttempt] = useState(0);

  useEffect(() => {
    let live = true;
    async function load() {
      const res = stepId ? await watchActions.savedStepInputs(stepId) : await watchActions.stepInputs(watchId, kind);
      if (!live || redirectIfUnauthenticated(res)) return;
      setRead(res.status === RESULT.OK ? { status: STEP_INPUTS_READ.OK, inputs: res.data } : { status: STEP_INPUTS_READ.ERROR });
    }
    void load();
    return () => {
      live = false;
    };
  }, [watchId, kind, stepId, attempt]);

  const retry = useCallback(() => {
    setRead({ status: STEP_INPUTS_READ.LOADING });
    setAttempt((count) => count + 1);
  }, []);
  return { ...read, retry };
}
