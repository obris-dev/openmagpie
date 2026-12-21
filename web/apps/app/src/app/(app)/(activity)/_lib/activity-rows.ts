import type { ActivityList } from "@magpie/api-utils";
import type { ActivityListResponse, ActivityRowOutcome, ActivityStep, ActivityWatch } from "@magpie/schema";
import { STATUS_TONE, type StatusTone } from "@magpie/ui";

import { PAUSED } from "@/app/_lib/status";
import type { RunRow } from "../../watches/_lib/run-rows";

/** The Activity lists as tabs, in order: the key the URL and the API use,
 * and its word. Keyed by every list the summary's figures count, so the
 * contract holds the set. */
export const ACTIVITY_TABS: Record<ActivityList, string> = {
  entered: "Entered",
  filtered_out: "Filtered out",
  delivered: "Delivered",
  failed: "Failed",
  waiting: "Waiting",
};

/** The tabs in their order. */
export const ACTIVITY_LISTS = Object.keys(ACTIVITY_TABS) as ActivityList[];

/** The list the page opens on when the URL names none. */
export const FIRST_LIST: ActivityList = "delivered";

/** Whether a URL's `?outcome=` names a list. */
export function isActivityList(value: string): value is ActivityList {
  return Object.hasOwn(ACTIVITY_TABS, value);
}

/** What a run was, as its row says it: a word and the dot's tone. */
const ROW_OUTCOME: Record<ActivityRowOutcome, { label: string; tone: StatusTone }> = {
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
  outcome: ActivityRowOutcome;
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
    items: (page.items ?? []).map(({ outcome, run }) => {
      const post = posts[run.feed_item_id];
      return {
        run,
        post,
        feedName: post ? feeds[post.feed_id]?.name : undefined,
        outcome,
        watch: watches[run.watch_id],
        step: steps[run.action_id],
      };
    }),
    next_cursor: page.next_cursor,
  };
}

/** A row's dot and word. A waiting run of a paused watch reads Paused: its
 * watch holds it, as on a step's page. */
export function rowStatus(row: ActivityRow): { label: string; tone: StatusTone } {
  if (row.outcome === "waiting" && row.watch?.is_active === false) return PAUSED;
  return ROW_OUTCOME[row.outcome];
}

const RUNS = { one: "run", many: "runs" };

/** What each list's rows are, for its footer and empty line: entered lists
 * posts (each the one run where its post came in), the rest runs. Keyed by
 * every list, so a new one has to say. */
const LIST_NOUN: Record<ActivityList, { one: string; many: string }> = {
  entered: { one: "post", many: "posts" },
  filtered_out: RUNS,
  delivered: RUNS,
  failed: RUNS,
  waiting: RUNS,
};

/** A list's noun (`LIST_NOUN`). */
export function listNoun(list: ActivityList): { one: string; many: string } {
  return LIST_NOUN[list];
}

/** An empty list's one line, as a step's page says it: what it covers over
 * the range (waiting is the queue now, no range). */
export function emptyListTitle(list: ActivityList, rangePhrase: string): string {
  const what = `No ${listNoun(list).many} ${ACTIVITY_TABS[list].toLowerCase()}`;
  return list === "waiting" ? what : `${what} ${rangePhrase}`.trim();
}
