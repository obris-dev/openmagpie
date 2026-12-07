// What a line of a kind's box (or "Add a source") turns into before the
// server checks it.
import { describe, expect, it } from "vitest";

import { ADD_AS, entriesOfText, parseLine, withoutEntry, type AddAs } from "./parse-sources";
import { SECTION, fixFor } from "./source-sections";

const spec = (line: string, as: AddAs) => {
  const read = parseLine(line, as);
  return "source" in read ? read.source.spec : { problem: read.problem };
};

describe("parseLine, worked out from the line", () => {
  it("reads each kind of link on its own, and leaves a plain word unrecognized", () => {
    expect(
      [
        "r/selfhosted",
        "https://www.reddit.com/r/opensource/",
        "https://www.producthunt.com/topics/developer-tools",
        "https://news.ycombinator.com/show",
        "https://www.youtube.com/results?search_query=home+lab",
        "https://blog.example.com/feed.xml",
      ].map((line) => spec(line, ADD_AS.AUTO)),
    ).toEqual([
      { kind: "reddit_subreddit", subreddit: "selfhosted" },
      { kind: "reddit_subreddit", subreddit: "opensource" },
      { kind: "producthunt_launches", topic: "developer-tools" },
      { kind: "hn_feed", feed: "show" },
      { kind: "youtube_search", query: "home lab" },
      { kind: "rss", url: "https://blog.example.com/feed.xml" },
    ]);
    expect(spec("selfhosted", ADD_AS.AUTO)).toHaveProperty("problem");
  });
});

describe("parseLine, as one kind", () => {
  it("reads a subreddit however it's written, and refuses what can't be one", () => {
    expect(spec("selfhosted", ADD_AS.SUBREDDIT)).toEqual(spec("r/selfhosted", ADD_AS.SUBREDDIT));
    expect(spec("not a name!", ADD_AS.SUBREDDIT)).toEqual({ problem: "Invalid name" });
  });

  it("wants a web address for RSS", () => {
    expect(spec("feed.xml", ADD_AS.RSS)).toEqual({ problem: "Invalid address" });
  });

  it("keeps a search whole", () => {
    expect(spec("self hosted, home lab", ADD_AS.YOUTUBE)).toEqual({ kind: "youtube_search", query: "self hosted, home lab" });
  });
});

describe("parseLine, normalized like the server's specs", () => {
  // The server lowercases these, so the same source has one key on both sides.
  it("lowercases subreddit names and Product Hunt topics", () => {
    expect(parseLine("r/SelfHosted", ADD_AS.AUTO)).toMatchObject({ source: { spec: { subreddit: "selfhosted" } } });
    expect(parseLine("SelfHosted", ADD_AS.SUBREDDIT)).toMatchObject({ source: { spec: { subreddit: "selfhosted" } } });
    expect(parseLine("Developer-Tools", ADD_AS.PRODUCT_HUNT)).toMatchObject({ source: { spec: { topic: "developer-tools" } } });
    expect(parseLine("https://www.producthunt.com/topics/Developer-Tools", ADD_AS.AUTO)).toMatchObject({
      source: { spec: { topic: "developer-tools" } },
    });
  });
});

describe("entriesOfText", () => {
  it("keeps each entry's line, splits a comma list of subreddits, and skips comments where asked", () => {
    expect(entriesOfText("# mine\nselfhosted\n\npython, django", ADD_AS.SUBREDDIT, true)).toEqual([
      { lineNo: 1, value: "selfhosted" },
      { lineNo: 3, value: "python" },
      { lineNo: 3, value: "django" },
    ]);
  });

  it("keeps a line starting with # in a search box (a hashtag search is real)", () => {
    expect(entriesOfText("#homelab", ADD_AS.X, false)).toEqual([{ lineNo: 0, value: "#homelab" }]);
  });
});

describe("withoutEntry", () => {
  it("drops a whole line, or one name from a list", () => {
    expect(withoutEntry("r/a\nr/b\nr/c", 1, "r/b", ADD_AS.SUBREDDIT)).toBe("r/a\nr/c");
    expect(withoutEntry("foo, bar, baz", 0, "bar", ADD_AS.SUBREDDIT)).toBe("foo, baz");
    expect(withoutEntry("r/a\nr/a", 1, "r/a", ADD_AS.SUBREDDIT)).toBe("r/a");
  });
});

describe("fixFor", () => {
  it("adds https:// to a bare address in RSS, and nothing else", () => {
    expect(fixFor(SECTION.RSS, "example.org/feed")).toBe("https://example.org/feed");
    expect(fixFor(SECTION.RSS, "home server")).toBeNull();
    expect(fixFor(SECTION.REDDIT, "example.org/feed")).toBeNull();
  });
});
