import {
  WatchActionMutationResponseSchema,
  WatchActionRunListResponseSchema,
  WatchActionRunViewSchema,
  WatchInputSchema,
  WatchListResponseSchema,
  WatchMutationResponseSchema,
  WatchViewSchema,
} from "@magpie/schema";
import type { z } from "zod";

import { http } from "../request";
import { LIST_PAGE, apiRoutes, pageAfter, stepRunsParams } from "../routes";
import type { StepRunsFilter } from "../types";

/** A new watch: its name, feeds, on/off and steps (the contract's input). */
export type WatchWrite = z.input<typeof WatchInputSchema>;

/** A change to a watch that leaves its steps alone: any of on/off, name and
 * the whole feed set. */
export type WatchChange = { is_active?: boolean; name?: string; feed_ids?: string[] };

/** One step as a write sends it: its kind and its settings. */
export type StepWrite = { kind: string; config: Record<string, unknown> };

/** One function per watch endpoint, on the request funnel. Lists are keyset
 * pages: pass the previous page's `next_cursor` as `after`. */
export const watchActions = {
  list: (after?: string | null) => http.get(pageAfter(apiRoutes.watches.index, after, LIST_PAGE), WatchListResponseSchema),

  /** Create a watch. Answers it with its steps and feeds. */
  create: (watch: WatchWrite) => http.post(apiRoutes.watches.index, WatchMutationResponseSchema, watch),

  /** Change any of on/off, name and feeds; never the steps. Answers the watch
   * as its page shows it. */
  patch: (id: string, change: WatchChange) => http.patch(apiRoutes.watches.detail(id), WatchViewSchema, change),

  /** Pause or resume. */
  setActive: (id: string, active: boolean) => watchActions.patch(id, { is_active: active }),

  /** Add a step at `rank` (0 is first), or at the end without one. */
  addStep: (id: string, step: StepWrite, rank?: number) =>
    http.post(
      apiRoutes.watches.steps(id),
      WatchActionMutationResponseSchema,
      rank === undefined ? step : { ...step, rank },
    ),

  /** Replace one step's settings; it keeps its id, place and run history. */
  editStep: (stepId: string, step: StepWrite) =>
    http.put(apiRoutes.actions.detail(stepId), WatchActionMutationResponseSchema, step),

  /** Remove one step; the steps after it move up. */
  removeStep: (stepId: string) => http.delete(apiRoutes.actions.detail(stepId)),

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
