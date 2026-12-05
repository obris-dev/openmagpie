import {
  FeedItemListResponseSchema,
  FeedListResponseSchema,
  FeedViewSchema,
  SourceListResponseSchema,
} from "@magpie/schema";

import { http } from "../request";
import { apiRoutes, pageAfter } from "../routes";

// A feed's sources as the web reads them: pages of 50, in configured order.
// (Without a limit the API answers every source, which export / set rely on.)
export const SOURCES_PAGE = { limit: "50" } as const;

/** One function per feed endpoint, all on the request funnel (an ApiResult,
 * a refresh on a lapsed session). Lists are keyset pages: pass the previous
 * page's `next_cursor` as `after`. */
export const feedActions = {
  list: (after?: string | null) => http.get(pageAfter(apiRoutes.feeds.index, after), FeedListResponseSchema),

  items: (id: string, after?: string | null) =>
    http.get(pageAfter(apiRoutes.feeds.items(id), after), FeedItemListResponseSchema),

  sources: (id: string, after?: string | null) =>
    http.get(pageAfter(apiRoutes.feeds.sources(id), after, SOURCES_PAGE), SourceListResponseSchema),

  /** Pause (false) or resume (true) polling. Answers the updated detail. */
  setActive: (id: string, active: boolean) =>
    http.patch(apiRoutes.feeds.detail(id), FeedViewSchema, { is_active: active }),
};
