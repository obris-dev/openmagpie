import {
  ExternalContentStatusSchema,
  WatchActionRunStateSchema,
  type ExternalContentStatus,
  type WatchActionRunListResponse,
  type WatchActionRunState,
  type WatchView,
} from "@magpie/schema";

/** One step of a watch as the API sends it (a built-in kind, or a plugin's). */
export type StepWire = NonNullable<WatchView["actions"]>[number];

/** One run of a step, as the step's run list sends it. */
export type RunWire = NonNullable<WatchActionRunListResponse["items"]>[number];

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

/** One of a step's settings, as its page's Details shows it: a value; a
 * list of named items, each with a line about it (extract's fields); or bare
 * names as chips (the fields a delivery sends). */
export type StepSetting =
  | { label: string; value: string }
  | { label: string; list: NamedItem[] }
  | { label: string; chips: string[] };
export type NamedItem = { name: string; detail: string };

/** The line under a run: words; the named values a run produced, in the
 * step's order where they overlap (extract's fields it looked for; `null` for
 * one it didn't find); or a moment
 * ahead, read relative to now ("Sending in 24m", "Retrying in 4m: <error>"). */
export type RunNote = string | { values: NamedValue[] } | TimedNote;
export type TimedNote = { lead: string; at: string; rest?: string };
export type NamedValue = { name: string; value: string | null };

/** What a step decided for one finished run, for its drawer: short facts as
 * label / value pairs in the drawer's grid, beside the run's time
 * ("Confidence: 0.91 (passes at 0.80)"); `lines`, facts too long for a
 * column, each on its own full-width line (the line a log step wrote); the
 * values it produced (extract's fields); and its reason (a filter's), each
 * when it has one. Data, not markup: one component renders every kind's. */
export type Decision = { facts: StepFact[]; lines?: StepFact[]; values?: NamedValue[]; reason?: string };
export type StepFact = { label: string; value: string };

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

export const RUN = WatchActionRunStateSchema.enum;

/** The run that did its job (passed a filter, extracted, delivered, logged). */
export function done(label: string): Outcome {
  return { key: OUTCOME.DONE, label, states: [RUN.succeeded], finished: true };
}
export const FILTERED_OUT: Outcome = { key: OUTCOME.GATED, label: "filtered out", states: [RUN.gated], finished: true };
/** A step that sends to a receiver (Webhook, OpenBower) did its job once the
 * receiver answered with a success; while it's queued or retrying it's
 * waiting. Log, which sends nowhere, says logged. */
export const DELIVERED: Outcome = done("delivered");
/** A step that isn't a filter has no reason to stop a post; if one ever does,
 * it still shows. */
export const STOPPED: Outcome = {
  key: OUTCOME.GATED,
  label: "stopped",
  states: [RUN.gated],
  finished: true,
  optional: true,
};
/** Both finished failures: gave up after its retries, or a permanent error.
 * The run itself says which. */
export const FAILED: Outcome = { key: OUTCOME.FAILED, label: "failed", states: [RUN.failed, RUN.errored], finished: true };
/** Reserved for a deliberate non-run; nothing writes it today. */
export const SKIPPED: Outcome = {
  key: OUTCOME.SKIPPED,
  label: "skipped",
  states: [RUN.skipped],
  finished: true,
  optional: true,
};
/** The live queue: queued, running, or a failure still retrying. */
export const WAITING: Outcome = {
  key: OUTCOME.WAITING,
  label: "waiting",
  states: [RUN.pending, RUN.running, RUN.failed],
  finished: false,
};

/** A plugin's step: the web doesn't know its words, so the run states'. */
export const GENERIC_OUTCOMES: Outcome[] = [done("succeeded"), STOPPED, FAILED, SKIPPED, WAITING];

/** A contract schema, as far as a view needs it: parse a value into its
 * type, or say it doesn't fit. */
type Schema<T> = {
  safeParse: (value: unknown) => { success: true; data: T } | { success: false; error: unknown };
};

/** What a step's view gets beside its config: what the server read for it
 * that its config only names (its resource's name, a saved webhook's or
 * signal's, for its id). */
export type StepContext = { resourceName: string | null };

/** How one kind of step is shown, given its typed config (`C`) and a run's
 * typed result (`R`). */
export type StepView<C, R> = {
  label: string;
  outcomes: Outcome[];
  config: Schema<C>;
  facts: (config: C, context: StepContext) => string[];
  body: (config: C, context: StepContext) => StepBody;
  settings: (config: C, context: StepContext) => StepSetting[];
  result: Schema<R>;
  /** The note under a run that did its job or was stopped (its result). */
  note: (result: R, config: C) => RunNote;
  /** What it decided, in full, for a finished run's drawer (its result). */
  decision: (result: R, config: C) => Decision;
  /** Whether it's a digest delivery: a queued run waits for the digest (its
   * runs go out together when the window closes), not its turn. */
  digest?: (config: C) => boolean;
};

/** Something off its contract schema: which part (the step's config or a
 * run's result) and the parse error, for the caller to report. */
export type Mismatch = { part: ContractPart; mismatch: unknown };
const PART = { CONFIG: "config", RESULT: "result" } as const;
type ContractPart = (typeof PART)[keyof typeof PART];

/** A step's config read once against its kind's schema: what the web shows
 * about the step, and readers for its runs' results with the config already
 * typed (a result off its schema hands back the parse error). */
export type BoundConfig = {
  display: Pick<StepDisplay, "facts" | "body">;
  settings: StepSetting[];
  digest: boolean;
  note: (result: unknown) => RunNote | Mismatch;
  decision: (result: unknown) => Decision | Mismatch;
};

/** A kind's view with its config and result types sealed in, so views of
 * different kinds sit in one table. `bind` parses a step's config once and
 * hands back the parse error when it doesn't fit. */
export type SealedStepView = {
  label: string;
  outcomes: Outcome[];
  bind: (config: unknown, context?: StepContext) => BoundConfig | Mismatch;
};

export function sealed<C, R>(view: StepView<C, R>): SealedStepView {
  return {
    label: view.label,
    outcomes: view.outcomes,
    bind: (raw, context = { resourceName: null }) => {
      const parsed = view.config.safeParse(raw);
      if (!parsed.success) return { part: PART.CONFIG, mismatch: parsed.error };
      const config = parsed.data;
      function read<T>(result: unknown, reader: (typed: R) => T): T | Mismatch {
        const typed = view.result.safeParse(result);
        return typed.success ? reader(typed.data) : { part: PART.RESULT, mismatch: typed.error };
      }
      return {
        display: { facts: view.facts(config, context), body: view.body(config, context) },
        settings: view.settings(config, context),
        digest: view.digest?.(config) ?? false,
        note: (result) => read(result, (typed) => view.note(typed, config)),
        decision: (result) => read(result, (typed) => view.decision(typed, config)),
      };
    },
  };
}

/** Whether a read came back as a contract mismatch rather than its value. */
export function isMismatch<T>(read: T | Mismatch): read is Mismatch {
  return typeof read === "object" && read !== null && "mismatch" in read;
}

/** "Yes" / "No" for a setting that's on or off. */
export function yesNo(on: boolean): string {
  return on ? "Yes" : "No";
}

/** How a run's linked-article read went, in a word (its result's
 * `enrichment_status`). Typed over the contract's statuses, so a new one
 * can't ship without words. */
const ARTICLE: Record<ExternalContentStatus, string> = {
  not_applicable: "None to read",
  disabled: "Not read (off for this step)",
  included: "Read",
  included_via_fallback: "Read",
  unavailable: "Could not be read",
  missing: "No article text found",
};
/** The linked article as a fact, only when the step tried to read one: a
 * post with nothing to read, or a step with reading off (its settings say
 * so), adds nothing. */
export function articleRead(status: ExternalContentStatus): StepFact[] {
  if (status === ExternalContentStatusSchema.enum.not_applicable || status === ExternalContentStatusSchema.enum.disabled)
    return [];
  return [{ label: "Linked article", value: ARTICLE[status] }];
}
