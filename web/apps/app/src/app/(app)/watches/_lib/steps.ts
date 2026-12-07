import {
  BowerConfigSchema,
  DeliveryCadenceSchema,
  ExtractConfigSchema,
  LogConfigSchema,
  SemanticFilterConfigSchema,
  WatchActionKindSchema,
  WebhookConfigSchema,
  type DeliveryCadence,
  type WatchActionKind,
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

/** A contract schema, as far as a view needs it: parse a config into its
 * type, or say it doesn't fit. */
type ConfigSchema<C> = {
  safeParse: (value: unknown) => { success: true; data: C } | { success: false; error: unknown };
};

/** How one kind of step is shown, given its typed config. */
type StepView<C> = {
  label: string;
  config: ConfigSchema<C>;
  facts: (config: C) => string[];
  body: (config: C) => StepBody;
};

/** A kind's view with its config type sealed in, so views of different kinds
 * sit in one table. */
type SealedStepView = {
  label: string;
  /** The step's facts and body, or the parse error when its config doesn't
   * fit the kind's contract schema. */
  describe: (config: unknown) => Pick<StepDisplay, "facts" | "body"> | { mismatch: unknown };
};

function sealed<C>(view: StepView<C>): SealedStepView {
  return {
    label: view.label,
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
    config: ExtractConfigSchema,
    facts: (c) => [
      c.fields.length === 1 ? "1 field" : `${c.fields.length} fields`,
      ...(c.fetch_external_content ? ["Reads linked articles"] : []),
    ],
    body: (c) => ({ kind: "chips", items: c.fields.map((field) => field.name) }),
  }),
  log: sealed({
    label: "Log",
    config: LogConfigSchema,
    facts: (c) => [cadence(c), sends("Logs", c.include_fields)],
    body: (c) => ({ kind: "code", text: c.prefix }),
  }),
  webhook: sealed({
    label: "Webhook",
    config: WebhookConfigSchema,
    facts: (c) => [cadence(c), sends("Sends", c.include_fields)],
    body: (c) => ({ kind: "code", text: `${c.method} ${c.url}` }),
  }),
  bower: sealed({
    label: "OpenBower",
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
