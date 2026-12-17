/** Word between this app's tabs that a saved webhook was added or changed,
 * so a step's Send to in another tab (which opened Settings | Webhooks in a
 * new tab for its New webhook) reads the list again and picks the new one.
 * A BroadcastChannel: same origin, no server. Where the browser has none,
 * nothing is said; Send to still re-reads when its tab is shown again. */

const CHANNEL = "magpie-webhooks";

type Saved = { id: string; created: boolean };

/** Tell the other tabs webhook `id` was saved (`created` when new). */
export function announceWebhookSaved(saved: Saved): void {
  if (typeof BroadcastChannel === "undefined") return;
  const channel = new BroadcastChannel(CHANNEL);
  channel.postMessage(saved);
  channel.close();
}

/** Hear another tab's saves; returns the way to stop. */
export function onWebhookSaved(heard: (saved: Saved) => void): () => void {
  if (typeof BroadcastChannel === "undefined") return () => {};
  const channel = new BroadcastChannel(CHANNEL);
  channel.onmessage = (event: MessageEvent<Saved>) => heard(event.data);
  return () => channel.close();
}
