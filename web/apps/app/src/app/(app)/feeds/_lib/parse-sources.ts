// Turning a paste (or an OPML file) into sources to add. Only the reading of
// what each line IS happens here; whether a source can be added (a valid URL,
// a connector the server runs, already on the feed) is the server's check.

import type { NewSource } from "@magpie/api-utils";

/** How to read the lines of a paste: work each line out (`auto`), or take
 * every line as one kind. Values are the source kinds they produce. */
export const ADD_AS = {
  AUTO: "auto",
  SUBREDDIT: "reddit_subreddit",
  RSS: "rss",
  YOUTUBE: "youtube_search",
  HN_COMMENTS: "hn_comment",
  PRODUCT_HUNT: "producthunt_launches",
} as const;
export type AddAs = (typeof ADD_AS)[keyof typeof ADD_AS];

/** One line of a paste: the source it reads as, or why it couldn't be read. */
export type ParsedLine = { line: string; source: NewSource } | { line: string; problem: string };

const SUBREDDIT_NAME = /^[A-Za-z0-9_]{1,21}$/;
const SUBREDDIT_REF = /^\/?r\/([A-Za-z0-9_]{1,21})\/?$/i;
const REDDIT_URL = /^(?:https?:\/\/)?(?:[a-z]+\.)?reddit\.com\/r\/([A-Za-z0-9_]{1,21})(?:[/?#].*)?$/i;
const PRODUCT_HUNT_URL = /^(?:https?:\/\/)?(?:www\.)?producthunt\.com\/topics\/([a-z0-9-]+)\/?(?:[?#].*)?$/i;
const HN_URL = /^(?:https?:\/\/)?news\.ycombinator\.com\/(newest|show|shownew|ask)\/?$/i;
const HN_FEED: Record<string, string> = { newest: "new", show: "show", shownew: "show", ask: "ask" };
const URL_LIKE = /^https?:\/\/\S+$/i;

export const AMBIGUOUS = "Not sure what this is: choose what to add it as.";

/** The paste's lines as sources, one entry per non-blank line (`#` starts a
 * comment). Subreddit lists may also be comma- or space-separated. */
export function parseLines(text: string, as: AddAs): ParsedLine[] {
  const lines = text
    .split(/\r?\n/)
    .map((line) => line.trim())
    .filter((line) => line && !line.startsWith("#"))
    // A list of names on one line ("selfhosted, opensource") is several sources.
    .flatMap((line) => (as === ADD_AS.SUBREDDIT || (as === ADD_AS.AUTO && !line.includes("://")) ? splitList(line) : [line]));
  return lines.map((line) => parseLine(line, as));
}

function splitList(line: string): string[] {
  const parts = line.split(/[,\s]+/).filter(Boolean);
  // Only a list of subreddit-looking names splits; a search phrase stays whole.
  return parts.length > 1 && parts.every((part) => SUBREDDIT_NAME.test(part.replace(/^\/?r\//i, ""))) && line.includes(",")
    ? parts
    : [line];
}

function parseLine(line: string, as: AddAs): ParsedLine {
  switch (as) {
    case ADD_AS.SUBREDDIT: {
      const name = subredditOf(line) ?? (SUBREDDIT_NAME.test(line) ? line : null);
      return name ? ok(line, { kind: as, subreddit: name }) : bad(line, "Not a subreddit name.");
    }
    case ADD_AS.RSS:
      return URL_LIKE.test(line) ? ok(line, { kind: as, url: line }) : bad(line, "Not a web address (starts with https://).");
    case ADD_AS.YOUTUBE:
    case ADD_AS.HN_COMMENTS:
      return ok(line, { kind: as, query: line });
    case ADD_AS.PRODUCT_HUNT:
      return ok(line, { kind: as, topic: PRODUCT_HUNT_URL.exec(line)?.[1] ?? line });
    default:
      return autoLine(line);
  }
}

/** A line read on its own: a subreddit, a Product Hunt topic, a Hacker News
 * list, a YouTube search page, or any other web address as an RSS feed. A bare
 * word could be a subreddit or a search, so it is left for the person. */
function autoLine(line: string): ParsedLine {
  const subreddit = subredditOf(line);
  if (subreddit) return ok(line, { kind: ADD_AS.SUBREDDIT, subreddit });
  const topic = PRODUCT_HUNT_URL.exec(line)?.[1];
  if (topic) return ok(line, { kind: ADD_AS.PRODUCT_HUNT, topic });
  const hn = HN_URL.exec(line)?.[1]?.toLowerCase();
  if (hn) return ok(line, { kind: "hn_feed", feed: HN_FEED[hn] });
  const search = youtubeSearchOf(line);
  if (search) return ok(line, { kind: ADD_AS.YOUTUBE, query: search });
  if (URL_LIKE.test(line)) return ok(line, { kind: ADD_AS.RSS, url: line });
  return bad(line, AMBIGUOUS);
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

const OUTLINE = /<outline\b[^>]*>/gi;
const ATTRIBUTE = /([A-Za-z_:][-\w:.]*)\s*=\s*("([^"]*)"|'([^']*)')/g;

/** The RSS feeds in an OPML file (what feed readers export): each outline
 * with an `xmlUrl`, named by its `title` (or `text`). */
export function parseOpml(xml: string): NewSource[] {
  const sources: NewSource[] = [];
  for (const [tag] of xml.matchAll(OUTLINE)) {
    const attributes: Record<string, string> = {};
    for (const [, name = "", , double, single] of tag.matchAll(ATTRIBUTE)) attributes[name.toLowerCase()] = decodeEntities(double ?? single ?? "");
    const url = attributes.xmlurl?.trim();
    if (!url) continue;
    const name = (attributes.title || attributes.text || "").trim();
    sources.push({ spec: { kind: ADD_AS.RSS, url, ...(name ? { name } : {}) } });
  }
  return sources;
}

const ENTITIES: Record<string, string> = { amp: "&", lt: "<", gt: ">", quot: '"', apos: "'" };

function decodeEntities(value: string): string {
  return value.replace(/&(#x[0-9a-f]+|#\d+|[a-z]+);/gi, (whole, entity: string) => {
    if (entity[0] === "#") {
      const code = entity[1]?.toLowerCase() === "x" ? parseInt(entity.slice(2), 16) : parseInt(entity.slice(1), 10);
      return Number.isFinite(code) ? String.fromCodePoint(code) : whole;
    }
    return ENTITIES[entity.toLowerCase()] ?? whole;
  });
}

/** Shared tags typed as `key=value`, comma-separated: the tags, or the first
 * part that isn't a pair. */
export function parseTags(text: string): { tags: Record<string, string> } | { problem: string } {
  const tags: Record<string, string> = {};
  for (const part of text.split(",").map((piece) => piece.trim()).filter(Boolean)) {
    const at = part.indexOf("=");
    const key = part.slice(0, at).trim();
    const value = part.slice(at + 1).trim();
    if (at < 1 || !key || !value) return { problem: `"${part}" isn't a tag: write it as key=value.` };
    tags[key] = value;
  }
  return { tags };
}
