import { describe, expect, it } from "vitest";

import { feedSearchLine } from "./add-feed-menu";

describe("the Add a feed menu's line", () => {
  const ok = { status: "ok" as const, query: "", found: 3, left: 0, more: false };

  it("says only what's true", () => {
    expect(feedSearchLine({ status: "loading" })).toBe("Searching…");
    expect(feedSearchLine({ status: "error" })).toBe("Couldn't load your feeds");
    expect(feedSearchLine({ ...ok, found: 0 })).toBe("No feeds yet");
    expect(feedSearchLine({ ...ok, query: "zzz", found: 0 })).toBe("No feeds match");
    expect(feedSearchLine(ok)).toBe("Every feed is already here");
    // This page is all on the watch, but more exist: typing finds them.
    expect(feedSearchLine({ ...ok, more: true })).toBe("Type to find more feeds");
  });

  it("shows no line when there are feeds to pick", () => {
    expect(feedSearchLine({ ...ok, left: 2 })).toBeNull();
    expect(feedSearchLine({ ...ok, left: 2, more: true })).toBeNull();
  });
});
