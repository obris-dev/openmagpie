/** Word between this app's tabs that the account's connection of a kind was
 * connected, changed or disconnected, so another tab showing it (Settings |
 * OpenBower) reads it again. A BroadcastChannel: same origin, no server.
 * The page also re-reads when its tab is shown again (which catches a change
 * from the CLI). */

import type { ConnectionKind } from "@magpie/schema";

import { tabChannel } from "./tab-channel";

const connections = tabChannel<{ kind: ConnectionKind }>("magpie-connections");

/** Tell the other tabs the account's `kind` connection changed. */
export const announceConnectionChanged = connections.announce;

/** Hear another tab's changes; returns the way to stop. */
export const onConnectionChanged = connections.on;
