/** Word between this app's tabs that an LLM connection was added or changed,
 * so a list of them in another tab reads its list again. */

import { tabChannel } from "./tab-channel";

const llmConnections = tabChannel<{ id: string; created: boolean }>("magpie-llm-connections");

/** Tell the other tabs LLM connection `id` was saved (`created` when new). */
export const announceLlmConnectionSaved = llmConnections.announce;

/** Hear another tab's saves; returns the way to stop. */
export const onLlmConnectionSaved = llmConnections.on;
