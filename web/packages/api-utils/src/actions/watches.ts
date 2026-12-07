import { WatchListResponseSchema } from "@magpie/schema";

import { http } from "../request";
import { LIST_PAGE, apiRoutes, pageAfter } from "../routes";

/** One function per watch endpoint, on the request funnel. Lists are keyset
 * pages: pass the previous page's `next_cursor` as `after`. */
export const watchActions = {
  list: (after?: string | null) => http.get(pageAfter(apiRoutes.watches.index, after, LIST_PAGE), WatchListResponseSchema),
};
