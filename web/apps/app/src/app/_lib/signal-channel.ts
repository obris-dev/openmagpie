/** Word between this app's tabs that a saved OpenBower signal was added or
 * changed, so an OpenBower step's Send to in another tab (which opened
 * Settings | OpenBower in a new tab for its Import signal) reads the list
 * again, picks the new one, and shows changed columns. */

import { tabChannel } from "./tab-channel";

const signals = tabChannel<{ id: string; created: boolean }>("magpie-signals");

/** Tell the other tabs signal `id` was saved (`created` when new). */
export const announceSignalSaved = signals.announce;

/** Hear another tab's saves; returns the way to stop. */
export const onSignalSaved = signals.on;
