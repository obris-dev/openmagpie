import type { ActivityListResponse } from "@magpie/schema";
import { STATUS_TONE } from "@magpie/ui";
import { describe, expect, it } from "vitest";

import {
  ACTIVITY_LISTS,
  FIRST_LIST,
  LIST_ROWS,
  activityRowsOf,
  emptyListTitle,
  isActivityList,
  rowStatus,
} from "./activity-rows";

function run(id: string, extra: Record<string, unknown> = {}) {
  return {
    id,
    kind: "webhook",
    watch_id: "w1",
    action_id: "s1",
    feed_item_id: "i1",
    state: "succeeded",
    attempts: 1,
    result: null,
    error: "",
    created_at: "2026-12-20T10:00:00Z",
    completed_at: "2026-12-20T10:01:00Z",
    ...extra,
  };
}

const PAGE = {
  items: [
    { outcome: "delivered", run: run("r1") },
    { outcome: "waiting", run: run("r2", { watch_id: "w2", action_id: "removed", feed_item_id: "gone", completed_at: null }) },
  ],
  next_cursor: "c1",
  watches: {
    w1: { id: "w1", name: "Hiring", is_active: true },
    w2: { id: "w2", name: "Paused one", is_active: false },
  },
  actions: { s1: { id: "s1", kind: "webhook", rank: 1, resource_name: null } },
  feed_items: { i1: { id: "i1", feed_id: "f1", title: "A post", url: "https://example.com/p" } },
  feeds: { f1: { id: "f1", name: "Jobs" } },
} as unknown as ActivityListResponse;

describe("activityRowsOf", () => {
  it("joins each run to its post, feed, watch and step, keeping the cursor", () => {
    const { items, next_cursor } = activityRowsOf(PAGE);
    expect(next_cursor).toBe("c1");
    expect(items[0]).toMatchObject({ outcome: "delivered", feedName: "Jobs", watch: { name: "Hiring" }, step: { rank: 1 } });
    expect(items[0]?.post?.title).toBe("A post");
    // A pruned post and a step not in the table are absent, not errors.
    expect(items[1]).toMatchObject({ post: undefined, feedName: undefined, step: undefined });
  });
});

describe("rowStatus", () => {
  it("says each outcome as a word and a tone", () => {
    const [delivered] = activityRowsOf(PAGE).items;
    expect(rowStatus(delivered!)).toEqual({ label: "Delivered", tone: STATUS_TONE.POSITIVE });
    expect(rowStatus({ ...delivered!, outcome: "failed" })).toEqual({ label: "Failed", tone: STATUS_TONE.DANGER });
    expect(rowStatus({ ...delivered!, outcome: "passed" }).label).toBe("Passed");
    expect(rowStatus({ ...delivered!, outcome: "skipped" })).toEqual({ label: "Skipped", tone: STATUS_TONE.NEUTRAL });
  });

  it("reads a waiting run of a paused watch as Paused, of a live one as Waiting", () => {
    const [live, held] = activityRowsOf(PAGE).items;
    expect(rowStatus(held!).label).toBe("Paused");
    expect(rowStatus({ ...live!, outcome: "waiting" }).label).toBe("Waiting");
  });
});

describe("the lists", () => {
  it("are the summary's figures, in tab order, opening on Delivered", () => {
    expect(ACTIVITY_LISTS).toEqual(["entered", "filtered_out", "delivered", "failed", "waiting"]);
    expect(FIRST_LIST).toBe("delivered");
    expect(isActivityList("filtered_out")).toBe(true);
    expect(isActivityList("passed")).toBe(false);
    expect(isActivityList("toString")).toBe(false);
  });

  it("say an empty list's range, except waiting, which is the queue now", () => {
    expect(emptyListTitle("filtered_out", "in the last 7 days")).toBe("No runs filtered out in the last 7 days");
    expect(emptyListTitle("waiting", "in the last 7 days")).toBe("No runs waiting");
    expect(emptyListTitle("entered", "in the last 7 days")).toBe("No posts entered in the last 7 days");
  });

  it("count posts on Entered, timed by when each came in, and runs on the rest", () => {
    const [delivered] = activityRowsOf(PAGE).items;
    expect(LIST_ROWS.entered.noun.many).toBe("posts");
    expect(LIST_ROWS.entered.time(delivered!.run)).toMatchObject({ label: "Entered", iso: "2026-12-20T10:00:00Z" });
    for (const list of ACTIVITY_LISTS.filter((l) => l !== "entered")) {
      expect(LIST_ROWS[list].noun.many).toBe("runs");
      expect(LIST_ROWS[list].time(delivered!.run)).toMatchObject({ label: "Processed", iso: "2026-12-20T10:01:00Z" });
    }
  });
});
