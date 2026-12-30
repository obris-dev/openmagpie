/** Every kind of thing a step can point at, one `ResourceKind` each. */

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
  ConnectionKindSchema,
  LLMConnectionInUseResponseSchema,
  OpenBowerSignalInUseResponseSchema,
  WebhookInUseResponseSchema,
  type ConnectionWire,
  type OpenBowerSignalWire,
  type WebhookWire,
} from "@magpie/schema";

import { CONNECTION_NOUN } from "./connection-form";
import { announceLlmConnectionSaved, onLlmConnectionSaved } from "./llm-connection-channel";
import type { ResourceKind } from "./resource-kind";
import { announceSignalSaved, onSignalSaved } from "./signal-channel";
import { announceWebhookSaved, onWebhookSaved } from "./webhook-channel";

/** A saved webhook (Settings | Webhooks). Its in-use code is the contract's
 * `error` literal. */
export const WEBHOOK_RESOURCE: ResourceKind<WebhookWire> = {
  noun: { one: "webhook", many: "webhooks" },
  list: webhookActions.list,
  get: webhookActions.get,
  usedBy: webhookActions.usedBy,
  remove: webhookActions.remove,
  inUseCode: WebhookInUseResponseSchema.shape.error.unwrap().value,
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
 * copy saved here. Its in-use code is the contract's `error` literal. */
export const SIGNAL_RESOURCE: ResourceKind<OpenBowerSignalWire> = {
  noun: { one: "signal", many: "signals" },
  list: openbowerSignalActions.list,
  get: openbowerSignalActions.get,
  usedBy: openbowerSignalActions.usedBy,
  remove: openbowerSignalActions.remove,
  inUseCode: OpenBowerSignalInUseResponseSchema.shape.error.unwrap().value,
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

/** An LLM connection (Settings | LLM | Connections), which a filter or
 * Extract step runs on. Its in-use code is the contract's `error` literal. */
export const LLM_CONNECTION_RESOURCE: ResourceKind<ConnectionWire> = {
  noun: CONNECTION_NOUN,
  list: (after) => connectionActions.listOfKind(ConnectionKindSchema.enum.llm, after),
  // Only an LLM connection: an address naming another kind's id reads as gone.
  get: async (id) => {
    const res = await connectionActions.get(id);
    if (res.status !== RESULT.OK || res.data.kind === ConnectionKindSchema.enum.llm) return res;
    return {
      status: RESULT.ERROR,
      reason: FAILURE.MISSING,
      message: `No LLM connection ${id}`,
      code: NOT_FOUND_CODE,
      httpStatus: 404,
    };
  },
  usedBy: connectionActions.usedBy,
  remove: connectionActions.remove,
  inUseCode: LLMConnectionInUseResponseSchema.shape.error.unwrap().value,
  inUseFix: "Point the steps that run on it at another connection, or the default",
  lastInUseFix:
    "Add another LLM connection, make it the default and point the steps that name this one at it, or remove those steps",
  usedByNone: "No watch runs on this connection",
  channel: { announce: announceLlmConnectionSaved, on: onLlmConnectionSaved },
  routes: {
    page: webRoutes.settingsLlm,
    make: webRoutes.settingsLlmNew,
    makeParam: NEW_PARAM,
    edit: webRoutes.settingsLlmEdit,
  },
};
