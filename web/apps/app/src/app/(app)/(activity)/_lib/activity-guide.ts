import { ADD_ASK, webRoutes, type AddAsk } from "@magpie/api-utils";
import type { ActivitySetup } from "@magpie/schema";

import type { AddableWatch } from "../_components/add-step-button";

/** The guide's steps, in order. */
export const GUIDE_STEP = { FEED: "feed", WATCH: "watch", START: "start" } as const;
export type GuideStepKey = (typeof GUIDE_STEP)[keyof typeof GUIDE_STEP];

/** Where a step stands: done, the one to do now (the first not done), or later. */
export const GUIDE_STATE = { DONE: "done", CURRENT: "current", LATER: "later" } as const;
export type GuideState = (typeof GUIDE_STATE)[keyof typeof GUIDE_STATE];

/** How a step's button acts: a link, or adding a step to one of the
 * account's watches (to the one there is, else picked from a menu). */
export const GUIDE_ACTION = { LINK: "link", ADD_STEP: "add_step" } as const;

export type GuideAction =
  | { kind: typeof GUIDE_ACTION.LINK; label: string; href: string }
  | { kind: typeof GUIDE_ACTION.ADD_STEP; label: string; add: AddAsk; addable: readonly AddableWatch[] };

const link = (label: string, href: string): GuideAction => ({ kind: GUIDE_ACTION.LINK, label, href });

/** One step of the guide: its name, what it gets you, where it stands, and
 * (the current one only) its button. */
export type GuideStep = {
  key: GuideStepKey;
  title: string;
  line: string;
  state: GuideState;
  action: GuideAction | null;
};

/** The account's watches as the guide knows them: the first page, and
 * whether there are more. */
export type GuideWatches = { items: readonly AddableWatch[]; more: boolean };

/** Activity's first-run guide (DESIGN.md, "Activity"), until the account's
 * first activity: add a feed, build a watch (it counts once it has a step:
 * a watch with none never runs), start it. Each line says what the step gets
 * you. A step's button goes where it's done: a list with its New drawer open,
 * or the watch (Add a step: the one there is, else a pick of them; Start: the
 * one there is, else the list). */
export function guideSteps(setup: ActivitySetup, watches: GuideWatches): GuideStep[] {
  // The one watch Start would be for. Start is the step to do only while no
  // watch is live, so every watch is paused then: the only one there is.
  const startable = watches.items.length === 1 && !watches.more ? watches.items[0] : undefined;
  const steps: { key: GuideStepKey; title: string; line: string; done: boolean; action: GuideAction }[] = [
    {
      key: GUIDE_STEP.FEED,
      title: "Add a feed",
      line: "Collect posts from the communities you follow.",
      done: setup.feed,
      action: link("New feed", webRoutes.feedsNew),
    },
    {
      key: GUIDE_STEP.WATCH,
      title: "Build a watch",
      line: "Find the posts worth your time and send them where you work.",
      done: setup.step,
      // A watch, none with a step yet: its page with the Add a step menu open
      // (any watch's first step does it, so with several, a pick of them).
      // Watches when they couldn't be read.
      action: !setup.watch
        ? link("New watch", webRoutes.watchesNew)
        : watches.items.length > 0
          ? {
              kind: GUIDE_ACTION.ADD_STEP,
              label: "Add a step",
              add: ADD_ASK.STEP,
              addable: watches.items.map(({ id, name }) => ({ id, name })),
            }
          : link("Add a step", webRoutes.watches),
    },
    {
      key: GUIDE_STEP.START,
      title: "Start it",
      line: "Start catching posts as they're published.",
      done: setup.live_watch,
      // Start is on the watch's own page, marked as its main action there.
      action: startable ? link("Open watch", webRoutes.watchStart(startable.id)) : link("Open watches", webRoutes.watches),
    },
  ];
  const current = steps.findIndex((step) => !step.done);
  return steps.map((step, index) => ({
    key: step.key,
    title: step.title,
    line: step.line,
    state: step.done ? GUIDE_STATE.DONE : index === current ? GUIDE_STATE.CURRENT : GUIDE_STATE.LATER,
    action: index === current ? step.action : null,
  }));
}

/** Whether every step is done (the guide then waits for the first posts). */
export function guideDone(steps: readonly GuideStep[]): boolean {
  return steps.every((step) => step.state === GUIDE_STATE.DONE);
}

/** How many steps are done. */
export function doneCount(steps: readonly GuideStep[]): number {
  return steps.filter((step) => step.state === GUIDE_STATE.DONE).length;
}

/** The guide's picture: what the current step makes, or, all done, the
 * first posts on their way. */
export const GUIDE_PICTURE = { ...GUIDE_STEP, WAITING: "waiting" } as const;
export type GuidePicture = (typeof GUIDE_PICTURE)[keyof typeof GUIDE_PICTURE];

export function guidePicture(steps: readonly GuideStep[]): GuidePicture {
  return steps.find((step) => step.state === GUIDE_STATE.CURRENT)?.key ?? GUIDE_PICTURE.WAITING;
}
