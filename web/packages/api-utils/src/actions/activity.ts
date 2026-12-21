import { ActivityListResponseSchema } from "@magpie/schema";

import { http } from "../request";
import { activityParams, apiRoutes, pageAfter, type ActivityView } from "../routes";
import type { ActivityList } from "../types";

/** Activity across the account's watches, on the request funnel. A list is
 * keyset pages: pass the previous page's `next_cursor` as `after`. */
export const activityActions = {
  /** One list's runs, newest first, over the view's range and watch. */
  list: (list: ActivityList, after?: string | null, view: ActivityView = {}, signal?: AbortSignal) =>
    http.get(pageAfter(apiRoutes.activity.list, after, activityParams(list, view)), ActivityListResponseSchema, signal),
};
