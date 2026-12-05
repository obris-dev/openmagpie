// What a paste or an OPML file turns into before the server checks it.
import { describe, expect, it } from "vitest";

import { ADD_AS, AMBIGUOUS, parseLines, parseOpml, parseTags } from "./parse-sources";

const specs = (text: string, as = ADD_AS.AUTO as Parameters<typeof parseLines>[1]) =>
  parseLines(text, as).map((parsed) => ("source" in parsed ? parsed.source.spec : { problem: parsed.problem }));

describe("parseLines, auto", () => {
  it("reads each kind of line on its own", () => {
    expect(
      specs(
        [
          "r/selfhosted",
          "https://www.reddit.com/r/opensource/",
          "https://www.producthunt.com/topics/developer-tools",
          "https://news.ycombinator.com/show",
          "https://www.youtube.com/results?search_query=home+lab",
          "https://blog.example.com/feed.xml",
          "selfhosted",
        ].join("\n"),
      ),
    ).toEqual([
      { kind: "reddit_subreddit", subreddit: "selfhosted" },
      { kind: "reddit_subreddit", subreddit: "opensource" },
      { kind: "producthunt_launches", topic: "developer-tools" },
      { kind: "hn_feed", feed: "show" },
      { kind: "youtube_search", query: "home lab" },
      { kind: "rss", url: "https://blog.example.com/feed.xml" },
      { problem: AMBIGUOUS },
    ]);
  });

  it("skips blank lines and comments, and splits a comma list of subreddits", () => {
    expect(specs("\n# my list\nr/python, r/django\n\n")).toEqual([
      { kind: "reddit_subreddit", subreddit: "python" },
      { kind: "reddit_subreddit", subreddit: "django" },
    ]);
  });
});

describe("parseLines, one kind", () => {
  it("takes bare names as subreddits and refuses what can't be one", () => {
    expect(specs("python\nr/django, flask\nnot a name!", ADD_AS.SUBREDDIT)).toEqual([
      { kind: "reddit_subreddit", subreddit: "python" },
      { kind: "reddit_subreddit", subreddit: "django" },
      { kind: "reddit_subreddit", subreddit: "flask" },
      { problem: "Not a subreddit name." },
    ]);
  });

  it("keeps a search phrase whole", () => {
    expect(specs("self hosted, home lab", ADD_AS.YOUTUBE)).toEqual([{ kind: "youtube_search", query: "self hosted, home lab" }]);
  });

  it("wants a web address for RSS", () => {
    expect(specs("https://a.test/rss\nfeed.xml", ADD_AS.RSS)).toEqual([
      { kind: "rss", url: "https://a.test/rss" },
      { problem: "Not a web address (starts with https://)." },
    ]);
  });
});

describe("parseOpml", () => {
  it("reads every outline with a feed URL, named by its title", () => {
    const opml = `<?xml version="1.0"?>
      <opml version="2.0"><body>
        <outline text="Tech">
          <outline type="rss" text="Ars" title="Ars Technica" xmlUrl="https://feeds.arstechnica.com/arstechnica/index"/>
          <outline type='rss' text='Q &amp; A' xmlUrl='https://qa.test/feed?a=1&amp;b=2'/>
        </outline>
      </body></opml>`;

    expect(parseOpml(opml)).toEqual([
      { spec: { kind: "rss", url: "https://feeds.arstechnica.com/arstechnica/index", name: "Ars Technica" } },
      { spec: { kind: "rss", url: "https://qa.test/feed?a=1&b=2", name: "Q & A" } },
    ]);
  });
});

describe("parseTags", () => {
  it("reads key=value pairs and names the first bad part", () => {
    expect(parseTags("team=growth, region = eu")).toEqual({ tags: { team: "growth", region: "eu" } });
    expect(parseTags("team=growth, oops")).toEqual({ problem: '"oops" isn\'t a tag: write it as key=value.' });
    expect(parseTags("")).toEqual({ tags: {} });
  });
});
