import {
  WebhookInputSchema,
  WebhookListResponseSchema,
  WebhookMutationResponseSchema,
  WebhookUsedByResponseSchema,
  WebhookTestInputSchema,
  WebhookTestResponseSchema,
  WebhookWireSchema,
} from "@magpie/schema";
import type { z } from "zod";

import { http } from "../request";
import { LIST_PAGE, apiRoutes, pageAfter } from "../routes";

/** A saved webhook write (create, edit): its name and target, a secret sent
 * back masked keeping the saved one. The contract's input shape. */
export type WebhookWrite = z.input<typeof WebhookInputSchema>;

/** A test send: a target, and `webhook_id` when a masked secret is that
 * saved webhook's (an edit drawer testing before it saves). */
export type WebhookTest = z.input<typeof WebhookTestInputSchema>;

/** A page of a webhook's Used by past the first: the most the server gives
 * in one (`MAX_WATCHES_PAGE`). */
const USED_BY_PAGE = { limit: "100" };

/** One function per saved-webhook endpoint, on the request funnel. The list
 * is a keyset page: pass the previous page's `next_cursor` as `after`. */
export const webhookActions = {
  list: (after?: string | null) =>
    http.get(pageAfter(apiRoutes.webhooks.index, after, LIST_PAGE), WebhookListResponseSchema),
  get: (id: string) => http.get(apiRoutes.webhooks.detail(id), WebhookWireSchema),
  create: (webhook: WebhookWrite) => http.post(apiRoutes.webhooks.index, WebhookMutationResponseSchema, webhook),
  update: (id: string, webhook: WebhookWrite) =>
    http.put(apiRoutes.webhooks.detail(id), WebhookMutationResponseSchema, webhook),
  remove: (id: string) => http.delete(apiRoutes.webhooks.detail(id)),
  /** Send a sample delivery; answers what came back (a failed send is still
   * a 200: `ok` false with its status or what went wrong). */
  test: (body: WebhookTest) => http.post(apiRoutes.webhooks.test, WebhookTestResponseSchema, body),
  /** The watches with a step that sends to it, newest first, each with how
   * many of its steps do: how many in all and the first few; with `after` (a
   * page's `next_cursor`), the next page of the rest, at the server's largest
   * page. */
  usedBy: (id: string, after?: string | null) =>
    http.get(pageAfter(apiRoutes.webhooks.usedBy(id), after, after ? USED_BY_PAGE : {}), WebhookUsedByResponseSchema),
};
