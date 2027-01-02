"use client";

import { RESULT, watchActions } from "@magpie/api-utils";
import type { StepInputsResponse, WatchActionKind } from "@magpie/schema";

import { redirectIfUnauthenticated } from "@/app/_lib/ensure-ok";

import { newStepRank, type StepPlace } from "./step-forms";
import { READ, useRead } from "./use-read";

/** What a step of `kind` on the watch can take (the item's fields and the
 * outputs of the steps above it), read once as its form opens: for saved
 * step `stepId`, its own answer, else the watch's for a new step going in at
 * `rank` (null: last). `retry` reads it again after a failure, keeping the
 * form as it is. */
export type StepInputsRead = Loaded & { retry: () => void };

/** Where the read stands. */
export const STEP_INPUTS_READ = READ;

/** Where the fields would be listed, when the read failed (with Retry). */
export const STEP_INPUTS_UNREAD = "Couldn't load the fields.";

/** Where a step's fields read is for: the saved step, or where a new one
 * goes (null: last, named nowhere). */
export type InputsPlace = { stepId: string; rank: null } | { stepId: null; rank: number | null };

export function inputsPlace(place: StepPlace): InputsPlace {
  return place.stepId !== undefined ? { stepId: place.stepId, rank: null } : { stepId: null, rank: newStepRank(place) };
}

type Loaded =
  | { status: typeof STEP_INPUTS_READ.LOADING }
  | { status: typeof STEP_INPUTS_READ.OK; inputs: StepInputsResponse }
  | { status: typeof STEP_INPUTS_READ.ERROR };

export function useStepInputs(
  watchId: string,
  kind: WatchActionKind,
  { stepId, rank }: InputsPlace,
): StepInputsRead {
  const { read, retry } = useRead<StepInputsResponse>(`${watchId}:${kind}:${stepId}:${rank}`, async () => {
    const res = stepId ? await watchActions.savedStepInputs(stepId) : await watchActions.stepInputs(watchId, kind, rank);
    if (redirectIfUnauthenticated(res)) return null;
    return res.status === RESULT.OK ? { status: READ.OK, data: res.data } : { status: READ.ERROR, failure: undefined };
  });
  return read.status === READ.OK ? { status: READ.OK, inputs: read.data, retry } : { ...read, retry };
}
