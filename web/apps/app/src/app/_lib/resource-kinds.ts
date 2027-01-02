/** Every kind of thing a step can point at, one `ResourceKind` each, in one
 * table keyed by the server's resource kind (`RESOURCE_KINDS`). */

import {
  FAILURE,
  IMPORT_PARAM,
  NEW_PARAM,
  NOT_FOUND_CODE,
  RESULT,
  connectionActions,
  openbowerSignalActions,
  webRoutes,
  webhookActions,
} from "@magpie/api-utils";
import {
  ActionResourceKindSchema,
  CONNECTION_KIND_FACTS,
  type ActionResourceKind,
  type ConnectionWire,
  type OpenBowerSignalWire,
  type WebhookWire,
} from "@magpie/schema";

import { CONNECTION_NOUN } from "./connection-form";
import {
  CONNECTION_KINDS_WEB,
  connectionSavedChannel,
  isListedConnectionKind,
  type ListedConnectionKind,
} from "./connection-kinds";
import type { ResourceKind } from "./resource-kind";
import { announceSignalSaved, onSignalSaved } from "./signal-channel";
import { announceWebhookSaved, onWebhookSaved } from "./webhook-channel";

/** A saved webhook (Settings | Webhooks). */
const WEBHOOK_RESOURCE: ResourceKind<WebhookWire> = {
  noun: { one: "webhook", many: "webhooks" },
  list: webhookActions.list,
  get: webhookActions.get,
  usedBy: webhookActions.usedBy,
  remove: webhookActions.remove,
  resourceKind: ActionResourceKindSchema.enum.webhook,
  inUseFix: "Point the steps that send to it at another webhook or a URL of their own",
  usedByNone: "No watch sends to this webhook",
  channel: { announce: announceWebhookSaved, on: onWebhookSaved },
  routes: {
    page: webRoutes.settingsWebhooks,
    make: webRoutes.settingsWebhooksNew,
    makeParam: NEW_PARAM,
    edit: webRoutes.settingsWebhookEdit,
  },
};

/** A saved OpenBower signal (Settings | OpenBower). A delete removes only the
 * copy saved here. */
const SIGNAL_RESOURCE: ResourceKind<OpenBowerSignalWire> = {
  noun: { one: "signal", many: "signals" },
  list: openbowerSignalActions.list,
  get: openbowerSignalActions.get,
  usedBy: openbowerSignalActions.usedBy,
  remove: openbowerSignalActions.remove,
  resourceKind: ActionResourceKindSchema.enum.openbower_signal,
  outcome: "The signal stays in OpenBower; only the copy saved here is deleted.",
  inUseFix: "Point the steps that send to it at another signal or a URL of their own",
  usedByNone: "No watch sends to this signal",
  channel: { announce: announceSignalSaved, on: onSignalSaved },
  routes: {
    page: webRoutes.settingsOpenBower,
    make: webRoutes.settingsOpenBowerImport,
    makeParam: IMPORT_PARAM,
    edit: webRoutes.settingsOpenBowerSignalEdit,
  },
};

/** The connections a step names as `resourceKind` (an LLM or a Slack
 * connection): the parts every connection kind shares (its noun, its list of
 * that kind, Used by and the delete through `/v1/connections`, its Settings
 * page, its save channel), with its words from `CONNECTION_KINDS_WEB`. Its
 * `get` reads only a connection of its kind: an address naming another
 * kind's id reads as gone. Throws unless exactly one listed connection kind
 * is a step's `resourceKind` (the contract's `stepResource`). */
function connectionResource(resourceKind: ActionResourceKind): ResourceKind<ConnectionWire> {
  const kinds = Object.keys(CONNECTION_KIND_FACTS)
    .filter(isListedConnectionKind)
    .filter((listed) => CONNECTION_KIND_FACTS[listed].stepResource === resourceKind);
  const [kind, ...others] = kinds;
  if (kind === undefined || others.length > 0) {
    throw new Error(`A step's ${resourceKind} must be one listed connection kind, not [${kinds.join(", ")}]`);
  }
  const { label } = CONNECTION_KIND_FACTS[kind];
  const words = CONNECTION_KINDS_WEB[kind];
  return {
    noun: CONNECTION_NOUN,
    resourceKind,
    list: (after) => connectionActions.listOfKind(kind, after),
    get: async (id) => {
      const res = await connectionActions.get(id);
      if (res.status !== RESULT.OK || res.data.kind === kind) return res;
      return {
        status: RESULT.ERROR,
        reason: FAILURE.MISSING,
        message: `No ${label} connection ${id}`,
        code: NOT_FOUND_CODE,
        httpStatus: 404,
      };
    },
    usedBy: connectionActions.usedBy,
    remove: connectionActions.remove,
    inUseFix: words.inUseFix,
    lastInUseFix: words.lastInUseFix,
    usedByNone: words.usedByNone,
    outcome: words.outcome,
    channel: connectionSavedChannel(kind),
    routes: {
      page: webRoutes.settingsConnections(kind),
      make: webRoutes.settingsConnectionsNew(kind),
      makeParam: NEW_PARAM,
      edit: (id) => webRoutes.settingsConnectionEdit(kind, id),
    },
  };
}

/** Every kind of thing a step can point at, by the server's resource kind. */
export const RESOURCE_KINDS = {
  [ActionResourceKindSchema.enum.webhook]: WEBHOOK_RESOURCE,
  [ActionResourceKindSchema.enum.openbower_signal]: SIGNAL_RESOURCE,
  [ActionResourceKindSchema.enum.llm_connection]: connectionResource(ActionResourceKindSchema.enum.llm_connection),
  [ActionResourceKindSchema.enum.slack_connection]: connectionResource(ActionResourceKindSchema.enum.slack_connection),
} as const satisfies Record<ActionResourceKind, ResourceKind>;

/** The resource kind a step names a connection of `kind` as. */
export function connectionResourceOf(kind: ListedConnectionKind): ResourceKind<ConnectionWire> {
  return RESOURCE_KINDS[CONNECTION_KIND_FACTS[kind].stepResource];
}
