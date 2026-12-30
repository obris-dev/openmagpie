import {
  ConnectionCheckInputSchema,
  ConnectionCheckResponseSchema,
  ConnectionInputSchema,
  ConnectionListResponseSchema,
  ConnectionMutationResponseSchema,
  ConnectionStatusListResponseSchema,
  ConnectionStatusResponseSchema,
  ConnectionWireSchema,
  ResourceUsedByResponseSchema,
  SlackAppResponseSchema,
  type ConnectionKind,
} from "@magpie/schema";
import type { z } from "zod";

import { http } from "../request";
import { LIST_PAGE, ONE_PER_KIND, USED_BY_PAGE, apiRoutes, pageAfter } from "../routes";

/** A connection write (connect, edit): its kind and that kind's settings, a
 * secret sent back masked keeping the saved one. The contract's input shape. */
export type ConnectionWrite = z.input<typeof ConnectionInputSchema>;

/** A check: settings to try with the service, and `connection_id` when a
 * masked secret is that connection's (Manage checking before it saves). */
export type ConnectionCheck = z.input<typeof ConnectionCheckInputSchema>;


/** One function per connection endpoint, on the request funnel. */
export const connectionActions = {
  /** The account's connection of `kind`, in a list of at most one. */
  list: (kind: ConnectionKind) =>
    http.get(pageAfter(apiRoutes.connections.index, null, { ...ONE_PER_KIND, kind }), ConnectionListResponseSchema),
  /** A keyset page of the account's connections of `kind`, a kind it keeps
   * several of (LLMs): pass the previous page's `next_cursor` as `after`. */
  listOfKind: (kind: ConnectionKind, after?: string | null) =>
    http.get(pageAfter(apiRoutes.connections.index, after, { ...LIST_PAGE, kind }), ConnectionListResponseSchema),
  get: (id: string) => http.get(apiRoutes.connections.detail(id), ConnectionWireSchema),
  /** Saved once its service accepts it; a refusal is a 400 under the setting. */
  create: (connection: ConnectionWrite) =>
    http.post(apiRoutes.connections.index, ConnectionMutationResponseSchema, connection),
  update: (id: string, connection: ConnectionWrite) =>
    http.put(apiRoutes.connections.detail(id), ConnectionMutationResponseSchema, connection),
  remove: (id: string) => http.delete(apiRoutes.connections.detail(id)),
  /** What the service says of these settings, saving nothing (a "no" is
   * still a 200: `ok` false with what went wrong, under its setting). */
  check: (body: ConnectionCheck) => http.post(apiRoutes.connections.check, ConnectionCheckResponseSchema, body),
  /** Check now: ask a saved connection's service and keep what it says (a
   * check already running answers what's kept, `checking`). */
  checkNow: (id: string) => http.post(apiRoutes.connections.checkNow(id), ConnectionStatusResponseSchema),
  /** Each of the account's connections of `kind` (one that keeps a report:
   * an LLM's, Slack's) with its status as last checked; it calls no service. */
  statuses: (kind: ConnectionKind) => http.get(apiRoutes.connections.statuses(kind), ConnectionStatusListResponseSchema),
  /** Slack's Create New App page with OpenMagpie's app manifest filled in,
   * and the name its bot goes by. */
  slackApp: () => http.get(apiRoutes.slack.app, SlackAppResponseSchema),
  /** The watches with a step that runs on it (the default's counts the steps
   * that name none), newest first; with `after`, the next page of the rest. */
  usedBy: (id: string, after?: string | null) =>
    http.get(
      pageAfter(apiRoutes.connections.usedBy(id), after, after ? USED_BY_PAGE : {}),
      ResourceUsedByResponseSchema,
    ),
};
