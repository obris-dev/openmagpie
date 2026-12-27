// Starting a paused watch with earlier posts too: the posts its feeds
// already have from up to a day back (`_lib/time-ago`), sent as a duration
// the server works out on its own clock and holds to the same limit
// (`WATCH_OCCURRED_SINCE_MAX_HOURS`).

import { DAY_HOURS, agoMinutes, agoProblem, type AgoAmount } from "@/app/_lib/time-ago";

/** Why the amount can't be sent, or "" when it can. */
export function occurredSinceProblem(amount: AgoAmount): string {
  return agoProblem(amount, DAY_HOURS);
}

/** The server's value, in minutes (`90m`). Assumes no problem. */
export function occurredSinceValue(amount: AgoAmount): string {
  return `${agoMinutes(amount)}m`;
}
