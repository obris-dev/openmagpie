/** Every kind of thing a step can point at, one `ResourceKind` each. */

import {
  IMPORT_PARAM,
  NEW_PARAM,
  openbowerSignalActions,
  webRoutes,
  webhookActions,
} from "@magpie/api-utils";
import {
  OpenBowerSignalInUseResponseSchema,
  WebhookInUseResponseSchema,
  type OpenBowerSignalWire,
  type WebhookWire,
} from "@magpie/schema";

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
  channel: { announce: announceSignalSaved, on: onSignalSaved },
  routes: {
    page: webRoutes.settingsOpenBower,
    make: webRoutes.settingsOpenBowerImport,
    makeParam: IMPORT_PARAM,
    edit: webRoutes.settingsOpenBowerSignalEdit,
  },
};
