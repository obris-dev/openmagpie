import { describe, expect, it } from "vitest";
import { FAILURE, RESULT, type ApiResult } from "@magpie/api-utils";

import { moveFailure, movesOf, rankForGap, refusedSteps, reordered } from ".";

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

  it("says the server's words, or a rank past the end under rank", () => {
    expect(moveFailure(refused({ message: "Step 3 (webhook) takes ..." }))).toBe("Step 3 (webhook) takes ...");
    expect(moveFailure(refused({ body: { rank: ["this watch's steps go up to rank 2"] } }))).toBe(
      "this watch's steps go up to rank 2",
    );
  });
});
