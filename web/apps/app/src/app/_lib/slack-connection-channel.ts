/** Word between this app's tabs that a Slack connection was added or changed,
 * so a list of them in another tab reads its list again. */

import { tabChannel } from "./tab-channel";

const slackConnections = tabChannel<{ id: string; created: boolean }>("magpie-slack-connections");

/** Tell the other tabs Slack connection `id` was saved (`created` when new). */
export const announceSlackConnectionSaved = slackConnections.announce;

/** Hear another tab's saves; returns the way to stop. */
export const onSlackConnectionSaved = slackConnections.on;
