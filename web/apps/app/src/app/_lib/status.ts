import { STATUS_TONE, type StatusTone } from "@magpie/ui";

/** A feed's or watch's on/off state as its status dot reads. Paused is a
 * choice the user made, not a problem, so it's neutral. */
export function activeStatus(isActive: boolean): { label: string; tone: StatusTone } {
  return isActive ? { label: "Active", tone: STATUS_TONE.POSITIVE } : { label: "Paused", tone: STATUS_TONE.NEUTRAL };
}

/** How a paused watch reads, and the queued work it holds: the header's
 * status, a held run's status, the waiting tab and the journey's held step. */
export const PAUSED = activeStatus(false);

/** A plain Start or Resume's second line in its split button's menu: it
 * starts from now, as turning something on does. */
export const FROM_NOW_ON = "With new posts from now on";
