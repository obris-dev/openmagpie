// Where a resync moves a feed's sources to. It sends the server's own values
// (`now`, `oldest`, a time ago, an exact time) and the server resolves them on
// its clock. Day starts are worked out in the reader's own time zone
// (`local-time`). A new source's first poll is `first-poll`.

import { formatCount } from "@magpie/ui";

import { localInput, startOfDay, startOfWeek } from "@/app/_lib/local-time";
import { INTERVAL_UNIT, secondsOf, type IntervalAmount, type IntervalUnit } from "@/app/_lib/interval";

export const COLLECT_FROM = {
  NOW: "now",
  TODAY: "today",
  YESTERDAY: "yesterday",
  THIS_WEEK: "this-week",
  OLDEST: "oldest",
  AGO: "ago",
  AT: "at",
} as const;
export type CollectFrom = (typeof COLLECT_FROM)[keyof typeof COLLECT_FROM];

// How far back each preset reaches at most, in days (the start of this week
// can be up to 7 days ago); a feed that keeps items for less doesn't offer it.
const REACH_DAYS: Partial<Record<CollectFrom, number>> = {
  [COLLECT_FROM.TODAY]: 1,
  [COLLECT_FROM.YESTERDAY]: 2,
  [COLLECT_FROM.THIS_WEEK]: 7,
};

const LABEL: Record<CollectFrom, string> = {
  [COLLECT_FROM.NOW]: "Now (skip everything posted so far)",
  [COLLECT_FROM.TODAY]: "The start of today",
  [COLLECT_FROM.YESTERDAY]: "The start of yesterday",
  [COLLECT_FROM.THIS_WEEK]: "The start of this week",
  [COLLECT_FROM.OLDEST]: "As far back as the feed keeps items",
  [COLLECT_FROM.AGO]: "Hours or days ago…",
  [COLLECT_FROM.AT]: "A date and time…",
};

// The units a time ago is typed in.
export const AGO_UNIT_LABEL: Record<IntervalUnit, string> = {
  [INTERVAL_UNIT.MINUTES]: "minutes ago",
  [INTERVAL_UNIT.HOURS]: "hours ago",
  [INTERVAL_UNIT.DAYS]: "days ago",
};

/** The choice as the form holds it: which option, and the typed time ago and
 * date-time (kept while another option is picked). */
export type FromChoice = { to: CollectFrom; ago: IntervalAmount; at: string };

/** "1 day", "30 days". */
export function daysOf(days: number): string {
  return `${formatCount(days)} ${days === 1 ? "day" : "days"}`;
}

/** The earliest time a feed's sources can collect from: retention back from
 * `now`, up to the next whole minute (the pickers work in minutes, so the
 * earliest choice must itself pass the server's check). */
export function earliestFrom(now: number, retentionDays: number): Date {
  return new Date(Math.ceil((now - retentionDays * 86400 * 1000) / 60_000) * 60_000);
}

/** A starting choice: `to`, with a time ago of 24 hours and a date-time of
 * yesterday's midnight (or the earliest the feed keeps, if later). */
export function fromChoice(to: CollectFrom, openedAt: number, retentionDays: number): FromChoice {
  const at = Math.max(startOfDay(1, new Date(openedAt)).getTime(), earliestFrom(openedAt, retentionDays).getTime());
  return { to, ago: { amount: "24", unit: INTERVAL_UNIT.HOURS }, at: localInput(new Date(at)) };
}

/** The options a feed keeping items for `retentionDays` offers. */
export function fromOptions(retentionDays: number): { value: CollectFrom; label: string }[] {
  return Object.values(COLLECT_FROM)
    .filter((option) => (REACH_DAYS[option] ?? 0) <= retentionDays)
    .map((option) => ({
      value: option,
      label: option === COLLECT_FROM.OLDEST ? `${LABEL[option]} (${daysOf(retentionDays)})` : LABEL[option],
    }));
}

/** What's wrong with the typed time ago and date-time, "" for each that's fine
 * (or not the option picked). `now` is when the form opened. */
export function fromProblems(
  choice: FromChoice,
  retentionDays: number,
  now: number,
): { ago: string; at: string } {
  const tooFar = `Up to ${daysOf(retentionDays)} back: this feed keeps items for ${daysOf(retentionDays)}.`;
  const seconds = secondsOf(choice.ago);
  const ago =
    choice.to !== COLLECT_FROM.AGO
      ? ""
      : seconds === null
        ? "Enter how long ago, above zero."
        : seconds > retentionDays * 86400
          ? tooFar
          : "";
  const atDate = new Date(choice.at);
  const at =
    choice.to !== COLLECT_FROM.AT
      ? ""
      : Number.isNaN(atDate.getTime())
        ? "Choose a date and time."
        : atDate.getTime() > now
          ? "Choose a time that has passed."
          : atDate < earliestFrom(now, retentionDays)
            ? tooFar
            : "";
  return { ago, at };
}

/** The choice as a resync sends it: the server's `now` / `oldest`, a time ago
 * in minutes (`90m`), or an exact time. "" when the typed part is unreadable.
 * Worked out when Resync is pressed, so a day start is today's. */
export function seekValue(choice: FromChoice): string {
  switch (choice.to) {
    case COLLECT_FROM.NOW:
    case COLLECT_FROM.OLDEST:
      return choice.to;
    case COLLECT_FROM.TODAY:
      return startOfDay(0).toISOString();
    case COLLECT_FROM.YESTERDAY:
      return startOfDay(1).toISOString();
    case COLLECT_FROM.THIS_WEEK:
      return startOfWeek().toISOString();
    case COLLECT_FROM.AGO: {
      const seconds = secondsOf(choice.ago);
      return seconds === null ? "" : `${Math.max(1, Math.round(seconds / 60))}m`;
    }
    case COLLECT_FROM.AT: {
      const at = new Date(choice.at);
      return Number.isNaN(at.getTime()) ? "" : at.toISOString();
    }
  }
}
