import { WatchActionKindSchema, type WatchActionKind, type WatchStepRunCounts } from "@magpie/schema";
import type { StepRunsFilter } from "@magpie/api-utils";
import { STATUS_TONE, type StatusTone } from "@magpie/ui";

import { PAUSED } from "@/app/_lib/status";
import { BOWER_VIEW } from "./bower";
import { EXTRACT_VIEW } from "./extract";
import { FILTER_VIEW } from "./filter";
import { LOG_VIEW } from "./log";
import {
  GENERIC_OUTCOMES,
  OUTCOME,
  RUN,
  isMismatch,
  type BoundConfig,
  type Decision,
  type Mismatch,
  type Outcome,
  type OutcomeKey,
  type RunWire,
  type SealedStepView,
  type StepBody,
  type StepDisplay,
  type RunNote,
  type StepSetting,
  type StepWire,
} from "./view";
import { WEBHOOK_VIEW } from "./webhook";

export { OUTCOME, RUN } from "./view";
export { CADENCE_LABEL, WHOLE_ITEM } from "./delivery";
export type {
  Decision,
  NamedItem,
  NamedValue,
  Outcome,
  OutcomeKey,
  RunNote,
  RunWire,
  TimedNote,
  StepBody,
  StepDisplay,
  StepFact,
  StepSetting,
  StepWire,
} from "./view";

/** Every built-in step kind, by its contract name, each in its own file.
 * Typed over the generated kind enum, so a kind added to the contract fails
 * the type check here until it says how it is shown. The only place the web
 * knows how a step kind READS; how one is written (its form, and the Add a
 * step menu's line) is the form registry, `_lib/step-forms` and
 * `_components/step-forms`, typed over the same enum. */
const STEP_VIEWS: Record<WatchActionKind, SealedStepView> = {
  semantic_filter: FILTER_VIEW,
  extract: EXTRACT_VIEW,
  log: LOG_VIEW,
  webhook: WEBHOOK_VIEW,
  bower: BOWER_VIEW,
};

/** The view for a built-in kind, or null for a plugin's (the web knows
 * nothing about it). */
function viewOf(step: StepWire): SealedStepView | null {
  const known = WatchActionKindSchema.safeParse(step.kind);
  return known.success ? STEP_VIEWS[known.data] : null;
}

/** A built-in kind's config or result that fails its own contract schema
 * means the contract drifted: say so in development; the caller falls back. */
function reportMismatch(kind: string, read: Mismatch): void {
  if (process.env.NODE_ENV !== "production") console.error(`contract mismatch in a ${kind} step's ${read.part}:`, read.mismatch);
}

/** The server's one-line description of a step, for what the web can't read
 * itself (a plugin's step, or a config that no longer validates). */
function serverSummary(step: StepWire): StepBody {
  const detail = step.summary?.detail?.trim();
  return detail ? { kind: "quote", text: detail } : { kind: "none" };
}

/** A step read once: its label and outcomes, what its row and Details show,
 * and readers for its runs (the one-line note, the drawer's decision). A
 * built-in kind's config is parsed here, once; a plugin's kind (which the web
 * knows nothing about) or a config off its contract shows the server's
 * summary instead, and its runs get only the state's words. Bind once per
 * render and pass it down, rather than re-reading the step per run: once on
 * the server for what a page renders there, and once more in the browser
 * for what reads runs (its readers are functions, which can't be sent
 * across). */
export type BoundStep = {
  step: StepWire;
  label: string;
  outcomes: Outcome[];
  display: StepDisplay;
  settings: StepSetting[];
  /** The outcome a run of this step falls under. */
  outcome: (run: RunWire) => Outcome | null;
  /** A run's status as a dot and a word, wherever it's shown (its row, its
   * drawer, a journey): its outcome, held as "Paused" on a paused watch. */
  status: (run: RunWire) => RunStatus | null;
  note: (run: RunWire) => RunNote;
  decision: (run: RunWire) => Decision | null;
};

/** How a step's config read, the one thing its readers branch on: a
 * plugin's kind (the web has no view for it: the server's summary, the
 * result as it came), a built-in kind's config off its contract (reported
 * once: the server's summary, no words for its result), or bound. */
const STEP_READ = { PLUGIN: "plugin", OFF_CONTRACT: "off_contract", BOUND: "bound" } as const;
type StepReadHow = (typeof STEP_READ)[keyof typeof STEP_READ];
type StepRead =
  | { how: Exclude<StepReadHow, typeof STEP_READ.BOUND> }
  | { how: typeof STEP_READ.BOUND; config: BoundConfig };

/** Read a step's config against its kind's view (`view`: null for a plugin's
 * kind), reporting a config off its contract once. */
function readStep(step: StepWire, view: SealedStepView | null): StepRead {
  if (view === null) return { how: STEP_READ.PLUGIN };
  const read = view.bind(step.config, { resourceName: step.resource_name ?? null });
  if (!isMismatch(read)) return { how: STEP_READ.BOUND, config: read };
  reportMismatch(step.kind, read);
  return { how: STEP_READ.OFF_CONTRACT };
}

/** How the watch's own state shapes how its runs read (their notes, status,
 * counts and journey): a paused watch's unfinished runs are held, with no
 * send, retry or running time. */
export type WatchStateOptions = { watchPaused?: boolean };

export function bindStep(step: StepWire, { watchPaused = false }: WatchStateOptions = {}): BoundStep {
  const view = viewOf(step);
  const read = readStep(step, view);
  const bound = read.how === STEP_READ.BOUND ? read.config : null;
  const label = view?.label ?? step.kind;
  const detail = step.summary?.detail?.trim();
  const outcomes = view?.outcomes ?? GENERIC_OUTCOMES;
  return {
    step,
    label,
    outcomes,
    outcome: (run) => runOutcome(outcomes, run),
    status: (run) => {
      const outcome = runOutcome(outcomes, run);
      return outcome && runStatus(outcome, { watchPaused });
    },
    display: bound ? { label, ...bound.display } : { label, facts: [], body: serverSummary(step) },
    settings: bound?.settings ?? (detail ? [{ label: "Does", value: detail }] : []),
    note: (run) => runNote(step, read, run, watchPaused),
    decision: (run) => runDecision(step, read, run),
  };
}

/** A watch's chain bound once: each step with its place in it ("Step 2"). */
export type ChainStep = { bound: BoundStep; number: number };

/** The watch's state is required here: a chain is bound to read its runs, and
 * every reader (note, status, journey) takes the paused rule from this one bind. */
export function bindChain(steps: StepWire[], options: Required<WatchStateOptions>): ChainStep[] {
  return steps.map((step, index) => ({ bound: bindStep(step, options), number: index + 1 }));
}

/** How a step is named by its place ("Step 2: Filter"): a step page's
 * title, a run's status line, and (the prefix alone, for screen readers,
 * beside a visible label and number box) the watch page and a journey. */
export function stepPrefix(number: number): string {
  return `${stepTitle(number)}: `;
}

/** A step named by its place alone ("Step 2"), where its label isn't at
 * hand (a toast saying it was deleted). */
export function stepTitle(number: number): string {
  return `Step ${number}`;
}

export function stepName(number: number, label: string): string {
  return stepPrefix(number) + label;
}

/** A step's label alone (no config read): for naming a neighbour. */
export function stepLabel(step: StepWire): string {
  return viewOf(step)?.label ?? step.kind;
}

/** A built-in kind's name ("Filter", "OpenBower"), as a step of it is labeled. */
export function kindLabel(kind: WatchActionKind): string {
  return STEP_VIEWS[kind].label;
}

/** The outcomes a step's runs are counted under, in the order its row shows
 * them: its kind's, or the run states' for a plugin's step. */
export function stepOutcomes(step: StepWire): Outcome[] {
  return viewOf(step)?.outcomes ?? GENERIC_OUTCOMES;
}

/** Whether `value` names an outcome (`done`, `gated`, ...): a tab's key in
 * a step page's URL. */
export function isOutcomeKey(value: string): value is OutcomeKey {
  return (Object.values(OUTCOME) as string[]).includes(value);
}

/** The step's outcome with this key, or null when its kind has none. */
export function stepOutcome(step: StepWire, key: OutcomeKey): Outcome | null {
  return stepOutcomes(step).find((outcome) => outcome.key === key) ?? null;
}

/** An outcome's word as a tab or a status reads it: "Filtered out". */
export function outcomeTitle(outcome: Pick<Outcome, "label">): string {
  return outcome.label.charAt(0).toUpperCase() + outcome.label.slice(1);
}

/** The range a step page's counts cover: the summary's `since` and, for a
 * range that has ended (yesterday), its `until`. */
export type RunRange = { since: string; until?: string | null };

/** The run list's filter for a step page's tab, so a tab lists exactly
 * what its count counts. A finished outcome is its states within the range
 * (a range on completion time holds only finished runs, so a failure still
 * retrying stays out); Waiting is its states in the live queue, whatever
 * the range; Processed (null) is every run finished in the range (the queue is
 * Waiting's). */
export function outcomeFilter(outcome: Outcome | null, range: RunRange): StepRunsFilter {
  const window = { completed_since: range.since, ...(range.until ? { completed_until: range.until } : {}) };
  if (outcome === null) return window;
  const state = [...outcome.states];
  return outcome.finished ? { state, ...window } : { state, finished: false };
}

/** One tab on a step's page: Processed (`key` null) or an outcome, with its
 * count when the counts were read. */
export type OutcomeTab = { key: OutcomeKey | null; label: string; count?: number };

/** How many of a step's runs are waiting: its live queue (the summary's
 * `unfinished`, never bound by the range), or null when its counts couldn't
 * be read. */
export function waitingOf(counts: Pick<WatchStepRunCounts, "unfinished"> | null | undefined): number | null {
  return counts ? Object.values(counts.unfinished ?? {}).reduce<number>((sum, n) => sum + (n ?? 0), 0) : null;
}

/** A step page's tabs: Processed (every run finished in the range), then the kind's outcomes in order, each with its
 * count (the watch summary's, so they match the watch page). An optional
 * outcome (stopped, skipped) gets a tab only above 0, or when it's open. Processed
 * counts every run finished in the range. */
export function outcomeTabs(
  step: StepWire,
  counts: WatchStepRunCounts | null,
  open: OutcomeKey | null,
  options: WatchStateOptions = {},
): OutcomeTab[] {
  const outcomes = stepOutcomes(step);
  const shown = counts ? countOutcomes(outcomes, counts) : null;
  const tabs = outcomes
    .filter((outcome) => !outcome.optional || outcome.key === open || shown?.some((s) => s.key === outcome.key))
    .map((outcome) => ({
      key: outcome.key,
      label: outcomeTitle(shownOutcome(outcome, options)),
      ...(shown ? { count: shown.find((s) => s.key === outcome.key)?.count ?? 0 } : {}),
    }));
  const total = counts ? Object.values(counts.finished ?? {}).reduce((sum, n) => sum + n, 0) : undefined;
  return [{ key: null, label: "Processed", ...(total !== undefined ? { count: total } : {}) }, ...tabs];
}

/** The outcome one run falls under: the one whose states hold the run's
 * state, in the run's half (finished when it has a completion time). Null
 * for a state no outcome counts (a state the contract gained, or one in the
 * wrong half): the row then shows no dot, so say so in development, the way
 * `countOutcomes` does. */
function runOutcome(outcomes: Outcome[], run: RunWire): Outcome | null {
  const finished = run.completed_at != null;
  const outcome = outcomes.find((o) => o.finished === finished && o.states.some((s) => s === run.state));
  if (outcome) return outcome;
  if (process.env.NODE_ENV !== "production") {
    console.error("run state no outcome counts:", run.state, finished ? "finished" : "unfinished");
  }
  return null;
}

/** How an outcome's dot reads: done positive, failed danger, the rest quiet
 * (stopped, skipped, and waiting: a queue is normal, not degraded). */
export const OUTCOME_TONE: Record<OutcomeKey, StatusTone> = {
  [OUTCOME.DONE]: STATUS_TONE.POSITIVE,
  [OUTCOME.GATED]: STATUS_TONE.NEUTRAL,
  [OUTCOME.SKIPPED]: STATUS_TONE.NEUTRAL,
  [OUTCOME.FAILED]: STATUS_TONE.DANGER,
  [OUTCOME.WAITING]: STATUS_TONE.NEUTRAL,
};

/** Whether an outcome is held by a paused watch: its unfinished runs aren't
 * waiting to go, so that outcome reads "paused" instead of "waiting". */
function isHeld(key: OutcomeKey | null, { watchPaused = false }: WatchStateOptions): boolean {
  return watchPaused && key === OUTCOME.WAITING;
}

/** An outcome (or a count or tab of one) as it's shown: on a paused watch the
 * waiting one is named "paused", the held state it's in. The one place that
 * word is swapped, for a step's counts, its tabs and an empty tab. */
export function shownOutcome<T extends { key: OutcomeKey | null; label: string }>(outcome: T, options: WatchStateOptions): T {
  return isHeld(outcome.key, options) ? { ...outcome, label: PAUSED.label.toLowerCase() } : outcome;
}

export type RunStatus = { label: string; tone: StatusTone };

/** An outcome's dot and word: the watch's own "Paused" when it's held (a run
 * still running included: it's finishing or stale, held either way). */
function runStatus(outcome: Outcome, options: WatchStateOptions): RunStatus {
  if (isHeld(outcome.key, options)) return PAUSED;
  return { label: outcomeTitle(outcome), tone: OUTCOME_TONE[outcome.key] };
}

/** The one line under a run on its step's page, saying what its outcome
 * word doesn't: running, a failure's cause while its watch is paused (no
 * send or retry time, since none is true then), retrying (when, from its backoff), a digest
 * delivery's send time (a queued digest run is scheduled for its window's
 * close), a failure's error. A plain wait or a skip says nothing more than
 * its status ("Waiting", "Skipped"), so it gets no line. A run that did its job, or
 * was stopped, is described by its kind from its result (a filter's score
 * and reason, extract's values, a delivery's HTTP status); a step the web
 * can't read (a plugin's, or a config off its contract) has no words for its
 * result, so that line is empty. */
function runNote(step: StepWire, read: StepRead, run: RunWire, watchPaused: boolean): RunNote {
  const bound = read.how === STEP_READ.BOUND ? read.config : null;
  const error = run.error?.trim() ?? "";
  if (run.completed_at == null) {
    // A paused watch holds its unfinished runs (the server claims nothing of
    // it), so no running, send or retry time is true: just the cause of a
    // failure, if any (only a failed run's error is its cause, as below).
    // The page says once that the watch is paused.
    if (watchPaused) return run.state === RUN.failed ? error : "";
    if (run.state === RUN.running) return "Running now";
    if (run.state === RUN.failed) {
      if (run.scheduled_at) return { lead: "Retrying", at: run.scheduled_at, ...(error ? { rest: error } : {}) };
      return error ? `Retrying: ${error}` : "Retrying";
    }
    if (bound?.digest && run.scheduled_at) return { lead: "Sending", at: run.scheduled_at };
    return "";
  }
  if (run.state === RUN.failed || run.state === RUN.errored) return error;
  if (run.state === RUN.skipped) return "";
  if (bound === null || run.result == null) return "";
  const note = bound.note(run.result);
  if (!isMismatch(note)) return note;
  reportMismatch(step.kind, note);
  return "";
}

/** What a finished run's step decided, for its drawer: the kind's reading of
 * its result, or a plugin's result as it came (each key and its value). A
 * failure's decision is its error, as the reason (the same look as a
 * filter's reason for filtering a post out). None for a run not finished,
 * one skipped, one with no result, or a built-in step whose config is off
 * its contract. */
function runDecision(step: StepWire, read: StepRead, run: RunWire): Decision | null {
  if (run.completed_at != null && (run.state === RUN.failed || run.state === RUN.errored)) {
    const error = run.error?.trim();
    return error ? { facts: [], reason: error } : null;
  }
  const judged = run.state === RUN.succeeded || run.state === RUN.gated;
  if (run.completed_at == null || !judged || run.result == null) return null;
  // A plugin's result as it came; a config off its contract has no words for it.
  if (read.how !== STEP_READ.BOUND) return read.how === STEP_READ.PLUGIN ? pluginDecision(run.result) : null;
  const decision = read.config.decision(run.result);
  if (!isMismatch(decision)) return decision;
  reportMismatch(step.kind, decision);
  return null;
}

/** A plugin's result, which the web has no words for: each key and its value. */
function pluginDecision(result: Record<string, unknown>): Decision {
  return {
    facts: Object.entries(result).map(([label, value]) => ({
      label,
      value: typeof value === "string" ? value : JSON.stringify(value),
    })),
  };
}

/** One count on a step's row. */
export type OutcomeCount = { key: OutcomeKey; label: string; count: number };

/** A step's outcome counts from its runs by state (the watch summary), in
 * order, zeros kept; an optional outcome only when above 0. Runs in a state
 * no outcome counts (a state the contract gained, or one in the wrong half)
 * would drop out silently, so say so in development, the way `bindStep`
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
