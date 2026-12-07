// The kinds of source a feed takes, as the add panel groups them: one section
// per kind, each reading its own lines as that kind. Hacker News is one
// section for two spec kinds (its lists, and comment searches).

import { ADD_AS, SOURCE_KIND, SUBREDDIT_NAME, parseLine, type AddAs, type SourceKind } from "./parse-sources";

export const SECTION = {
  REDDIT: "reddit",
  RSS: "rss",
  HN: "hn",
  YOUTUBE: "youtube",
  PRODUCT_HUNT: "producthunt",
  X: "x",
} as const;
export type Section = (typeof SECTION)[keyof typeof SECTION];

/** Where on Hacker News a feed collects from: one of its story lists (the
 * `hn_feed` spec's `feed`: new / show / ask) or its comments (`hn_comment`).
 * Each takes the same words to match; a story list without words collects
 * every post, comments need words (unfiltered, they're the whole site's
 * firehose). */
export const HN_LISTS = { NEW: "new", SHOW: "show", ASK: "ask", COMMENTS: "comments" } as const;
export type HnList = (typeof HN_LISTS)[keyof typeof HN_LISTS];
export const HN_LIST_LABEL: Record<HnList, string> = {
  [HN_LISTS.NEW]: "New stories",
  [HN_LISTS.SHOW]: "Show HN",
  [HN_LISTS.ASK]: "Ask HN",
  [HN_LISTS.COMMENTS]: "Comments",
};
export const HN_LIST_DESCRIPTION: Record<HnList, string> = {
  [HN_LISTS.NEW]: "Every new post",
  [HN_LISTS.SHOW]: "Projects people are showing off",
  [HN_LISTS.ASK]: "Questions to the community",
  [HN_LISTS.COMMENTS]: "Comments that mention your words",
};
/** A kind typed or pasted into a box, one per line: how its lines read. */
export type SectionBox = {
  /** What to type, above the box. */
  hint: string;
  /** How a line reads. */
  as: AddAs;
  /** Whether a line starting with `#` is a comment: only for kinds where no
   * value can start with one. */
  comments: boolean;
};

export type SectionInfo = {
  label: string;
  /** What the kind covers, in the "Add a source" list (else its hint). */
  about?: string;
  /** Its box; a kind without one (Hacker News) has rows of its own. */
  box?: SectionBox;
  /** Example input and what it becomes, shown faint while the section is
   * empty (a box's examples are also its placeholder lines). */
  examples: { line?: string; becomes: string }[];
  /** The spec kinds the section adds: what the server's kind status is
   * looked up by. */
  specKinds: SourceKind[];
};

export const SECTIONS: Record<Section, SectionInfo> = {
  [SECTION.REDDIT]: {
    label: "Reddit",
    box: {
      hint: "Subreddit names or reddit.com/r/ links, one per line or comma-separated",
      as: ADD_AS.SUBREDDIT,
      comments: true,
    },
    examples: [
      { line: "selfhosted", becomes: "r/selfhosted" },
      { line: "r/homelab", becomes: "r/homelab" },
      { line: "https://www.reddit.com/r/docker", becomes: "r/docker" },
    ],
    specKinds: [SOURCE_KIND.REDDIT],
  },
  [SECTION.RSS]: {
    label: "RSS",
    box: { hint: "Feed addresses, one per line", as: ADD_AS.RSS, comments: true },
    examples: [{ line: "https://example.com/feed.xml", becomes: "example.com/feed.xml" }],
    specKinds: [SOURCE_KIND.RSS],
  },
  [SECTION.HN]: {
    label: "Hacker News",
    about: "New, Show and Ask HN lists, and words to watch for in comments",
    examples: [{ becomes: "Show HN" }, { becomes: "New stories: self-hosted" }, { becomes: "Comments: home lab" }],
    specKinds: [SOURCE_KIND.HN_FEED, SOURCE_KIND.HN_COMMENT],
  },
  [SECTION.YOUTUBE]: {
    label: "YouTube search",
    box: { hint: "Words to search for, one search per line", as: ADD_AS.YOUTUBE, comments: false },
    examples: [{ line: "home server tour", becomes: 'Videos matching "home server tour"' }],
    specKinds: [SOURCE_KIND.YOUTUBE],
  },
  [SECTION.PRODUCT_HUNT]: {
    label: "Product Hunt",
    box: { hint: "Topic names or producthunt.com/topics/ links, one per line", as: ADD_AS.PRODUCT_HUNT, comments: true },
    examples: [
      { line: "developer-tools", becomes: "Launches in developer-tools" },
      { line: "https://www.producthunt.com/topics/productivity", becomes: "Launches in productivity" },
    ],
    specKinds: [SOURCE_KIND.PRODUCT_HUNT],
  },
  [SECTION.X]: {
    label: "X search",
    box: { hint: "Words to search for on X, one search per line", as: ADD_AS.X, comments: false },
    examples: [{ line: "self-hosted", becomes: 'Posts matching "self-hosted"' }],
    specKinds: [SOURCE_KIND.X],
  },
};
export const SECTION_ORDER = Object.values(SECTION);

/** One place on Hacker News with its words, as the source it adds, or why it
 * can't be one yet (comments without words). */
export function hnSource(list: HnList, query: string): { spec: { kind: string } & Record<string, string> } | string {
  const words = query.trim();
  if (list === HN_LISTS.COMMENTS) {
    return words ? { spec: { kind: SOURCE_KIND.HN_COMMENT, query: words } } : "Add words to search for";
  }
  return { spec: words ? { kind: SOURCE_KIND.HN_FEED, feed: list, query: words } : { kind: SOURCE_KIND.HN_FEED, feed: list } };
}

/** How a Hacker News source reads in the results: "Show HN", "Comments:
 * self-hosted". */
export function hnLabel(list: HnList, query: string): string {
  const words = query.trim();
  return words ? `${HN_LIST_LABEL[list]}: ${words}` : HN_LIST_LABEL[list];
}

/** What typed text could be added as, best guess first: a link or `r/name`
 * reads as one thing; a plain word could be a subreddit or a search. Each
 * suggestion is a section and the line to add there (or an HN list). */
export type Suggestion =
  | { section: Section; line: string; label: string }
  | { section: typeof SECTION.HN; list: HnList; label: string };

export function suggestionsFor(text: string): Suggestion[] {
  const line = text.trim();
  if (!line) return [];
  const read = parseLine(line, ADD_AS.AUTO);
  if ("source" in read) {
    const spec = read.source.spec as Record<string, string>;
    switch (spec.kind) {
      case SOURCE_KIND.REDDIT:
        return [{ section: SECTION.REDDIT, line: spec.subreddit ?? line, label: `r/${spec.subreddit}` }];
      case SOURCE_KIND.PRODUCT_HUNT:
        return [{ section: SECTION.PRODUCT_HUNT, line: spec.topic ?? line, label: `Launches in ${spec.topic}` }];
      case SOURCE_KIND.HN_FEED: {
        const list = spec.feed as HnList;
        return [{ section: SECTION.HN, list, label: HN_LIST_LABEL[list] }];
      }
      case SOURCE_KIND.YOUTUBE:
        return [{ section: SECTION.YOUTUBE, line: spec.query ?? line, label: `Videos matching "${spec.query}"` }];
      default:
        return [{ section: SECTION.RSS, line, label: withoutScheme(line) }];
    }
  }
  return [
    ...(SUBREDDIT_NAME.test(line) ? [{ section: SECTION.REDDIT, line, label: `r/${line}` }] : []),
    ...searchesFor(line),
  ];
}

function searchesFor(line: string): Suggestion[] {
  return [
    { section: SECTION.YOUTUBE, line, label: `Videos matching "${line}"` },
    { section: SECTION.HN, line, label: `Comments mentioning "${line}"` },
    { section: SECTION.X, line, label: `Posts matching "${line}"` },
  ];
}

const DOMAIN_LIKE = /^[\w-]+(\.[\w-]+)+(\/\S*)?$/;

/** The fix for a line its section couldn't read, when there is one: a web
 * address missing its https://. */
export function fixFor(section: Section, line: string): string | null {
  return section === SECTION.RSS && DOMAIN_LIKE.test(line) ? `https://${line}` : null;
}

export function withoutScheme(url: string): string {
  return url.replace(/^https?:\/\/(www\.)?/i, "");
}
