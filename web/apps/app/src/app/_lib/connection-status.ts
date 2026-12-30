import type { ConnectionStatusResponse } from "@magpie/schema";
import { STATUS_TONE, type StatusTone } from "@magpie/ui";

/** A connection's status as its row says it: the word, its tone, and the
 * reason behind it (what it couldn't reach, the problem it answered with).
 * Every kind's list says it the same (Settings | LLM, Settings | Slack). */
export type ConnectionStatus = { label: string; tone: StatusTone; reason: string | null };

export const CONNECTION_STATUS = {
  NOT_CHECKED: "Not checked yet",
  CHECKING: "Checking…",
  REACHABLE: "Reachable",
  PROBLEM: "Problem",
  UNREACHABLE: "Can't reach",
} as const;

/** What its last check found (none: not checked yet). */
export function connectionStatusOf(status: ConnectionStatusResponse | undefined): ConnectionStatus {
  if (!status?.checked_at) {
    const label = status?.checking ? CONNECTION_STATUS.CHECKING : CONNECTION_STATUS.NOT_CHECKED;
    return { label, tone: STATUS_TONE.NEUTRAL, reason: null };
  }
  if (!status.available) {
    return { label: CONNECTION_STATUS.UNREACHABLE, tone: STATUS_TONE.WARNING, reason: status.unreachable_reason ?? null };
  }
  if (status.problem) return { label: CONNECTION_STATUS.PROBLEM, tone: STATUS_TONE.WARNING, reason: status.problem };
  return { label: CONNECTION_STATUS.REACHABLE, tone: STATUS_TONE.POSITIVE, reason: null };
}
