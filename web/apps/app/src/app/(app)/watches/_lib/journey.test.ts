import { describe, expect, it } from "vitest";

import type { WatchRunJourneyStep } from "@magpie/schema";

import { journeyRows } from "./journey";
import { bindChain, type RunWire, type StepWire } from "./steps";

const step = (id: string, kind: string, config: Record<string, unknown>): StepWire => ({
  id,
  kind,
  rank: 0,
  config,
  created_at: null,
  summary: { detail: "" },
  resource_name: null,
});

const CHAIN = bindChain([
  step("filter", "semantic_filter", { instructions: "x", threshold: 0.8 }),
  step("log", "log", { prefix: "[x]", delivery: "instant" }),
  step("hook", "webhook", { url: "https://hooks.example.com/***", method: "POST", delivery: "instant" }),
], { watchPaused: false });

const run = (id: string, stepId: string, state: string, finished = true) =>
  ({
    id,
    action_id: stepId,
    watch_id: "w",
    feed_item_id: "p",
    kind: "plugin",
    state,
    result: null,
    error: "",
    created_at: "2026-12-08T10:00:00Z",
    scheduled_at: null,
    started_at: null,
    completed_at: finished ? "2026-12-08T10:01:00Z" : null,
  }) as unknown as RunWire;

const view = (rows: ReturnType<typeof journeyRows>) =>
  rows.map((row) => [row.link.number, row.link.bound.step.id, row.run?.id ?? null, row.current, row.upstreamWaiting]);

describe("journeyRows", () => {
  it("walks the page's chain, marks the run being read, and says a step after a waiting one is not reached yet", () => {
    const journey: WatchRunJourneyStep[] = [
      { id: "filter", run: run("r1", "filter", "succeeded") },
      { id: "log", run: run("r2", "log", "pending", false) },
      { id: "hook", run: null },
    ];
    expect(view(journeyRows(CHAIN, journey, "r2"))).toEqual([
      [1, "filter", "r1", false, false],
      [2, "log", "r2", true, false],
      [3, "hook", null, false, true], // an earlier step still holds the post: "Not yet"
    ]);
  });

  it("counts a retrying failure upstream as still holding the post", () => {
    const journey: WatchRunJourneyStep[] = [{ id: "filter", run: run("r1", "filter", "failed", false) }];
    expect(journeyRows(CHAIN, journey, "r1").map((row) => row.upstreamWaiting)).toEqual([false, true, true]);
  });

  it("says nothing upstream holds the post once a step stopped it", () => {
    const journey: WatchRunJourneyStep[] = [{ id: "filter", run: run("r1", "filter", "gated") }];
    expect(journeyRows(CHAIN, journey, "r1").map((row) => row.upstreamWaiting)).toEqual([false, false, false]);
  });

  it("takes order and numbers from the page's chain: an unknown step is left out, a missing one has no run", () => {
    const journey: WatchRunJourneyStep[] = [
      { id: "hook", run: run("r3", "hook", "succeeded") }, // the server's order differs
      { id: "gone", run: run("r9", "gone", "succeeded") }, // a step the page doesn't know
      { id: "filter", run: run("r1", "filter", "succeeded") },
    ];
    expect(view(journeyRows(CHAIN, journey, "r1"))).toEqual([
      [1, "filter", "r1", true, false],
      [2, "log", null, false, false],
      [3, "hook", "r3", false, false],
    ]);
  });
});
