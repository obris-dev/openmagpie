// A resync's words: how it names a whole feed's sources, what its toast
// says it did, and why it's off. The time it moves to is `collect-from`.

import type { SourceSeekResult } from "@magpie/schema";
import { formatCount } from "@magpie/ui";

/** Why Resync is off: the feed is paused (resuming starts every source from
 * now, which would undo it), or it has no sources. */
export const RESYNC_OFF = {
  PAUSED: "Resume the feed to resync",
  NO_SOURCES: "Add a source to resync",
} as const;

/** A whole feed's sources as a resync names them: "its 1 source", "all 40 sources". */
export function allSourcesDisplay(n: number): string {
  return n === 1 ? "its 1 source" : `all ${formatCount(n)} sources`;
}

/** A count of sources and its verb: "1 source collects", "3 sources collect". */
function sourceCount(n: number, one: string, many: string): string {
  return `${formatCount(n)} ${n === 1 ? `source ${one}` : `sources ${many}`}`;
}

/** What a resync did, counted in sources (never posts: those come with the
 * next poll): "2 sources collect posts again | 1 source skips ahead". */
export function tally(result: SourceSeekResult): string {
  const parts = [];
  if (result.rewound) parts.push(sourceCount(result.rewound, "collects", "collect") + " posts again");
  if (result.advanced) parts.push(sourceCount(result.advanced, "skips", "skip") + " ahead");
  if (result.unchanged) parts.push(sourceCount(result.unchanged, "is", "are") + " already there");
  return parts.join(" | ") || "Already there";
}
