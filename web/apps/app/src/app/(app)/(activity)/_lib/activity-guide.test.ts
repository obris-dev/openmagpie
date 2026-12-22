import type { ActivitySetup } from "@magpie/schema";
import { describe, expect, it } from "vitest";

import { doneCount, guideDone, guidePicture, guideSteps, type GuideWatches } from "./activity-guide";

const NOTHING: ActivitySetup = {
  feed: false,
  watch: false,
  step: false,
  live_watch: false,
  filter_step: false,
  delivery_step: false,
  activity: false,
};
const NONE: GuideWatches = { items: [], more: false };
// While the guide shows, no watch has run; until Start is done, none is live.
const ONE_PAUSED: GuideWatches = { items: [{ id: "w1", name: "One" }], more: false };
const TWO: GuideWatches = {
  items: [
    { id: "w1", name: "One" },
    { id: "w2", name: "Two" },
  ],
  more: false,
};
const link = (label: string, href: string) => ({ kind: "link", label, href });

const states = (setup: ActivitySetup, watches = NONE) => guideSteps(setup, watches).map((step) => step.state);
const action = (setup: ActivitySetup, watches = NONE) => guideSteps(setup, watches).find((step) => step.action)?.action;

describe("guideSteps", () => {
  it("starts at the feed, with only the current step's button", () => {
    expect(states(NOTHING)).toEqual(["current", "later", "later"]);
    expect(guideSteps(NOTHING, NONE).map((step) => step.action?.label ?? null)).toEqual(["New feed", null, null]);
    expect(action(NOTHING)).toEqual(link("New feed", "/feeds?new=1"));
  });

  it("asks for a watch, then for a step on the one there is", () => {
    const fed = { ...NOTHING, feed: true };
    expect(states(fed)).toEqual(["done", "current", "later"]);
    expect(action(fed)).toEqual(link("New watch", "/watches?new=1"));
    // A watch with no steps never runs: the step isn't done until it has one.
    // Any watch's first step does it: the one there is, else a pick of them
    // (the button links straight to the watch when there's one).
    const addStep = (watches: GuideWatches) => ({
      kind: "add_step",
      label: "Add a step",
      add: "step",
      addable: watches.items.map(({ id, name }) => ({ id, name })),
    });
    expect(action({ ...fed, watch: true }, ONE_PAUSED)).toEqual(addStep(ONE_PAUSED));
    expect(action({ ...fed, watch: true }, TWO)).toEqual(addStep(TWO));
    // Watches that couldn't be read: the list.
    expect(action({ ...fed, watch: true }, NONE)).toEqual(link("Add a step", "/watches"));
  });

  it("sends Start to the paused watch's page, or to Watches when it can't tell which", () => {
    const built = { ...NOTHING, feed: true, watch: true, step: true };
    expect(states(built, ONE_PAUSED)).toEqual(["done", "done", "current"]);
    expect(action(built, ONE_PAUSED)).toEqual(link("Open watch", "/watches/w1?start=1"));
    // Two paused watches: either could be the one.
    expect(action(built, TWO)).toEqual(link("Open watches", "/watches"));
    expect(action(built, { ...ONE_PAUSED, more: true })).toEqual(link("Open watches", "/watches"));
  });

  it("follows what's done, in any order, and is done when all three are", () => {
    // Started before it had a step: the step is still the one to do.
    expect(states({ ...NOTHING, feed: true, watch: true, live_watch: true })).toEqual(["done", "current", "done"]);
    const all = guideSteps({ ...NOTHING, feed: true, watch: true, step: true, live_watch: true }, ONE_PAUSED);
    expect(all.map((step) => step.state)).toEqual(["done", "done", "done"]);
    expect(all.every((step) => step.action === null)).toBe(true);
    expect(guideDone(all)).toBe(true);
    expect(guideDone(guideSteps(NOTHING, NONE))).toBe(false);
  });

  it("names each step, and pictures the current one, or the first posts once all are done", () => {
    const steps = guideSteps({ ...NOTHING, feed: true }, NONE);
    expect(steps.map((step) => step.title)).toEqual(["Add a feed", "Build a watch", "Start it"]);
    expect(doneCount(steps)).toBe(1);
    expect(guidePicture(guideSteps(NOTHING, NONE))).toBe("feed");
    expect(guidePicture(steps)).toBe("watch");
    expect(guidePicture(guideSteps({ ...NOTHING, feed: true, watch: true, step: true }, ONE_PAUSED))).toBe("start");
    expect(guidePicture(guideSteps({ ...NOTHING, feed: true, watch: true, step: true, live_watch: true }, ONE_PAUSED))).toBe(
      "waiting",
    );
  });
});
