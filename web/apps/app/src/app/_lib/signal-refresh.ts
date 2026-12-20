import { RESULT, isGone, openbowerSignalActions } from "@magpie/api-utils";
import type { OpenBowerSignalColumn } from "@magpie/schema";

import { redirectIfUnauthenticated } from "@/app/_lib/ensure-ok";
import { announceSignalSaved } from "@/app/_lib/signal-channel";
import { refreshOutcome } from "./signal-columns";

/** How a Refresh columns ended. */
export const REFRESHED = { READ: "read", GONE: "gone", REFUSED: "refused" } as const;

export type Refreshed =
  /** Read: the columns now, and what changed in words ("2 columns changed."). */
  | { status: typeof REFRESHED.READ; columns: OpenBowerSignalColumn[]; said: string }
  /** The signal was deleted elsewhere. */
  | { status: typeof REFRESHED.GONE }
  /** Refused: the failure, for each caller to say in its own place (Settings
   * puts a saved URL that stopped working under its URL box). */
  | { status: typeof REFRESHED.REFUSED; failure: { body?: unknown; message: string; httpStatus?: number } };

/** Read signal `id`'s columns from OpenBower again (Settings' drawer and an
 * OpenBower step both press Refresh columns), `before` the ones shown, so what
 * changed can be said. A read tells the other tabs (a step's Send to there
 * shows the new columns). Null when the session ended (sent to log in). */
export async function refreshSignalColumns(id: string, before: OpenBowerSignalColumn[]): Promise<Refreshed | null> {
  const res = await openbowerSignalActions.refresh(id);
  if (redirectIfUnauthenticated(res)) return null;
  if (res.status !== RESULT.OK) {
    if (isGone(res)) return { status: REFRESHED.GONE };
    return { status: REFRESHED.REFUSED, failure: res };
  }
  const columns = res.data.columns ?? [];
  announceSignalSaved({ id, created: false });
  return { status: REFRESHED.READ, columns, said: refreshOutcome(before, columns) };
}
