import { PILL_TONE, type PillTone } from "../../_components/status-pill";

/** A feed's polling state as its pill reads. */
export function feedStatus(isActive: boolean): { label: string; tone: PillTone } {
  return isActive ? { label: "Active", tone: PILL_TONE.QUIET } : { label: "Paused", tone: PILL_TONE.WARNING };
}
