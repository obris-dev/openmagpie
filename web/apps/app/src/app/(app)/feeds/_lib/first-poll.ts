// Where a new source's first poll starts: now, or up to a day back, picked
// as an amount and minutes or hours. A feed that has never polled takes any
// past start (it has recorded nothing); one that has keeps the server's
// floor (what it keeps), which a day can reach only on a 1-day feed.

import { INTERVAL_UNIT, INTERVAL_UNIT_SECONDS, secondsOf } from "@/app/_lib/interval";
import { AGO_UNIT_LABEL } from "./collect-from";

export const FIRST_POLL = { NOW: "now", EARLIER: "earlier" } as const;
export type FirstPoll = (typeof FIRST_POLL)[keyof typeof FIRST_POLL];

export const FIRST_POLL_LABEL: Record<FirstPoll, string> = {
  [FIRST_POLL.NOW]: "Now",
  [FIRST_POLL.EARLIER]: "Earlier…",
};

export const FIRST_POLL_UNITS = [INTERVAL_UNIT.MINUTES, INTERVAL_UNIT.HOURS] as const;
export type FirstPollUnit = (typeof FIRST_POLL_UNITS)[number];
/** The unit choices, worded as a resync's time ago ("hours ago"). */
export const FIRST_POLL_UNIT_OPTIONS = FIRST_POLL_UNITS.map((unit) => ({ value: unit, label: AGO_UNIT_LABEL[unit] }));

export type FirstPollAgo = { amount: string; unit: FirstPollUnit };
export const FIRST_POLL_DEFAULT: FirstPollAgo = { amount: "2", unit: INTERVAL_UNIT.HOURS };

export type FirstPollChoice = { from: FirstPoll; ago: FirstPollAgo };
export const FIRST_POLL_NOW: FirstPollChoice = { from: FIRST_POLL.NOW, ago: FIRST_POLL_DEFAULT };

const DAY_HOURS = 24;

/** How far back the first poll may start, in hours. A day; on a 1-day feed
 * that has polled (the server holds it to what it keeps) an hour less, so a
 * day doesn't land on that floor. */
export function firstPollMaxHours({ polled, retentionDays }: { polled: boolean; retentionDays: number }): number {
  return polled && retentionDays <= 1 ? DAY_HOURS - 1 : DAY_HOURS;
}

/** Why the choice can't be sent, or "" when it can. Under a day, the cap
 * is what the feed keeps, so it says so (as Resync's limit does). */
export function firstPollProblem(choice: FirstPollChoice, maxHours: number): string {
  if (choice.from === FIRST_POLL.NOW) return "";
  const seconds = secondsOf(choice.ago);
  if (seconds === null || seconds < INTERVAL_UNIT_SECONDS[INTERVAL_UNIT.MINUTES]) return "Enter at least 1 minute.";
  if (seconds > maxHours * INTERVAL_UNIT_SECONDS[INTERVAL_UNIT.HOURS]) {
    return maxHours < DAY_HOURS
      ? `Up to ${maxHours} hours back: this feed keeps items for 1 day.`
      : `Choose up to ${maxHours} hours.`;
  }
  return "";
}

/** The start to send as each new source's `last_event_at`, or null for now.
 * Worked out at save (`now`, the clock by default). Assumes no problem. */
export function firstPollStart(choice: FirstPollChoice, now: number = Date.now()): string | null {
  if (choice.from === FIRST_POLL.NOW) return null;
  return new Date(now - (secondsOf(choice.ago) ?? 0) * 1000).toISOString();
}

/** What the feed form needs from a choice: its problem ("" when none), the
 * Advanced heading's word for it (`firstPollSummary`), and the start to
 * send. A paused feed takes none (resuming starts every source from now), so
 * nothing there is checked or sent. */
export function firstPollOf(
  choice: FirstPollChoice,
  { paused, maxHours }: { paused: boolean; maxHours: number },
): { problem: string; summary: string | null; start: () => string | null } {
  if (paused) return { problem: "", summary: null, start: () => null };
  return {
    problem: firstPollProblem(choice, maxHours),
    summary: firstPollSummary(choice, maxHours),
    start: () => firstPollStart(choice),
  };
}

/** The Advanced heading's word for a choice off its default: "First poll
 * from 2 hours ago". None for now or a choice with a problem. */
export function firstPollSummary(choice: FirstPollChoice, maxHours: number): string | null {
  if (choice.from === FIRST_POLL.NOW || firstPollProblem(choice, maxHours)) return null;
  const amount = Number(choice.ago.amount.trim());
  const unit = choice.ago.unit === INTERVAL_UNIT.MINUTES ? "minute" : "hour";
  return `First poll from ${amount} ${unit}${amount === 1 ? "" : "s"} ago`;
}
