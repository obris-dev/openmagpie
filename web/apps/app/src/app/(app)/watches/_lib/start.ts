// A watch's start words: its Start menu's earlier-posts item, the dialog it
// opens, why that item is off, and what a start that didn't queue them says.
// How far back it goes is `occurred-since`.

/** The start that also runs over earlier posts: the dialog's title, and
 * with "…" its menu item. */
export const START_EARLIER = "Start with earlier posts";

/** The earlier-posts item's second line. */
export const START_EARLIER_DESCRIPTION = "Also run it on posts its feeds have from up to a day back";

/** Why the earlier-posts start is off: the watch has no steps to run. */
export const START_NO_STEPS = "Add a step first";

/** What a start with earlier posts says when its answer queued none
 * (`backfill_id` null, as from an older server); null when they were queued
 * or none were asked for. The start itself shows on the page. */
export function startNotice(
  backfillId: string | null,
  occurredSince: string | null,
): { title: string; body: string } | null {
  if (!occurredSince || backfillId) return null;
  return { title: "Started from now", body: "Its earlier posts weren't run." };
}
