import {
  WatchActionRunListResponseSchema,
  WatchActionRunViewSchema,
  WatchListResponseSchema,
  WatchViewSchema,
} from "@magpie/schema";

import { http } from "../request";
import { LIST_PAGE, apiRoutes, pageAfter, stepRunsParams } from "../routes";
import type { StepRunsFilter } from "../types";

/** One function per watch endpoint, on the request funnel. Lists are keyset
 * pages: pass the previous page's `next_cursor` as `after`. */
export const watchActions = {
  list: (after?: string | null) => http.get(pageAfter(apiRoutes.watches.index, after, LIST_PAGE), WatchListResponseSchema),

  /** Pause or resume. Answers the watch as its page shows it. */
  setActive: (id: string, active: boolean) =>
    http.patch(apiRoutes.watches.detail(id), WatchViewSchema, { is_active: active }),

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
