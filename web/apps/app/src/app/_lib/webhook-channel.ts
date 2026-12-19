/** Word between this app's tabs that a saved webhook was added or changed,
 * so a step's Send to in another tab (which opened Settings | Webhooks in a
 * new tab for its New webhook) reads the list again and picks the new one. */

import { tabChannel } from "./tab-channel";

const webhooks = tabChannel<{ id: string; created: boolean }>("magpie-webhooks");

/** Tell the other tabs webhook `id` was saved (`created` when new). */
export const announceWebhookSaved = webhooks.announce;

/** Hear another tab's saves; returns the way to stop. */
export const onWebhookSaved = webhooks.on;
