import {
  CONNECTION_KIND_FACTS,
  ConnectionCheckInputSchema,
  ConnectionInputSchema,
  ConnectionListResponseSchema,
  ConnectionMutationResponseSchema,
  ConnectionStatusListResponseSchema,
  ConnectionStatusResponseSchema,
  ConnectionWireSchema,
  ResourceUsedByResponseSchema,
  SlackAppResponseSchema,
  SlackChannelListResponseSchema,
  SlackUserListResponseSchema,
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

/** What a check of a `K` connection answers (an LLM's lists its models). */
type CheckResult<K extends ConnectionKind> = z.infer<(typeof CONNECTION_KIND_FACTS)[K]["checkResult"]>;

/** The schema a `kind` check's answer is read with, as its kind's entry names
 * it (typed per kind, which an index by a generic kind can't narrow to). */
function checkResultSchema<K extends ConnectionKind>(kind: K): z.ZodType<CheckResult<K>> {
  return CONNECTION_KIND_FACTS[kind].checkResult as unknown as z.ZodType<CheckResult<K>>;
}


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
   * still a 200: `ok` false with what went wrong, under its setting), read
   * as its kind's check answers. */
  check: <K extends ConnectionKind>(body: ConnectionCheck & { kind: K }) =>
    http.post(apiRoutes.connections.check, checkResultSchema(body.kind), body),
  /** Check now: ask a saved connection's service and keep what it says (a
   * check already running answers what's kept, `checking`). */
  checkNow: (id: string) => http.post(apiRoutes.connections.checkNow(id), ConnectionStatusResponseSchema),
  /** Each of the account's connections of `kind` (one that keeps a report:
   * an LLM's, Slack's) with its status as last checked; it calls no service. */
  statuses: (kind: ConnectionKind) => http.get(apiRoutes.connections.statuses(kind), ConnectionStatusListResponseSchema),
  /** Slack's Create New App page with OpenMagpie's app manifest filled in,
   * and the name its bot is made with. */
  slackApp: () => http.get(apiRoutes.slack.app, SlackAppResponseSchema),
  /** Slack connection `id`'s channels the app can see, by name, asked of
   * Slack now (`complete` false when the list stopped short). */
  slackChannels: (id: string) => http.get(apiRoutes.connections.slackChannels(id), SlackChannelListResponseSchema),
  /** Slack connection `id`'s workspace users (no bots, none deactivated), by
   * name, asked of Slack now (`complete` false when the list stopped short). */
  slackUsers: (id: string) => http.get(apiRoutes.connections.slackUsers(id), SlackUserListResponseSchema),
  /** The watches with a step that runs on it (the default's counts the steps
   * that name none), newest first; with `after`, the next page of the rest. */
  usedBy: (id: string, after?: string | null) =>
    http.get(
      pageAfter(apiRoutes.connections.usedBy(id), after, after ? USED_BY_PAGE : {}),
      ResourceUsedByResponseSchema,
    ),
};
