import { WatchActionKindSchema, type WatchActionKind, type WatchStepRunCounts } from "@magpie/schema";
import type { StepRunsFilter } from "@magpie/api-utils";
import { STATUS_TONE, type StatusTone } from "@magpie/ui";

import { BOWER_VIEW } from "./bower";
import { EXTRACT_VIEW } from "./extract";
import { FILTER_VIEW } from "./filter";
import { LOG_VIEW } from "./log";
import {
  GENERIC_OUTCOMES,
  OUTCOME,
  RUN,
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

export { OUTCOME } from "./view";
export type {
  NamedItem,
  NamedValue,
  Outcome,
  OutcomeKey,
  RunNote,
  RunWire,
  TimedNote,
  StepBody,
  StepDisplay,
  StepSetting,
  StepWire,
} from "./view";

/** Every built-in step kind, by its contract name, each in its own file.
 * Typed over the generated kind enum, so a kind added to the contract fails
 * the type check here until it says how it is shown. The only place the web
 * knows a step kind. */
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

/** How to show a step. A built-in kind uses its view; a plugin's kind, which
 * the web knows nothing about, shows its name and the server's summary. */
export function describeStep(step: StepWire): StepDisplay {
  const view = viewOf(step);
  if (view === null) return { label: step.kind, facts: [], body: serverSummary(step) };
  const shown = view.describe(step.config);
  if ("mismatch" in shown) {
    reportMismatch(step.kind, shown);
    return { label: view.label, facts: [], body: serverSummary(step) };
  }
  return { label: view.label, ...shown };
}

/** A step's settings for its page's Details: its kind's, or the server's
 * summary for a plugin's step (or a config that no longer validates). */
export function stepSettings(step: StepWire): StepSetting[] {
  const view = viewOf(step);
  const shown = view?.settings(step.config);
  if (shown && !("mismatch" in shown)) return shown;
  if (shown) reportMismatch(step.kind, shown);
  const detail = step.summary?.detail?.trim();
  return detail ? [{ label: "Does", value: detail }] : [];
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
 * the range; All (null) is every run finished in the range (the queue is
 * Waiting's). */
export function outcomeFilter(outcome: Outcome | null, range: RunRange): StepRunsFilter {
  const window = { completed_since: range.since, ...(range.until ? { completed_until: range.until } : {}) };
  if (outcome === null) return window;
  const state = [...outcome.states];
  return outcome.finished ? { state, ...window } : { state, finished: false };
}

/** One tab on a step's page: All (`key` null) or an outcome, with its
 * count when the counts were read. */
export type OutcomeTab = { key: OutcomeKey | null; label: string; count?: number };

/** A step page's tabs: All, then the kind's outcomes in order, each with its
 * count (the watch summary's, so they match the watch page). An optional
 * outcome (stopped, skipped) gets a tab only above 0, or when it's open. All
 * counts every run finished in the range. */
export function outcomeTabs(step: StepWire, counts: WatchStepRunCounts | null, open: OutcomeKey | null): OutcomeTab[] {
  const outcomes = stepOutcomes(step);
  const shown = counts ? countOutcomes(outcomes, counts) : null;
  const tabs = outcomes
    .filter((outcome) => !outcome.optional || outcome.key === open || shown?.some((s) => s.key === outcome.key))
    .map((outcome) => ({
      key: outcome.key,
      label: outcomeTitle(outcome),
      ...(shown ? { count: shown.find((s) => s.key === outcome.key)?.count ?? 0 } : {}),
    }));
  const total = counts ? Object.values(counts.finished ?? {}).reduce((sum, n) => sum + n, 0) : undefined;
  return [{ key: null, label: "All", ...(total !== undefined ? { count: total } : {}) }, ...tabs];
}

/** The outcome one run falls under: the one whose states hold the run's
 * state, in the run's half (finished when it has a completion time). Null
 * for a state no outcome counts (a state the contract gained, or one in the
 * wrong half): the row then shows no dot, so say so in development, the way
 * `countOutcomes` does. */
export function runOutcome(step: StepWire, run: RunWire): Outcome | null {
  const finished = run.completed_at != null;
  const outcome = stepOutcomes(step).find((o) => o.finished === finished && o.states.some((s) => s === run.state));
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

/** The one line under a run on its step's page. Its state says most of it:
 * queued (or, for a digest delivery, when its digest goes out: a queued
 * digest run is scheduled for its window's close), running, retrying (when, from its backoff), failed
 * (its error), skipped. A run that did its job, or was stopped, is described
 * by its kind from its result (a filter's score and reason, extract's values,
 * a delivery's HTTP status); a plugin's step has no words for its result, so
 * that line is empty. */
export function runNote(step: StepWire, run: RunWire): RunNote {
  const view = viewOf(step);
  const error = run.error?.trim() ?? "";
  if (run.completed_at == null) {
    if (run.state === RUN.running) return "Running now";
    if (run.state === RUN.failed) {
      if (run.scheduled_at) return { lead: "Retrying", at: run.scheduled_at, ...(error ? { rest: error } : {}) };
      return error ? `Retrying: ${error}` : "Retrying";
    }
    if (view?.digest(step.config)) {
      return run.scheduled_at ? { lead: "Sending", at: run.scheduled_at } : "Waiting to send";
    }
    return "Waiting for its turn";
  }
  if (run.state === RUN.failed || run.state === RUN.errored) return error || "Failed";
  if (run.state === RUN.skipped) return "Skipped";
  if (view === null || run.result == null) return "";
  const note = view.note(run.result, step.config);
  if (typeof note === "string" || !("mismatch" in note)) return note;
  reportMismatch(step.kind, note);
  return "";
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
