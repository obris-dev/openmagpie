import {
  FeedItemListResponseSchema,
  FeedListResponseSchema,
  FeedViewSchema,
  SourceListResponseSchema,
} from "@magpie/schema";

import { http } from "../request";
import { apiRoutes, pageAfter } from "../routes";

// How many rows a list page shows (feeds, a feed's items, its sources).
export const LIST_PAGE_SIZE = 50;
/** The query every list read sends, the server's first page and the client's
 * next ones alike. (Without a limit the sources endpoint answers every
 * source, which export / set rely on, so the web always asks for a page.) */
export const LIST_PAGE = { limit: String(LIST_PAGE_SIZE) };
/** The feed detail without its source rows, just their count: the shape the
 * feed page's header reads and Pause / Resume answers with. */
export const FEED_LEAN = { sources: "none" };

/** One function per feed endpoint, all on the request funnel (an ApiResult,
 * a refresh on a lapsed session). Lists are keyset pages: pass the previous
 * page's `next_cursor` as `after`. */
export const feedActions = {
  list: (after?: string | null) => http.get(pageAfter(apiRoutes.feeds.index, after, LIST_PAGE), FeedListResponseSchema),

  items: (id: string, after?: string | null) =>
    http.get(pageAfter(apiRoutes.feeds.items(id), after, LIST_PAGE), FeedItemListResponseSchema),

  sources: (id: string, after?: string | null) =>
    http.get(pageAfter(apiRoutes.feeds.sources(id), after, LIST_PAGE), SourceListResponseSchema),

  /** Pause (false) or resume (true) polling. Answers the updated detail,
   * lean (the source count, not the rows). */
  setActive: (id: string, active: boolean) =>
    http.patch(pageAfter(apiRoutes.feeds.detail(id), null, FEED_LEAN), FeedViewSchema, { is_active: active }),
};
