import type { ActivityList } from "@magpie/api-utils";
import {
  ActivityRowStatusSchema,
  type ActivityListResponse,
  type ActivityRowStatus,
  type ActivitySetup,
  type ActivityStep,
  type ActivityWatch,
} from "@magpie/schema";
import { STATUS_TONE, type StatusTone } from "@magpie/ui";

import { PAUSED } from "@/app/_lib/status";
import type { Noun } from "@/app/_lib/noun";
import { RUN_NOUN, entryTime, runTime, type RunRow, type RunTime } from "../../watches/_lib/run-rows";
import { ROLE_WORDS, STEP_ROLE, type AddableRole } from "../../watches/_lib/step-forms";
import type { RunWire } from "../../watches/_lib/steps";

/** The stages posts reach (the API's `?stage=`), each a list and a figure:
 * what the per-list rules compare against. */
export const STAGE = {
  ENTERED: "entered",
  FILTERED_OUT: "filtered_out",
  DELIVERED: "delivered",
  FAILED: "failed",
  WAITING: "waiting",
} as const satisfies Record<string, ActivityList>;

/** What a row's run was (`ActivityRowStatus`). */
const ROW = ActivityRowStatusSchema.enum;

/** The lists a chart draws: every one but waiting, which is the queue now. */
export type ChartedList = Exclude<ActivityList, typeof STAGE.WAITING>;

/** Whether a list has a chart (every one but waiting). */
export function isCharted(list: ActivityList): list is ChartedList {
  return list !== STAGE.WAITING;
}

/** Everything one list says: its word (its tab, its heading, its chart), what
 * its rows are (its footer, empty line and loading text), the time a row
 * shows, and its chart's color, a theme token (none for waiting). */
type ListSpec<L extends ActivityList> = {
  label: string;
  noun: Noun;
  time: (run: RunWire) => RunTime | null;
  color: L extends ChartedList ? string : null;
};

const POSTS: Noun = { one: "post", many: "posts" };

/** The Activity lists, in tab order, each entry whole: the key the URL and
 * the API use. Entered lists posts (each the one run where its post came
 * in) by when they came in, the rest runs by when they were processed (or
 * queued, while waiting). What's sent and what failed take their status
 * colors, what was filtered out muted, what entered the brand teal (a
 * primary button's fill, the same in both themes). Keyed by every list the
 * summary's figures count, so the contract holds the set. */
export const LISTS: { [L in ActivityList]: ListSpec<L> } = {
  entered: { label: "Entered", noun: POSTS, time: entryTime, color: "var(--color-signal)" },
  filtered_out: {
    label: "Filtered out",
    noun: RUN_NOUN,
    time: runTime,
    color: "color-mix(in oklab, var(--role-muted) 45%, transparent)",
  },
  delivered: { label: "Delivered", noun: RUN_NOUN, time: runTime, color: "var(--role-success)" },
  failed: { label: "Failed", noun: RUN_NOUN, time: runTime, color: "var(--role-danger)" },
  waiting: { label: "Waiting", noun: RUN_NOUN, time: runTime, color: null },
};

/** The tabs in their order. */
export const ACTIVITY_LISTS = Object.keys(LISTS) as ActivityList[];

/** The list the page opens on when the URL names none. */
export const FIRST_LIST = STAGE.DELIVERED;

/** Whether a URL's `?stage=` names a list. */
export function isActivityList(value: string): value is ActivityList {
  return Object.hasOwn(LISTS, value);
}

/** What a run was, as its row says it: a word and the dot's tone. */
const ROW_STATUS: Record<ActivityRowStatus, { label: string; tone: StatusTone }> = {
  passed: { label: "Passed", tone: STATUS_TONE.POSITIVE },
  filtered_out: { label: "Filtered out", tone: STATUS_TONE.NEUTRAL },
  delivered: { label: "Delivered", tone: STATUS_TONE.POSITIVE },
  failed: { label: "Failed", tone: STATUS_TONE.DANGER },
  waiting: { label: "Waiting", tone: STATUS_TONE.NEUTRAL },
  skipped: { label: "Skipped", tone: STATUS_TONE.NEUTRAL },
};

/** One Activity row: the run with its post and feed (as a step's page joins
 * them), what it was, and its watch and step from the page's side tables
 * (absent when deleted since). */
export type ActivityRow = RunRow & {
  status: ActivityRowStatus;
  watch: ActivityWatch | undefined;
  step: ActivityStep | undefined;
};

/** Join a page's rows to its side tables as the page arrives, so paging
 * keeps them (the list holds rows, not the response). */
export function activityRowsOf(page: ActivityListResponse): { items: ActivityRow[]; next_cursor?: string | null } {
  const posts = page.feed_items ?? {};
  const feeds = page.feeds ?? {};
  const watches = page.watches ?? {};
  const steps = page.actions ?? {};
  return {
    items: (page.items ?? []).map(({ status, run }) => {
      const post = posts[run.feed_item_id];
      return {
        run,
        post,
        feedName: post ? feeds[post.feed_id]?.name : undefined,
        status,
        watch: watches[run.watch_id],
        step: steps[run.action_id],
      };
    }),
    next_cursor: page.next_cursor,
  };
}

/** A run status's dot and word, as a row says it (also Activity's guide,
 * picturing the rows to come). */
export function runStatus(status: ActivityRowStatus): { label: string; tone: StatusTone } {
  return ROW_STATUS[status];
}

/** A row's dot and word. A waiting run of a paused watch reads Paused: its
 * watch holds it, as on a step's page. */
export function rowStatus(row: ActivityRow): { label: string; tone: StatusTone } {
  if (row.status === ROW.waiting && row.watch?.is_active === false) return PAUSED;
  return ROW_STATUS[row.status];
}

/** Whether the page shows one watch, paused: its queue isn't waiting to go. */
export type StageOptions = { watchPaused?: boolean };

/** A list's word, as its cell, heading and empty line say it: a paused
 * watch's waiting runs are held, so its Waiting reads Paused, as a step's
 * page says it. */
export function stageLabel(list: ActivityList, { watchPaused = false }: StageOptions = {}): string {
  return watchPaused && list === STAGE.WAITING ? PAUSED.label : LISTS[list].label;
}

/** An empty list's one line, as a step's page says it: what it covers over
 * the range (waiting is the queue now, no range). */
export function emptyListTitle(list: ActivityList, rangePhrase: string, options: StageOptions = {}): string {
  const what = `No ${LISTS[list].noun.many} ${stageLabel(list, options).toLowerCase()}`;
  return list === STAGE.WAITING ? what : `${what} ${rangePhrase}`.trim();
}

/** What an empty list is missing, when it's a kind of step no watch has: the
 * list can't fill until one does. */
export type MissingStep = { title: string; label: string; role: AddableRole };

/** An empty Delivered when no watch delivers anywhere, or an empty Filtered
 * out when no watch has a filter: that's what to say (and add) in place of
 * the plain fact. Every other empty list is just empty (Entered fills with
 * or without a filter). */
export function missingStep(list: ActivityList, setup: ActivitySetup | null): MissingStep | null {
  if (!setup) return null;
  if (list === STAGE.DELIVERED && !setup.delivery_step) {
    return { title: "No watch delivers anywhere yet", label: ROLE_WORDS[STEP_ROLE.DELIVERY].add, role: STEP_ROLE.DELIVERY };
  }
  if (list === STAGE.FILTERED_OUT && !setup.filter_step) {
    return { title: "No watch has a filter yet", label: ROLE_WORDS[STEP_ROLE.FILTER].add, role: STEP_ROLE.FILTER };
  }
  return null;
}
