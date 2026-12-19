import { webhookActions } from "@magpie/api-utils";
import { WebhookInUseResponseSchema } from "@magpie/schema";

import type { ResourceKind } from "../../_lib/resource-kind";

/** A saved webhook as Settings shows it: its Used by, its delete and the
 * code a delete refused while in use carries (the contract's `error` literal). */
export const WEBHOOK_RESOURCE: ResourceKind = {
  noun: { one: "webhook", many: "webhooks" },
  usedBy: webhookActions.usedBy,
  remove: webhookActions.remove,
  inUseCode: WebhookInUseResponseSchema.shape.error.unwrap().value,
};
