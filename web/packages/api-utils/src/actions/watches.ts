import {
  BowerConnectNewSchema,
  BowerConnectResponseSchema,
  WatchActionMutationResponseSchema,
  WatchChangeInputSchema,
  WatchActionRunListResponseSchema,
  WatchActionRunViewSchema,
  StepInputsResponseSchema,
  WatchInputSchema,
  WatchListResponseSchema,
  WatchMutationResponseSchema,
  WatchChangeResponseSchema,
  WatchViewSchema,
  StepTestResponseSchema,
} from "@magpie/schema";
import type { StepMoveInput, WatchActionKind } from "@magpie/schema";
import type { z } from "zod";

import { http } from "../request";
import { LIST_PAGE, apiRoutes, pageAfter, stepRunsParams } from "../routes";
import type { StepRunsFilter } from "../types";

/** A new watch: its name, feeds, on/off and steps (the contract's input). */
export type WatchWrite = z.input<typeof WatchInputSchema>;

/** A change to a watch that leaves its steps alone: any of on/off, name and
 * the whole feed set, and with a start, `occurred_since`. The contract's own
 * shape (`WatchChangeInput`), the one the server validates with and the CLI
 * builds from. */
export type WatchChange = z.input<typeof WatchChangeInputSchema>;

/** One step as the contract takes it, for a built-in kind (the plugin
 * fallback, which takes any kind, is left out so a kind and its settings must
 * match). Without the chain's own `id` and `rank`: an add sends its place
 * separately, an edit is addressed by the step's id. */
type StepInput = NonNullable<z.input<typeof WatchInputSchema>["actions"]>[number];
type BuiltInStep = Extract<StepInput, { kind?: WatchActionKind }>;
type WithoutPlace<T> = T extends unknown ? Omit<T, "id" | "rank"> : never;
export type StepWrite = WithoutPlace<BuiltInStep>;

/** A new signal for an OpenBower step, made from its columns: its name, each
 * column's name and what fills it, the step's timing, and the step it's for
 * (`step_id`) or where a new one goes (`rank`). The contract's input. */
export type BowerConnectNewWrite = z.input<typeof BowerConnectNewSchema>;

/** One function per watch endpoint, on the request funnel. Lists are keyset
 * pages: pass the previous page's `next_cursor` as `after`. */
export const watchActions = {
  list: (after?: string | null) => http.get(pageAfter(apiRoutes.watches.index, after, LIST_PAGE), WatchListResponseSchema),

  /** One watch as its page shows it, its steps included. */
  get: (id: string) => http.get(apiRoutes.watches.detail(id), WatchViewSchema),

  /** Create a watch. Answers it with its steps and feeds. */
  create: (watch: WatchWrite) => http.post(apiRoutes.watches.index, WatchMutationResponseSchema, watch),

  /** Change any of on/off, name and feeds; never the steps. Answers the watch
   * as its page shows it. */
  patch: (id: string, change: WatchChange) => http.patch(apiRoutes.watches.detail(id), WatchChangeResponseSchema, change),

  /** Pause or resume. */
  setActive: (id: string, active: boolean) => watchActions.patch(id, { is_active: active }),

  /** Start a paused watch; with `occurredSince` (`90m`, `2h`) its first step
   * also goes over the posts its feeds have from that long ago that it
   * hasn't run on. A running watch is a 409 at `detail`. */
  start: (id: string, occurredSince: string | null) =>
    watchActions.patch(id, occurredSince ? { is_active: true, occurred_since: occurredSince } : { is_active: true }),

  /** Add a step at `rank` (0 is first), or at the end without one. */
  addStep: (id: string, step: StepWrite, rank?: number) =>
    http.post(
      apiRoutes.watches.steps(id),
      WatchActionMutationResponseSchema,
      rank === undefined ? step : { ...step, rank },
    ),

  /** Send a test from a delivery step (webhook, OpenBower): what it would
   * send, to where it sends. `step` is as its form would save it (its kind
   * and settings together, the contract's `StepTestInput`); `stepId`, for a
   * saved step, keeps its masked secrets. A failed send is still a 200 (`ok`
   * false, with its status or what went wrong, and what the receiver said). */
  testStep: (id: string, step: StepWrite, stepId?: string) =>
    http.post(apiRoutes.watches.stepTest(id), StepTestResponseSchema, { ...step, id: stepId ?? "" }),

  /** Make a new signal from an OpenBower step's columns, save it in
   * Settings, then add the step (or point `step_id` at it). A dry run makes
   * nothing and answers what it would: with no columns named, the starting
   * ones (the earlier steps' outputs, then the post's title and url) and the
   * name it would be saved as. A step not saved after the signal is a 409
   * `step_not_saved` carrying the saved signal; no usable connection, the
   * coded 409 `ConnectionNeededResponse`. */
  connectBower: (id: string, signal: BowerConnectNewWrite, { dryRun = false }: { dryRun?: boolean } = {}) =>
    http.post(apiRoutes.watches.connectBower(id, { dryRun }), BowerConnectResponseSchema, signal),

  /** Replace one step's settings; it keeps its id, place and run history. */
  editStep: (stepId: string, step: StepWrite) =>
    http.put(apiRoutes.actions.detail(stepId), WatchActionMutationResponseSchema, step),

  /** What a step of `kind` added to the watch could take (a step form's
   * choices): the item's fields and the outputs of the steps above where it
   * goes in (`rank`; null, last), with their place. */
  stepInputs: (id: string, kind: WatchActionKind, rank: number | null = null) =>
    http.get(apiRoutes.watches.inputs(id, kind, rank), StepInputsResponseSchema),

  /** What saved step `stepId` can take: the same answer, at its own place. */
  savedStepInputs: (stepId: string) => http.get(apiRoutes.actions.inputs(stepId), StepInputsResponseSchema),

  /** Remove one step; the steps after it move up. */
  removeStep: (stepId: string) => http.delete(apiRoutes.actions.detail(stepId)),

  /** Move one step to `rank` (its place once moved); the steps between shift
   * by one. Refused (a 400 `StepOutOfOrderResponse`, naming the steps in the
   * way) when it would run before a step whose values it takes, or after one
   * taking its values; a 409 when the step is no longer at `fromRank`, where
   * the list it was moved from had it. */
  moveStep: (stepId: string, rank: number, fromRank: number) =>
    http.post(apiRoutes.actions.move(stepId), WatchActionMutationResponseSchema, {
      rank,
      from_rank: fromRank,
    } satisfies StepMoveInput),

  /** A page of one step's runs, newest first, narrowed by `filter` (an
   * outcome tab's). */
  stepRuns: (stepId: string, after?: string | null, filter?: StepRunsFilter, signal?: AbortSignal) =>
    http.get(
      pageAfter(apiRoutes.actions.runs(stepId), after, stepRunsParams(filter)),
      WatchActionRunListResponseSchema,
      signal,
    ),

  /** One run in full: the run, its post, feed and step, and the post's
   * excerpt (a run's drawer). */
  run: (runId: string) => http.get(apiRoutes.actions.run(runId), WatchActionRunViewSchema),

  /** Delete the watch with its steps and their run history. */
  remove: (id: string) => http.delete(apiRoutes.watches.detail(id)),
};
