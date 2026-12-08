import {
  BowerConfigSchema,
  DeliveryCadenceSchema,
  ExtractConfigSchema,
  LogConfigSchema,
  SemanticFilterConfigSchema,
  WatchActionKindSchema,
  WatchActionRunStateSchema,
  WebhookConfigSchema,
  type DeliveryCadence,
  type WatchActionKind,
  type WatchActionRunState,
  type WatchStepRunCounts,
  type WatchView,
} from "@magpie/schema";

import { formatInterval } from "@/app/_lib/interval";

/** One step of a watch as the API sends it (a built-in kind, or a plugin's). */
export type StepWire = NonNullable<WatchView["actions"]>[number];

/** What a step's row shows under its label: the filter's criteria as a
 * quote, a delivery's target as a line of code, extract's fields as chips. */
export type StepBody =
  | { kind: "quote"; text: string }
  | { kind: "code"; text: string }
  | { kind: "chips"; items: string[] }
  | { kind: "none" };

/** A step ready to show: its label, its facts (a muted meta line, `|`
 * between), and its body. */
export type StepDisplay = { label: string; facts: string[]; body: StepBody };

/** The outcome keys: one per kind of result, the same across step kinds
 * (a filter's "filtered out" and a delivery's "stopped" are both `gated`),
 * so 2c's tab URLs don't fork per kind. */
export const OUTCOME = {
  DONE: "done",
  GATED: "gated",
  FAILED: "failed",
  SKIPPED: "skipped",
  WAITING: "waiting",
} as const;
export type OutcomeKey = (typeof OUTCOME)[keyof typeof OUTCOME];

/** What a step's runs came to, as one count on its row ("18 passed"): the
 * run states it adds up, read from the finished runs (in the range) or the
 * unfinished ones (the live queue). An `optional` outcome shows only when
 * above 0: a state the kind doesn't produce today, still never dropped. */
export type Outcome = {
  key: OutcomeKey;
  label: string;
  states: WatchActionRunState[];
  finished: boolean;
  optional?: boolean;
};

const RUN = WatchActionRunStateSchema.enum;

/** The run that did its job (passed a filter, extracted, sent, logged). */
function done(label: string): Outcome {
  return { key: OUTCOME.DONE, label, states: [RUN.succeeded], finished: true };
}
const FILTERED_OUT: Outcome = { key: OUTCOME.GATED, label: "filtered out", states: [RUN.gated], finished: true };
/** A step that isn't a filter has no reason to stop a post; if one ever does,
 * it still shows. */
const STOPPED: Outcome = { key: OUTCOME.GATED, label: "stopped", states: [RUN.gated], finished: true, optional: true };
/** Both finished failures: gave up after its retries, or a permanent error.
 * The run itself says which. */
const FAILED: Outcome = { key: OUTCOME.FAILED, label: "failed", states: [RUN.failed, RUN.errored], finished: true };
/** Reserved for a deliberate non-run; nothing writes it today. */
const SKIPPED: Outcome = { key: OUTCOME.SKIPPED, label: "skipped", states: [RUN.skipped], finished: true, optional: true };
/** The live queue: queued, running, or a failure still retrying. */
const WAITING: Outcome = {
  key: OUTCOME.WAITING,
  label: "waiting",
  states: [RUN.pending, RUN.running, RUN.failed],
  finished: false,
};

/** A plugin's step: the web doesn't know its words, so the run states'. */
const GENERIC_OUTCOMES: Outcome[] = [done("succeeded"), STOPPED, FAILED, SKIPPED, WAITING];

/** A contract schema, as far as a view needs it: parse a config into its
 * type, or say it doesn't fit. */
type ConfigSchema<C> = {
  safeParse: (value: unknown) => { success: true; data: C } | { success: false; error: unknown };
};

/** How one kind of step is shown, given its typed config. */
type StepView<C> = {
  label: string;
  outcomes: Outcome[];
  config: ConfigSchema<C>;
  facts: (config: C) => string[];
  body: (config: C) => StepBody;
};

/** A kind's view with its config type sealed in, so views of different kinds
 * sit in one table. */
type SealedStepView = {
  label: string;
  outcomes: Outcome[];
  /** The step's facts and body, or the parse error when its config doesn't
   * fit the kind's contract schema. */
  describe: (config: unknown) => Pick<StepDisplay, "facts" | "body"> | { mismatch: unknown };
};

function sealed<C>(view: StepView<C>): SealedStepView {
  return {
    label: view.label,
    outcomes: view.outcomes,
    describe: (config) => {
      const parsed = view.config.safeParse(config);
      return parsed.success ? { facts: view.facts(parsed.data), body: view.body(parsed.data) } : { mismatch: parsed.error };
    },
  };
}

/** A delivery's cadence: each post as it passes, or a batch on a timer. */
function cadence(config: { delivery: DeliveryCadence; digest_interval_seconds: number }): string {
  return config.delivery === DeliveryCadenceSchema.enum.digest
    ? `Digest every ${formatInterval(config.digest_interval_seconds)}`
    : "Instant";
}

/** Which item fields a delivery sends (an empty list sends them all). */
function sends(verb: string, fields: string[] | undefined): string {
  return fields && fields.length > 0 ? `${verb} ${fields.join(", ")}` : `${verb} every field`;
}

/** Every built-in step kind, by its contract name. Typed over the generated
 * kind enum, so a kind added to the contract fails the type check here until
 * it says how it is shown. */
const STEP_VIEWS: Record<WatchActionKind, SealedStepView> = {
  semantic_filter: sealed({
    label: "Filter",
    outcomes: [done("passed"), FILTERED_OUT, FAILED, SKIPPED, WAITING],
    config: SemanticFilterConfigSchema,
    facts: (c) => [
      `Passes at ${c.threshold.toFixed(2)}`,
      ...(c.fetch_external_content ? ["Reads linked articles"] : []),
      ...(c.engine?.model ? [`Model ${c.engine.model}`] : []),
    ],
    body: (c) => ({ kind: "quote", text: c.instructions }),
  }),
  extract: sealed({
    label: "Extract",
    outcomes: [done("extracted"), STOPPED, FAILED, SKIPPED, WAITING],
    config: ExtractConfigSchema,
    facts: (c) => [
      c.fields.length === 1 ? "1 field" : `${c.fields.length} fields`,
      ...(c.fetch_external_content ? ["Reads linked articles"] : []),
    ],
    body: (c) => ({ kind: "chips", items: c.fields.map((field) => field.name) }),
  }),
  log: sealed({
    label: "Log",
    outcomes: [done("logged"), STOPPED, FAILED, SKIPPED, WAITING],
    config: LogConfigSchema,
    facts: (c) => [cadence(c), sends("Logs", c.include_fields)],
    body: (c) => ({ kind: "code", text: c.prefix }),
  }),
  webhook: sealed({
    label: "Webhook",
    outcomes: [done("sent"), STOPPED, FAILED, SKIPPED, WAITING],
    config: WebhookConfigSchema,
    facts: (c) => [cadence(c), sends("Sends", c.include_fields)],
    body: (c) => ({ kind: "code", text: `${c.method} ${c.url}` }),
  }),
  bower: sealed({
    label: "OpenBower",
    outcomes: [done("sent"), STOPPED, FAILED, SKIPPED, WAITING],
    config: BowerConfigSchema,
    facts: (c) => {
      const columns = Object.keys(c.columns).length;
      return [cadence(c), columns === 1 ? "1 column" : `${columns} columns`];
    },
    body: (c) => ({ kind: "code", text: c.url }),
  }),
};

/** The server's one-line description of a step, for what the web can't read
 * itself (a plugin's step, or a config that no longer validates). */
function serverSummary(step: StepWire): StepBody {
  const detail = step.summary?.detail?.trim();
  return detail ? { kind: "quote", text: detail } : { kind: "none" };
}

/** How to show a step. A built-in kind uses its view; a plugin's kind, which
 * the web knows nothing about, shows its name and the server's summary. */
export function describeStep(step: StepWire): StepDisplay {
  const known = WatchActionKindSchema.safeParse(step.kind);
  if (!known.success) return { label: step.kind, facts: [], body: serverSummary(step) };
  const view = STEP_VIEWS[known.data];
  const shown = view.describe(step.config);
  if ("mismatch" in shown) {
    // A built-in kind's config that fails its own contract schema means the
    // contract drifted: say so in development, show the server's summary.
    if (process.env.NODE_ENV !== "production") console.error(`contract mismatch in a ${step.kind} step:`, shown.mismatch);
    return { label: view.label, facts: [], body: serverSummary(step) };
  }
  return { label: view.label, ...shown };
}

/** The outcomes a step's runs are counted under, in the order its row shows
 * them: its kind's, or the run states' for a plugin's step. */
export function stepOutcomes(step: StepWire): Outcome[] {
  const known = WatchActionKindSchema.safeParse(step.kind);
  return known.success ? STEP_VIEWS[known.data].outcomes : GENERIC_OUTCOMES;
}

/** One count on a step's row. */
export type OutcomeCount = { key: OutcomeKey; label: string; count: number };

/** A step's outcome counts from its runs by state (the watch summary), in
 * order, zeros kept; an optional outcome only when above 0. Runs in a state
 * no outcome counts (a state the contract gained, or one in the wrong half)
 * would drop out silently, so say so in development, the way `describeStep`
 * reports a config that doesn't fit its contract. */
export function countOutcomes(outcomes: Outcome[], counts: WatchStepRunCounts): OutcomeCount[] {
  const unclaimed = unclaimedStates(outcomes, counts);
  if (unclaimed.length > 0 && process.env.NODE_ENV !== "production") {
    console.error("run states no outcome counts:", unclaimed);
  }
  return outcomes
    .map((outcome) => {
      const byState = (outcome.finished ? counts.finished : counts.unfinished) ?? {};
      const count = outcome.states.reduce((sum, state) => sum + (byState[state] ?? 0), 0);
      return { key: outcome.key, label: outcome.label, count, optional: outcome.optional };
    })
    .filter((shown) => !shown.optional || shown.count > 0)
    .map(({ key, label, count }) => ({ key, label, count }));
}

/** Each state with runs that none of `outcomes` counts, as "finished:<state>"
 * or "unfinished:<state>". */
export function unclaimedStates(outcomes: Outcome[], counts: WatchStepRunCounts): string[] {
  const halves = [
    ["finished", true, counts.finished],
    ["unfinished", false, counts.unfinished],
  ] as const;
  return halves.flatMap(([half, finished, byState]) =>
    Object.entries(byState ?? {})
      .filter(([state, n]) => n > 0 && !outcomes.some((o) => o.finished === finished && o.states.some((s) => s === state)))
      .map(([state]) => `${half}:${state}`),
  );
}
