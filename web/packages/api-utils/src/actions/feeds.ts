import {
  FeedItemListResponseSchema,
  FeedListResponseSchema,
  FeedViewSchema,
} from "@magpie/schema";

import { http } from "../request";
import { apiRoutes, pageAfter } from "../routes";

/** One function per feed endpoint, all on the request funnel (an ApiResult,
 * a refresh on a lapsed session). Lists are keyset pages: pass the previous
 * page's `next_cursor` as `after`. */
export const feedActions = {
  list: (after?: string | null) => http.get(pageAfter(apiRoutes.feeds.index, after), FeedListResponseSchema),

  items: (id: string, after?: string | null) =>
    http.get(pageAfter(apiRoutes.feeds.items(id), after), FeedItemListResponseSchema),

  /** Pause (false) or resume (true) polling. Answers the updated detail. */
  setActive: (id: string, active: boolean) =>
    http.patch(apiRoutes.feeds.detail(id), FeedViewSchema, { is_active: active }),
};
