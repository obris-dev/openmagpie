import type { ActivityListResponse } from "@magpie/schema";
import { STATUS_TONE } from "@magpie/ui";
import { describe, expect, it } from "vitest";

import {
  ACTIVITY_LISTS,
  FIRST_LIST,
  LISTS,
  activityRowsOf,
  emptyListTitle,
  stageLabel,
  isActivityList,
  missingStep,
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
    { status: "delivered", run: run("r1") },
    { status: "waiting", run: run("r2", { watch_id: "w2", action_id: "removed", feed_item_id: "gone", completed_at: null }) },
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
    expect(items[0]).toMatchObject({ status: "delivered", feedName: "Jobs", watch: { name: "Hiring" }, step: { rank: 1 } });
    expect(items[0]?.post?.title).toBe("A post");
    // A pruned post and a step not in the table are absent, not errors.
    expect(items[1]).toMatchObject({ post: undefined, feedName: undefined, step: undefined });
  });
});

describe("rowStatus", () => {
  it("says each status as a word and a tone", () => {
    const [delivered] = activityRowsOf(PAGE).items;
    expect(rowStatus(delivered!)).toEqual({ label: "Delivered", tone: STATUS_TONE.POSITIVE });
    expect(rowStatus({ ...delivered!, status: "failed" })).toEqual({ label: "Failed", tone: STATUS_TONE.DANGER });
    expect(rowStatus({ ...delivered!, status: "passed" }).label).toBe("Passed");
    expect(rowStatus({ ...delivered!, status: "skipped" })).toEqual({ label: "Skipped", tone: STATUS_TONE.NEUTRAL });
  });

  it("reads a waiting run of a paused watch as Paused, of a live one as Waiting", () => {
    const [live, held] = activityRowsOf(PAGE).items;
    expect(rowStatus(held!).label).toBe("Paused");
    expect(rowStatus({ ...live!, status: "waiting" }).label).toBe("Waiting");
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
  });

  it("says a paused watch's Waiting as Paused, its cell, heading and empty line", () => {
    expect(stageLabel("waiting", { watchPaused: true })).toBe("Paused");
    expect(stageLabel("waiting")).toBe("Waiting");
    expect(stageLabel("failed", { watchPaused: true })).toBe("Failed");
    expect(emptyListTitle("waiting", "in the last 7 days", { watchPaused: true })).toBe("No runs paused");
    expect(emptyListTitle("entered", "in the last 7 days")).toBe("No posts entered in the last 7 days");
  });

  it("count posts on Entered, timed by when each came in, and runs on the rest", () => {
    const [delivered] = activityRowsOf(PAGE).items;
    expect(LISTS.entered.noun.many).toBe("posts");
    expect(LISTS.entered.time(delivered!.run)).toMatchObject({ label: "Entered", iso: "2026-12-20T10:00:00Z" });
    for (const list of ACTIVITY_LISTS.filter((l) => l !== "entered")) {
      expect(LISTS[list].noun.many).toBe("runs");
      expect(LISTS[list].time(delivered!.run)).toMatchObject({ label: "Processed", iso: "2026-12-20T10:01:00Z" });
    }
  });
});

describe("missingStep", () => {
  const setup = {
    feed: true,
    watch: true,
    step: true,
    live_watch: true,
    filter_step: true,
    delivery_step: true,
    activity: true,
  };

  it("says an empty Delivered or Filtered out is missing the kind of step no watch has", () => {
    expect(missingStep("delivered", { ...setup, delivery_step: false })).toEqual({
      title: "No watch delivers anywhere yet",
      label: "Add a delivery",
      role: "delivery",
    });
    expect(missingStep("filtered_out", { ...setup, filter_step: false })).toEqual({
      title: "No watch has a filter yet",
      label: "Add a filter",
      role: "filter",
    });
  });

  it("leaves every other list, and a setup it couldn't read, to the plain fact", () => {
    expect(missingStep("delivered", setup)).toBeNull();
    expect(missingStep("filtered_out", setup)).toBeNull();
    // Posts enter with or without a filter.
    expect(missingStep("entered", { ...setup, filter_step: false, delivery_step: false })).toBeNull();
    expect(missingStep("failed", { ...setup, delivery_step: false })).toBeNull();
    expect(missingStep("delivered", null)).toBeNull();
  });
});
