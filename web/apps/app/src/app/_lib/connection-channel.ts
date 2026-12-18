/** Word between this app's tabs that the account's connection of a kind was
 * connected, changed or disconnected, so another tab showing it (Settings |
 * OpenBower) reads it again. A BroadcastChannel: same origin, no server.
 * Where the browser has none, nothing is said; the page still re-reads when
 * its tab is shown again (which also catches a change from the CLI). */

import type { ConnectionKind } from "@magpie/schema";

const CHANNEL = "magpie-connections";

type Changed = { kind: ConnectionKind };

/** Tell the other tabs the account's `kind` connection changed. */
export function announceConnectionChanged(changed: Changed): void {
  if (typeof BroadcastChannel === "undefined") return;
  const channel = new BroadcastChannel(CHANNEL);
  channel.postMessage(changed);
  channel.close();
}

/** Hear another tab's changes; returns the way to stop. */
export function onConnectionChanged(heard: (changed: Changed) => void): () => void {
  if (typeof BroadcastChannel === "undefined") return () => {};
  const channel = new BroadcastChannel(CHANNEL);
  channel.onmessage = (event: MessageEvent<Changed>) => heard(event.data);
  return () => channel.close();
}
