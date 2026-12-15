// A poll interval as people type it: an amount and a unit ("45 minutes",
// "2 hours"), held as text while they type and sent as seconds. The amount and
// unit are the app's shared ones (`app/_lib/interval`); a poll's own bounds
// are here.

import { INTERVAL_UNIT, intervalAmountOf, secondsOf, type IntervalAmount, type IntervalUnit } from "@/app/_lib/interval";

export { secondsOf };
export const POLL_UNIT = INTERVAL_UNIT;
export type PollUnit = IntervalUnit;
export type PollInterval = IntervalAmount;
export const pollIntervalOf = intervalAmountOf;

// The server's floor is a minute; the ceiling keeps a typo (an extra zero)
// from setting a feed that effectively never polls.
export const POLL_MIN_SECONDS = 60;
export const POLL_MAX_SECONDS = 30 * 86_400;

/** Why an interval can't be saved, or "" when it can. */
export function pollIntervalProblem(interval: PollInterval): string {
  const seconds = secondsOf(interval);
  if (seconds === null || seconds < POLL_MIN_SECONDS || seconds > POLL_MAX_SECONDS) {
    return "Choose between 1 minute and 30 days.";
  }
  return "";
}
