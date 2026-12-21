import { describe, expect, it } from "vitest";
import { FAILURE, RESULT, type ApiResult } from "@magpie/api-utils";

import { moveFailure, moveRefusal, movesOf, rankForGap, refusedSteps, reordered, shownSteps, withoutFailed } from ".";

const STEPS = [{ id: "a" }, { id: "b" }, { id: "c" }, { id: "d" }];

function refused(fields: Partial<Extract<ApiResult<unknown>, { status: "error" }>>) {
  return { status: RESULT.ERROR, reason: FAILURE.REFUSED, message: "said", httpStatus: 400, ...fields } as const;
}

describe("moving a step", () => {
  it("offers up and down a place, but no up for the first step or down for the last", () => {
    expect([0, 1, 2, 3].map((index) => movesOf(index, 4))).toEqual([
      { up: false, down: true },
      { up: true, down: true },
      { up: true, down: true },
      { up: true, down: false },
    ]);
    expect(movesOf(0, 1)).toEqual({ up: false, down: false });
  });

  it("asks for the place a drop into a gap leaves it in, and nothing for its own two gaps", () => {
    // Gap 0 is above the first step, gap 4 below the last.
    const asked = (from: number) => [0, 1, 2, 3, 4].map((gap) => rankForGap(from, gap));
    expect(asked(0)).toEqual([null, null, 1, 2, 3]);
    expect(asked(1)).toEqual([0, null, null, 2, 3]);
    expect(asked(3)).toEqual([0, 1, 2, null, null]);
    // Each rank asked for is where the step ends up.
    for (let from = 0; from < 4; from++) {
      for (let gap = 0; gap <= 4; gap++) {
        const rank = rankForGap(from, gap);
        if (rank === null) continue;
        const before = STEPS.slice(0, gap).filter((step) => step !== STEPS[from]).length;
        expect(reordered(STEPS, STEPS[from]!.id, rank).indexOf(STEPS[from]!)).toBe(before);
      }
    }
  });

  it("shows the new order while it saves, the steps between shifted by one", () => {
    expect(reordered(STEPS, "d", 1).map((step) => step.id)).toEqual(["a", "d", "b", "c"]);
    expect(reordered(STEPS, "a", 3).map((step) => step.id)).toEqual(["b", "c", "d", "a"]);
    expect(() => reordered(STEPS, "x", 0)).toThrow();
  });

  it("names the steps a refused order is about, and none for another failure", () => {
    const body = {
      error: "step_out_of_order",
      detail: "Step 3 (webhook) takes 'company' from Step 1 (extract), which has to run before it",
      steps: [{ id: "a", rank: 0, kind: "extract" }],
    };
    expect(refusedSteps(refused({ code: "step_out_of_order", body }))).toEqual(["a"]);
    expect(refusedSteps(refused({ httpStatus: 409, body: { detail: "someone else is changing this watch's steps" } }))).toEqual([]);
    expect(refusedSteps({ status: RESULT.OK, data: null })).toEqual([]);
  });

  it("shows the moves not yet in a read over it, in turn, each counted from the order before it", () => {
    const ids = (steps: { id: string }[]) => steps.map((step) => step.id);
    const pending = (key: number, id: string, rank: number, saved = false) => ({ key, id, rank, saved });
    // Two quick "Move step down" on b: the second counts from the first.
    expect(ids(shownSteps(STEPS, [pending(1, "b", 2), pending(2, "b", 3)]))).toEqual(["a", "c", "d", "b"]);
    // A step gone from the read is passed over; a rank past the end lands last.
    expect(ids(shownSteps(STEPS.slice(0, 3), [pending(1, "d", 0), pending(2, "a", 9)]))).toEqual(["b", "c", "a"]);
    // A move that didn't save goes back with the moves made over it, not the ones made after.
    const moves = [pending(1, "a", 1, true), pending(2, "b", 3), pending(3, "c", 0), pending(4, "d", 0)];
    expect(withoutFailed(moves, 2, 3).map((move) => move.key)).toEqual([1, 4]);
  });

  it("says why a refused move can't go there, numbering the steps as the list shows them", () => {
    const named = STEPS.map((step, index) => ({ id: step.id, name: `Step ${index + 1}: ${step.id.toUpperCase()}` }));
    const refusal = (ids: string[]) =>
      refused({
        message: "server words",
        body: { error: "step_out_of_order", detail: "server words", steps: ids.map((id) => ({ id, rank: 0, kind: "log" })) },
      });
    // C takes from B; moving C to the top would run it first.
    expect(moveRefusal(named, "c", 0, refusal(["b"]))).toBe(
      "Step 3: C takes values from Step 2: B, which has to run before it. To move it there, first change what it sends.",
    );
    // C and D take from A; moving A last would run it after them.
    expect(moveRefusal(named, "a", 3, refusal(["c", "d"]))).toBe(
      "Step 3: C and Step 4: D take values from Step 1: A, which has to run before them. To move it there, first change what they send.",
    );
    // A step the list doesn't have, or no steps named: the server's words.
    expect(moveRefusal(named, "a", 3, refusal(["x"]))).toBe("server words");
    expect(moveRefusal(named, "a", 3, refused({ message: "server words" }))).toBe("server words");
  });

  it("says the server's words, or a rank past the end under rank", () => {
    expect(moveFailure(refused({ message: "Step 3 (webhook) takes ..." }))).toBe("Step 3 (webhook) takes ...");
    expect(moveFailure(refused({ body: { rank: ["this watch's steps go up to rank 2"] } }))).toBe(
      "this watch's steps go up to rank 2",
    );
  });
});
