// Turning a paste into sources to add. Only the reading of
// what each line IS happens here; whether a source can be added (a valid URL,
// a connector the server runs, already on the feed) is the server's check.
// A spec is normalized the way the server's spec models normalize it
// (subreddit names and Product Hunt topics lowercased), so the same source
// has the same key on both sides (source-batch.ts matches by it).

import type { NewSource } from "@magpie/api-utils";

/** The built-in source kinds, as the server names them (the spec `kind`). */
export const SOURCE_KIND = {
  REDDIT: "reddit_subreddit",
  RSS: "rss",
  HN_FEED: "hn_feed",
  HN_COMMENT: "hn_comment",
  YOUTUBE: "youtube_search",
  PRODUCT_HUNT: "producthunt_launches",
  X: "twitter_search",
} as const;
export type SourceKind = (typeof SOURCE_KIND)[keyof typeof SOURCE_KIND];

/** How to read a line: as one kind, or worked out from the line itself
 * (`auto`, what "Add a source" does with what's typed). */
export const ADD_AS = {
  AUTO: "auto",
  SUBREDDIT: SOURCE_KIND.REDDIT,
  RSS: SOURCE_KIND.RSS,
  YOUTUBE: SOURCE_KIND.YOUTUBE,
  HN_COMMENTS: SOURCE_KIND.HN_COMMENT,
  PRODUCT_HUNT: SOURCE_KIND.PRODUCT_HUNT,
  X: SOURCE_KIND.X,
} as const;
export type AddAs = (typeof ADD_AS)[keyof typeof ADD_AS];

/** One line of a paste: the source it reads as, or why it couldn't be read. */
export type ParsedLine = { line: string; source: NewSource } | { line: string; problem: string };

export const SUBREDDIT_NAME = /^[A-Za-z0-9_]{1,21}$/;
const SUBREDDIT_REF = /^\/?r\/([A-Za-z0-9_]{1,21})\/?$/i;
const REDDIT_URL = /^(?:https?:\/\/)?(?:[a-z]+\.)?reddit\.com\/r\/([A-Za-z0-9_]{1,21})(?:[/?#].*)?$/i;
const PRODUCT_HUNT_URL = /^(?:https?:\/\/)?(?:www\.)?producthunt\.com\/topics\/([a-z0-9-]+)\/?(?:[?#].*)?$/i;
const HN_URL = /^(?:https?:\/\/)?news\.ycombinator\.com\/(newest|show|shownew|ask)\/?$/i;
const HN_FEED: Record<string, string> = { newest: "new", show: "show", shownew: "show", ask: "ask" };
const URL_LIKE = /^https?:\/\/\S+$/i;
const UNRECOGNIZED = "Not recognized";

/** One entry of a box and the line it's on (0-based). */
export type BoxEntry = { lineNo: number; value: string };

/** A box's entries, one per non-blank line; a list of names on one line
 * ("selfhosted, opensource") is several entries on that line. `comments`
 * skips lines starting with `#`: only for kinds where no value can start
 * with one (a search for `#homelab` is a real search). */
export function entriesOfText(text: string, as: AddAs, comments: boolean): BoxEntry[] {
  return text.split(/\r?\n/).flatMap((raw, lineNo) => {
    const line = raw.trim();
    if (!line || (comments && line.startsWith("#"))) return [];
    return entriesOf(line, as).map((value) => ({ lineNo, value }));
  });
}

/** The text with one entry taken out: its whole line, or just that name when
 * the line lists several. */
export function withoutEntry(text: string, lineNo: number, entry: string, as: AddAs): string {
  const lines = text.split(/\r?\n/);
  const line = lines[lineNo]?.trim();
  if (line === undefined) return text;
  const rest = entriesOf(line, as).filter((part, at, parts) => at !== parts.indexOf(entry));
  if (rest.length === 0) lines.splice(lineNo, 1);
  else lines[lineNo] = rest.join(", ");
  return lines.join("\n");
}

function entriesOf(line: string, as: AddAs): string[] {
  return as === ADD_AS.SUBREDDIT || (as === ADD_AS.AUTO && !line.includes("://")) ? splitList(line) : [line];
}

function splitList(line: string): string[] {
  const parts = line.split(/[,\s]+/).filter(Boolean);
  // Only a list of subreddit-looking names splits; a search phrase stays whole.
  return parts.length > 1 && parts.every((part) => SUBREDDIT_NAME.test(part.replace(/^\/?r\//i, ""))) && line.includes(",")
    ? parts
    : [line];
}

/** One entry read as `as` (or worked out, for `auto`). */
export function parseLine(line: string, as: AddAs): ParsedLine {
  switch (as) {
    case ADD_AS.SUBREDDIT: {
      const name = subredditOf(line) ?? (SUBREDDIT_NAME.test(line) ? line : null);
      return name ? ok(line, { kind: as, subreddit: name.toLowerCase() }) : bad(line, "Invalid name");
    }
    case ADD_AS.RSS:
      return URL_LIKE.test(line) ? ok(line, { kind: as, url: line }) : bad(line, "Invalid address");
    case ADD_AS.YOUTUBE:
    case ADD_AS.HN_COMMENTS:
    case ADD_AS.X:
      return ok(line, { kind: as, query: line });
    case ADD_AS.PRODUCT_HUNT:
      return ok(line, { kind: as, topic: (PRODUCT_HUNT_URL.exec(line)?.[1] ?? line).toLowerCase() });
    default:
      return autoLine(line);
  }
}

/** A line read on its own: a subreddit, a Product Hunt topic, a Hacker News
 * list, a YouTube search page, or any other web address as an RSS feed. A bare
 * word could be a subreddit or a search, so it isn't recognized on its own. */
function autoLine(line: string): ParsedLine {
  const subreddit = subredditOf(line);
  if (subreddit) return ok(line, { kind: ADD_AS.SUBREDDIT, subreddit: subreddit.toLowerCase() });
  const topic = PRODUCT_HUNT_URL.exec(line)?.[1];
  if (topic) return ok(line, { kind: ADD_AS.PRODUCT_HUNT, topic: topic.toLowerCase() });
  const hn = HN_URL.exec(line)?.[1]?.toLowerCase();
  if (hn) return ok(line, { kind: SOURCE_KIND.HN_FEED, feed: HN_FEED[hn] });
  const search = youtubeSearchOf(line);
  if (search) return ok(line, { kind: ADD_AS.YOUTUBE, query: search });
  if (URL_LIKE.test(line)) return ok(line, { kind: ADD_AS.RSS, url: line });
  return bad(line, UNRECOGNIZED);
}

function subredditOf(line: string): string | null {
  return SUBREDDIT_REF.exec(line)?.[1] ?? REDDIT_URL.exec(line)?.[1] ?? null;
}

function youtubeSearchOf(line: string): string | null {
  try {
    const url = new URL(line);
    if (!/(^|\.)youtube\.com$/i.test(url.hostname) || url.pathname !== "/results") return null;
    return url.searchParams.get("search_query")?.trim() || null;
  } catch {
    return null;
  }
}

function ok(line: string, spec: NewSource["spec"]): ParsedLine {
  return { line, source: { spec } };
}

function bad(line: string, problem: string): ParsedLine {
  return { line, problem };
}
