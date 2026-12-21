import type { ActivityList } from "@magpie/api-utils";
import type { ActivityFigures } from "@magpie/schema";

/** The lists a chart draws: every one but waiting, which is the queue now. */
export type ChartedList = Exclude<ActivityList, "waiting">;

/** Each charted list's color, a theme token: what's sent and what failed in
 * their status colors, what was filtered out muted, judging in the accent. */
export const FIGURE_COLOR: Record<ChartedList, string> = {
  judged: "var(--role-accent)",
  filtered_out: "color-mix(in oklab, var(--role-muted) 45%, transparent)",
  delivered: "var(--role-success)",
  failed: "var(--role-danger)",
};

/** A figure's change against the same figure over the range before, as a
 * percent ("▲ 18%", "▼ 2%", "0%"); null when there's nothing before to
 * compare against (unread, or 0). Shown muted: up is good for some figures
 * and bad for others. */
export function figureChange(now: number, before: number | undefined): string | null {
  if (!before) return null;
  const percent = Math.round(((now - before) / before) * 100);
  if (percent === 0) return "0%";
  return `${percent > 0 ? "▲" : "▼"} ${Math.abs(percent)}%`;
}

/** One watch's share as its row reads it: how much of what its filters
 * judged they held back, as a whole percent (null when nothing was judged). */
export function filteredShare(figures: ActivityFigures): number | null {
  const judged = figures.judged ?? 0;
  return judged > 0 ? Math.round((100 * (figures.filtered_out ?? 0)) / judged) : null;
}
