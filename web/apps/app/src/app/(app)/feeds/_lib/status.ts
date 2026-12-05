import { STATUS_TONE, type StatusTone } from "@magpie/ui";

/** A feed's polling state as its status dot reads. Paused is a choice the
 * user made, not a problem, so it's neutral. */
export function feedStatus(isActive: boolean): { label: string; tone: StatusTone } {
  return isActive ? { label: "Active", tone: STATUS_TONE.POSITIVE } : { label: "Paused", tone: STATUS_TONE.NEUTRAL };
}
