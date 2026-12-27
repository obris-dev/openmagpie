// A resync's words: how it names a whole feed's sources, what its toast
// says it did, and why it's off. The time it moves to is `collect-from`.

import type { SourceSeekResult } from "@magpie/schema";
import { formatCount } from "@magpie/ui";

import { COLLECT_FROM } from "./collect-from";

/** A resync's names, as its menu items and its drawer's title show them. */
export const RESYNC_LABEL = {
  RESYNC: "Resync from…",
  RESUME_AND_RESYNC: "Resume and resync from…",
} as const;

/** A resync drawer's button, and its words while it runs. */
export const RESYNC_BUTTON = {
  RESYNC: { idle: "Resync", busy: "Resyncing…" },
  RESUME_AND_RESYNC: { idle: "Resume and resync", busy: "Resuming…" },
} as const;

/** Why a resync is off, as its menu item's second line (a running feed's
 * Resync in the "⋯" menu, a paused one's Resume and resync): the feed has
 * no sources. */
export const RESYNC_NO_SOURCES = "Add a source first";

/** What a resume with a time says when its sources weren't moved (the
 * answer has no `resynced_to`), or null: it says nothing otherwise, and
 * nothing when the time sent was now, which a plain resume already is. */
export function resumeNotice(resyncedTo: string | null, sent: string): { title: string; body: string } | null {
  if (resyncedTo !== null || sent === COLLECT_FROM.NOW) return null;
  return {
    title: "Resumed from now",
    body: "Its sources weren't moved. Resync the feed to collect the posts it missed.",
  };
}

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
