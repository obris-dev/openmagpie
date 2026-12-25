// The feed drawer's batch model: loading a feed's sources, editing them as
// text and rows, and what saving sends. The cases here are the ways an edit
// could lose a stored source, its tags or its polling position.
import { describe, expect, it } from "vitest";
import type { SourceWire } from "@magpie/schema";

import {
  GROUP,
  canSave,
  changesOf,
  groupOf,
  loadBatch,
  reconcile,
  rowsOf,
  sourcesOf,
  specKey,
  type Entry,
} from "./source-batch";
import { HN_LISTS, SECTION } from "./source-sections";

let nextId = 0;
function stored(spec: Record<string, unknown>, meta: Record<string, string> = {}): SourceWire {
  nextId += 1;
  return {
    id: `s${nextId}`,
    spec,
    display: String(spec.subreddit ?? spec.url ?? spec.query ?? spec.feed ?? ""),
    meta,
    field_map: { title: "headline" },
  } as unknown as SourceWire;
}

const NO_VERDICTS = new Map();

/** Load a feed, then type into a section's box, one text after another
 * (each a keystroke's worth: a cut, then a paste, is two): the texts given,
 * or (none given) the box as loaded, which is what any keystroke re-reads. */
function edit(sources: SourceWire[], section: (typeof SECTION)[keyof typeof SECTION], ...texts: string[]) {
  return editFrom(null, sources, section, ...texts);
}

/** `edit`, with `start` sent as the new sources' first poll. */
function editFrom(
  start: string | null,
  sources: SourceWire[],
  section: (typeof SECTION)[keyof typeof SECTION],
  ...texts: string[]
) {
  const loaded = loadBatch(sources);
  let entries = loaded.entries;
  for (const typed of texts.length ? texts : [loaded.texts[section] ?? ""]) {
    entries = [...entries.filter((entry) => entry.section !== section), ...reconcile(section, typed, entries)];
  }
  const sections = loaded.sections.includes(section) ? loaded.sections : [...loaded.sections, section];
  const rows = rowsOf(sections, entries, NO_VERDICTS, loaded.originals);
  return { loaded, rows, sent: sourcesOf(rows, loaded.others, start), changes: changesOf(rows, loaded.originals) };
}

const AS_STORED = (source: SourceWire) => ({ spec: source.spec, meta: source.meta, field_map: source.field_map });

describe("an unchanged edit", () => {
  it("sends every source back exactly as stored", () => {
    const sources = [
      stored({ kind: "reddit_subreddit", subreddit: "selfhosted" }, { team: "growth" }),
      stored({ kind: "rss", url: "https://example.com/feed.xml", name: "Example" }),
      stored({ kind: "hn_feed", feed: "show", query: "rust", match: "any" }),
      stored({ kind: "hn_comment", query: "home lab", match: "all" }),
      stored({ kind: "twitter_search", query: "#homelab", mode: "top", count: 50, lang: "" }),
      stored({ kind: "some_plugin", thing: 1 }),
    ];
    // Re-read every box as loaded: each gives back exactly its sources.
    for (const section of [SECTION.REDDIT, SECTION.RSS, SECTION.X]) {
      expect(edit(sources, section).changes).toEqual({ added: 0, removed: 0 });
    }
    const { sent, changes, rows } = edit(sources, SECTION.X);
    expect(changes).toEqual({ added: 0, removed: 0 });
    expect(canSave(rows)).toBe(true);
    expect(sent).toHaveLength(sources.length);
    for (const source of sources) {
      expect(sent).toContainEqual({ spec: source.spec, meta: source.meta, field_map: source.field_map });
    }
  });

  it("keeps two sources that differ only in a setting the drawer doesn't show", () => {
    const sources = [
      stored({ kind: "hn_feed", feed: "new", query: "rust", match: "all" }),
      stored({ kind: "hn_feed", feed: "new", query: "rust", match: "any" }),
      stored({ kind: "rss", url: "https://example.com/feed", name: "One" }),
      stored({ kind: "rss", url: "https://example.com/feed", name: "Two" }),
    ];
    const { sent, changes, rows } = edit(sources, SECTION.RSS);
    expect(rows.every((row) => groupOf(row) === GROUP.READY)).toBe(true);
    expect(changes.removed).toBe(0);
    expect(sent.map((source) => source.spec)).toEqual(expect.arrayContaining(sources.map((source) => source.spec)));
  });

  it("keeps a search that starts with #", () => {
    const hashtag = stored({ kind: "youtube_search", query: "#homelab", count: 20 });
    const { sent, changes } = edit([hashtag], SECTION.YOUTUBE);
    expect(changes.removed).toBe(0);
    expect(sent[0]?.spec).toEqual(hashtag.spec);
  });
});

describe("retyping a kept source", () => {
  it("is still the same source: its tags and field map go back with it", () => {
    const kept = stored({ kind: "reddit_subreddit", subreddit: "selfhosted" }, { team: "growth" });
    const { sent, changes } = edit([kept], SECTION.REDDIT, "r/selfhosted");
    expect(changes).toEqual({ added: 0, removed: 0 });
    expect(sent).toEqual([{ spec: kept.spec, meta: { team: "growth" }, field_map: { title: "headline" } }]);
  });

  it("in another letter case is still the same source (the server lowercases names)", () => {
    const kept = stored({ kind: "reddit_subreddit", subreddit: "selfhosted" }, { team: "growth" });
    const { sent, changes } = edit([kept], SECTION.REDDIT, "r/SelfHosted");
    expect(changes).toEqual({ added: 0, removed: 0 });
    expect(sent).toEqual([AS_STORED(kept)]);
  });

  it("moved by cut and paste is still the same source", () => {
    const kept = stored({ kind: "reddit_subreddit", subreddit: "selfhosted" }, { team: "growth" });
    const other = stored({ kind: "reddit_subreddit", subreddit: "homelab" });
    // Cut the first line (one change), paste it at the end (another).
    const { sent, changes } = edit([kept, other], SECTION.REDDIT, "homelab", "homelab\nselfhosted");
    expect(changes).toEqual({ added: 0, removed: 0 });
    expect(sent).toEqual(expect.arrayContaining([AS_STORED(kept), AS_STORED(other)]));
  });

  it("removed and typed back is still the same source", () => {
    const kept = stored({ kind: "reddit_subreddit", subreddit: "selfhosted" }, { team: "growth" });
    const { sent, changes } = edit([kept], SECTION.REDDIT, "", "selfhosted");
    expect(changes).toEqual({ added: 0, removed: 0 });
    expect(sent).toEqual([AS_STORED(kept)]);
  });

  it("to a different source removes the old one and adds the new", () => {
    const kept = stored({ kind: "reddit_subreddit", subreddit: "selfhosted" });
    const { changes } = edit([kept], SECTION.REDDIT, "homelab");
    expect(changes).toEqual({ added: 1, removed: 1 });
  });
});

describe("a new line that is a kept source", () => {
  it("is a repeat (the line as it was stays the kept one), and the kept one is what's sent", () => {
    const kept = stored({ kind: "reddit_subreddit", subreddit: "selfhosted" }, { team: "growth" });
    const { rows, sent } = edit([kept], SECTION.REDDIT, "r/selfhosted\nselfhosted");
    expect(rows.map(groupOf)).toEqual([GROUP.DUPLICATE, GROUP.READY]);
    expect(sent).toEqual([{ spec: kept.spec, meta: { team: "growth" }, field_map: { title: "headline" } }]);
  });

  it("placed above the kept one still doesn't replace its tags", () => {
    const kept = stored({ kind: "reddit_subreddit", subreddit: "selfhosted" }, { team: "growth" });
    const { sent } = edit([kept], SECTION.REDDIT, "python\nselfhosted");
    expect(sent[0]).toEqual({ spec: kept.spec, meta: { team: "growth" }, field_map: { title: "headline" } });
  });
});

describe("a Hacker News place unticked and ticked again", () => {
  it("is still the stored source, with its tags", () => {
    const kept = stored({ kind: "hn_feed", feed: "show", query: "" }, { team: "growth" });
    const loaded = loadBatch([kept]);
    // Unticking drops the entry; ticking adds a fresh one with no words.
    const ticked: Entry[] = [{ id: 999, section: SECTION.HN, list: HN_LISTS.SHOW, value: "", lineNo: -1 }];
    const rows = rowsOf([SECTION.HN], ticked, NO_VERDICTS, loaded.originals);
    expect(changesOf(rows, loaded.originals)).toEqual({ added: 0, removed: 0 });
    expect(sourcesOf(rows, [])).toEqual([AS_STORED(kept)]);
  });
});

describe("two spellings of one new source", () => {
  it("are one source and a repeat, found without the server", () => {
    const entries = reconcile(SECTION.REDDIT, "Python\npython", []);
    const rows = rowsOf([SECTION.REDDIT], entries, NO_VERDICTS);
    expect(rows.map(groupOf)).toEqual([GROUP.READY, GROUP.DUPLICATE]);
    expect(rows[0]?.source?.spec).toEqual({ kind: "reddit_subreddit", subreddit: "python" });
  });
});

describe("reconcile", () => {
  it("keeps each entry's identity as lines move", () => {
    const before = reconcile(SECTION.REDDIT, "a\nb", []);
    const after = reconcile(SECTION.REDDIT, "new\na\nb", before);
    expect(after.map((entry: Entry) => entry.id).slice(1)).toEqual(before.map((entry) => entry.id));
  });
});

describe("new sources", () => {
  it("wait for the server's answer before the batch can be saved", () => {
    const entries = reconcile(SECTION.REDDIT, "python", []);
    expect(canSave(rowsOf([SECTION.REDDIT], entries, NO_VERDICTS))).toBe(false);
    const spec = { kind: "reddit_subreddit", subreddit: "python" };
    const answered = new Map([[specKey(spec), { index: 0, status: "new" as const, display: "r/python", error: "" }]]);
    expect(canSave(rowsOf([SECTION.REDDIT], entries, answered))).toBe(true);
  });

  it("include Hacker News comments only with words", () => {
    const entries: Entry[] = [{ id: 1, section: SECTION.HN, list: HN_LISTS.COMMENTS, value: " ", lineNo: -1 }];
    expect(rowsOf([SECTION.HN], entries, NO_VERDICTS).map(groupOf)).toEqual([GROUP.NEEDS_YOU]);
  });
});

describe("where new sources collect from", () => {
  it("goes on the new sources only, never on a kept one", () => {
    const kept = stored({ kind: "reddit_subreddit", subreddit: "selfhosted" });
    const start = "2026-12-24T00:00:00.000Z";
    const { sent } = editFrom(start, [kept], SECTION.REDDIT, "selfhosted\npython");
    expect(sent).toEqual([
      AS_STORED(kept),
      expect.objectContaining({ spec: expect.objectContaining({ subreddit: "python" }), last_event_at: start }),
    ]);
    const { sent: fromNow } = edit([kept], SECTION.REDDIT, "selfhosted\npython");
    expect(fromNow.some((source) => "last_event_at" in source)).toBe(false);
  });
});
