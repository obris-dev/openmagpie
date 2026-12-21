import { describe, expect, it } from "vitest";

import { WatchActionRunListResponseSchema } from "@magpie/schema";

import { entryTime, rowsOf, runTime, runTitle } from "./run-rows";

/** A page as the API sends it, parsed so the contract's defaults apply. */
function page(feedItems: Record<string, unknown>, feeds: Record<string, unknown> = {}, next_cursor: string | null = null) {
  const runs = ["i1", "i2", "i3"].map((item, n) => ({
    id: `r${n}`,
    watch_id: "w1",
    action_id: "s1",
    feed_item_id: item,
    kind: "log",
    state: "succeeded",
  }));
  return WatchActionRunListResponseSchema.parse({ items: runs, feed_items: feedItems, feeds, next_cursor });
}

describe("rowsOf", () => {
  it("joins each run to its post and the post's feed, keeping the cursor", () => {
    const rows = rowsOf(
      page(
        {
          i1: { title: "A post", feed_id: "f1" },
          i2: { title: "", feed_id: "gone" }, // its feed isn't in the page
        },
        { f1: { id: "f1", name: "Show HN" } },
        "r2",
      ),
    );
    expect(rows.next_cursor).toBe("r2");
    expect(rows.items.map((row) => [row.run.id, row.post?.title, row.feedName])).toEqual([
      ["r0", "A post", "Show HN"],
      ["r1", "", undefined],
      ["r2", undefined, undefined], // a pruned post
    ]);
  });

  it("reads a page with no side tables", () => {
    const rows = rowsOf(WatchActionRunListResponseSchema.parse({}));
    expect(rows).toEqual({ items: [], next_cursor: null });
  });
});

describe("runTitle", () => {
  it("tells a pruned post from one with no title", () => {
    const rows = rowsOf(page({ i1: { title: "  A post ", feed_id: "f1" }, i2: { title: "", feed_id: "f1" } })).items;
    expect(rows.map(runTitle)).toEqual([
      "A post",
      "Untitled post",
      "Post no longer stored",
    ]);
  });
});

describe("a run's time", () => {
  const run = (completed_at: string | null) =>
    WatchActionRunListResponseSchema.parse({
      items: [
        {
          id: "r0",
          watch_id: "w1",
          action_id: "s1",
          feed_item_id: "i1",
          kind: "log",
          state: completed_at ? "succeeded" : "pending",
          created_at: "2026-12-01T09:00:00Z",
          completed_at,
        },
      ],
    }).items?.[0] ?? expect.fail("the page has a run");

  it("is when it was processed once done, else when it was queued", () => {
    expect(runTime(run("2026-12-10T09:00:00Z"))).toEqual({ finished: true, label: "Processed", iso: "2026-12-10T09:00:00Z" });
    expect(runTime(run(null))).toEqual({ finished: false, label: "Queued", iso: "2026-12-01T09:00:00Z" });
  });

  it("is when its post came in, as a moment, on the Entered list", () => {
    const entered = { finished: true, label: "Entered", iso: "2026-12-01T09:00:00Z" };
    expect(entryTime(run("2026-12-10T09:00:00Z"))).toEqual(entered);
    expect(entryTime(run(null))).toEqual(entered);
  });
});
