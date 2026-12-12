import { describe, expect, it } from "vitest";
import { WatchChangeInputSchema } from "@magpie/schema";

import { WATCH_MAX_FEEDS, refusalLine, withFeed, withoutFeed } from "./watch-feeds";

describe("a watch's feed set", () => {
  it("adds a feed once and removes it", () => {
    expect(withFeed(["a"], "b")).toEqual(["a", "b"]);
    expect(withFeed(["a", "b"], "b")).toEqual(["a", "b"]);
    expect(withoutFeed(["a", "b"], "a")).toEqual(["b"]);
  });

  it("caps at the contract's limit", () => {
    const ids = (n: number) => Array.from({ length: n }, (_, i) => `f${i}`);
    expect(WatchChangeInputSchema.safeParse({ feed_ids: ids(WATCH_MAX_FEEDS) }).success).toBe(true);
    expect(WatchChangeInputSchema.safeParse({ feed_ids: ids(WATCH_MAX_FEEDS + 1) }).success).toBe(false);
  });
});

describe("a refused feed change", () => {
  it("says the server's words under its field, in any shape it sends them", () => {
    expect(refusalLine({ feed_ids: { "0": ["no such feed in this account"] } }, "x")).toBe("no such feed in this account");
    expect(refusalLine({ feed_ids: ["no such feed in this account: 01M"] }, "x")).toBe("no such feed in this account: 01M");
    expect(refusalLine({ detail: "someone else is changing it" }, "fallback")).toBe("fallback");
    expect(refusalLine(null, "fallback")).toBe("fallback");
  });
});
