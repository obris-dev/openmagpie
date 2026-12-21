import { describe, expect, it } from "vitest";

import { inputsPlace } from "./use-step-inputs";

describe("a step's fields read", () => {
  it("is the saved step's own, or names where a new one goes (none when last)", () => {
    expect(inputsPlace({ stepId: "s1", rank: 2 })).toEqual({ stepId: "s1", rank: null });
    expect(inputsPlace({ insertAt: 1 })).toEqual({ stepId: null, rank: 1 });
    expect(inputsPlace({ insertAt: 0 })).toEqual({ stepId: null, rank: 0 }); // the top: 0, never "last"
    expect(inputsPlace({ insertAt: 3, atEnd: true })).toEqual({ stepId: null, rank: null });
  });
});
