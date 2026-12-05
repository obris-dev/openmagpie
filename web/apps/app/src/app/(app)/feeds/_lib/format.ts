import type { FeedItemWire } from "@magpie/schema";

/** A poll interval as people say it: "5 min", "1 h", "90 s". */
export function formatInterval(seconds: number): string {
  if (seconds % 3600 === 0) return `${seconds / 3600} h`;
  if (seconds % 60 === 0) return `${seconds / 60} min`;
  return `${seconds} s`;
}

/** What an item row shows as its headline: the title, else the first line of
 * its body (tweets and comments have no title), else its id on the source. */
export function itemHeadline(item: FeedItemWire): string {
  const title = item.data?.title?.trim();
  if (title) return title;
  const firstLine = item.data?.content?.trim().split("\n")[0]?.trim();
  return firstLine || item.external_id;
}
