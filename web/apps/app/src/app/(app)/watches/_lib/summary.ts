// How a watch reads in the list: its feeds and its steps, in words.

import {
  DeliveryCadenceSchema,
  WatchActionKindSchema,
  type WatchActionKind,
  type WatchListFeed,
  type WatchListStep,
} from "@magpie/schema";

const KIND = WatchActionKindSchema.enum;
const CADENCE = DeliveryCadenceSchema.enum;

/** Each built-in step kind as people call it. A plugin's kind shows as named. */
const STEP_LABEL: Record<WatchActionKind, string> = {
  [KIND.semantic_filter]: "Filter",
  [KIND.extract]: "Extract",
  [KIND.webhook]: "Webhook",
  [KIND.bower]: "Bower",
  [KIND.log]: "Log",
};

/** "Webhook", or "Webhook (digest)" for one that batches. */
export function stepLabel(step: WatchListStep): string {
  const label = STEP_LABEL[step.kind as WatchActionKind] ?? step.kind;
  return step.delivery === CADENCE.digest ? `${label} (digest)` : label;
}

/** The chain in order: "Filter → Webhook (digest)". */
export function stepsLabel(steps: WatchListStep[]): string {
  return steps.length ? steps.map(stepLabel).join(" → ") : "No steps";
}

/** The feeds by name, the first `shown` then a count: "Homelab, Rust +2". */
export function feedsLabel(feeds: WatchListFeed[], shown = 2): string {
  if (!feeds.length) return "No feeds";
  const named = feeds.slice(0, shown).map((feed) => feed.name).join(", ");
  return feeds.length > shown ? `${named} +${feeds.length - shown}` : named;
}
