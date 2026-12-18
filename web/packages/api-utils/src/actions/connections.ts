import {
  ConnectionCheckInputSchema,
  ConnectionCheckResponseSchema,
  ConnectionInputSchema,
  ConnectionListResponseSchema,
  ConnectionMutationResponseSchema,
  type ConnectionKind,
} from "@magpie/schema";
import type { z } from "zod";

import { http } from "../request";
import { ONE_PER_KIND, apiRoutes, pageAfter } from "../routes";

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
  /** Saved once its service accepts it; a refusal is a 400 under the setting. */
  create: (connection: ConnectionWrite) =>
    http.post(apiRoutes.connections.index, ConnectionMutationResponseSchema, connection),
  update: (id: string, connection: ConnectionWrite) =>
    http.put(apiRoutes.connections.detail(id), ConnectionMutationResponseSchema, connection),
  remove: (id: string) => http.delete(apiRoutes.connections.detail(id)),
  /** What the service says of these settings, saving nothing (a "no" is
   * still a 200: `ok` false with what went wrong, under its setting). */
  check: (body: ConnectionCheck) => http.post(apiRoutes.connections.check, ConnectionCheckResponseSchema, body),
};
