import { WatchActivityWindowSchema, type WatchActivityWindow } from "@magpie/schema";

const WINDOW = WatchActivityWindowSchema.enum;

/** How each activity window reads where it labels counts ("Last 7 days").
 * Typed over the contract's windows, so a new one can't ship unlabeled. */
const WINDOW_LABELS: Record<WatchActivityWindow, string> = {
  [WINDOW["24h"]]: "Last 24 hours",
  [WINDOW.yesterday]: "Yesterday",
  [WINDOW["7d"]]: "Last 7 days",
  [WINDOW["30d"]]: "Last 30 days",
};

/** The window counts cover when none was asked for: the server's own default
 * (a summary without `?window=`), and where a page falls back when the
 * summary couldn't be read. Also a valid run-list range (`completed_since`). */
export const DEFAULT_WINDOW: WatchActivityWindow = WINDOW["7d"];

/** The label for the window a summary's counts cover. */
export function windowLabel(window: WatchActivityWindow): string {
  return WINDOW_LABELS[window];
}
