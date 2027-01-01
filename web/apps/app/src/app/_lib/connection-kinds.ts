/** The web's words for each connection kind an account keeps several of and
 * a step names (`CONNECTION_KINDS_WEB`): its Settings area, its empty list,
 * and what its Used by and refused delete say. What the server knows of a
 * kind (its label, how many an account keeps, what one account at its service
 * is called, the resource kind a step names one as) comes from the contract
 * (`CONNECTION_KIND_FACTS`). Its columns and drawer are `CONNECTION_PAGES`
 * (`settings/_components/connections/index.ts`), apart from these words
 * because `resource-kinds.ts` (the step forms) and `settings-areas.ts` (the
 * sidebar) read the words, and the drawers read both. A new kind is an entry
 * here and there, and its drawer. */

import type { ComponentType } from "react";
import { SparklesIcon } from "@heroicons/react/24/outline";
import { CONNECTION_KIND_FACTS, type ConnectionCardinality } from "@magpie/schema";
import { SlackIcon } from "@magpie/ui";

import { SETTINGS_GROUP, type SettingsGroup } from "./settings-groups";
import { tabChannel } from "./tab-channel";

type Facts = typeof CONNECTION_KIND_FACTS;

/** How many connections of a kind an account keeps, as the contract says it:
 * every value it can take (`CONNECTION_CARDINALITIES`), each named once. */
export const CARDINALITY = {
  ONE: "one",
  SEVERAL: "several",
  SEVERAL_WITH_DEFAULT: "several_with_default",
} as const satisfies { readonly [C in ConnectionCardinality as Uppercase<C>]: C };

/** The connection kinds an account keeps several of and a step names, each
 * listed on the one Settings page for them (`settings/[kind]`), which reads
 * its step resource for Used by, the delete and a step's links. OpenBower,
 * kept once, has its own page. */
export type ListedConnectionKind = {
  [K in keyof Facts]: Facts[K]["cardinality"] extends typeof CARDINALITY.ONE
    ? never
    : Facts[K]["stepResource"] extends null
      ? never
      : K;
}[keyof Facts];

type Words = {
  /** Its Settings area: the sidebar item (`name`), the page's title when it
   * isn't the name, its icon and the group it's listed under. */
  area: { name: string; title?: string; icon: ComponentType<{ className?: string }>; group: SettingsGroup };
  /** What an empty list says. */
  empty: { title: string; subtitle: string };
  /** What a delete refused while in use asks first (`ResourceKind.inUseFix`). */
  inUseFix: string;
  /** An empty Used by ("No watch runs on this connection"). */
  usedByNone: string;
  /** What its delete question says happens, when more than "can't be undone". */
  outcome?: string;
};

/** A kind's words: one that keeps a default also says what the last one's
 * delete asks first while steps that name none still run on it; no other
 * kind has that. */
type WordsOf<K extends ListedConnectionKind> = Words &
  (Facts[K]["cardinality"] extends typeof CARDINALITY.SEVERAL_WITH_DEFAULT
    ? { lastInUseFix: string }
    : { lastInUseFix?: never });

export const CONNECTION_KINDS_WEB: { [K in ListedConnectionKind]: WordsOf<K> } = {
  llm: {
    area: { name: "Connections", title: "LLM connections", icon: SparklesIcon, group: SETTINGS_GROUP.LLM },
    empty: {
      title: "No LLM connections yet",
      subtitle: "Add the OpenAI-compatible LLM your filter and extract steps use.",
    },
    inUseFix: "Point the steps that run on it at another connection, or the default",
    lastInUseFix:
      "Add another LLM connection, make it the default and point the steps that name this one at it, or remove those steps",
    usedByNone: "No watch runs on this connection",
  },
  slack: {
    area: { name: "Slack", icon: SlackIcon, group: SETTINGS_GROUP.SENDING },
    empty: { title: "No Slack connections yet", subtitle: "Connect a Slack workspace to send posts to." },
    inUseFix: "Point the steps that post through it at another Slack connection, or remove them",
    usedByNone: "No watch posts through this connection",
    outcome: "The Slack app stays in the workspace; remove it in Slack if you no longer need it.",
  },
};

/** Whether `kind` is one with a page of its own here (`ListedConnectionKind`). */
export function isListedConnectionKind(kind: string): kind is ListedConnectionKind {
  return Object.hasOwn(CONNECTION_KINDS_WEB, kind);
}

/** Whether an account keeps one of `kind` as the default, which a step that
 * names none runs on. */
export function keepsADefault(kind: keyof Facts): boolean {
  return CONNECTION_KIND_FACTS[kind].cardinality === CARDINALITY.SEVERAL_WITH_DEFAULT;
}

/** Word between this app's tabs that a connection of `kind` was added or
 * changed, so a list of them in another tab reads it again
 * (`magpie-<kind>-connections`; OpenBower's one connection has its own,
 * `connection-channel.ts`). Read through the kind's `ResourceKind.channel`. */
export function connectionSavedChannel(kind: ListedConnectionKind) {
  return tabChannel<{ id: string; created: boolean }>(`magpie-${kind}-connections`);
}
