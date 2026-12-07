import { describe, expect, it } from "vitest";

import { POLL_UNIT, pollIntervalOf, pollIntervalProblem, secondsOf } from "./poll-interval";

describe("pollIntervalOf", () => {
  it("shows seconds in the largest whole unit", () => {
    expect(pollIntervalOf(300)).toEqual({ amount: "5", unit: POLL_UNIT.MINUTES });
    expect(pollIntervalOf(7_200)).toEqual({ amount: "2", unit: POLL_UNIT.HOURS });
    expect(pollIntervalOf(86_400)).toEqual({ amount: "1", unit: POLL_UNIT.DAYS });
    expect(pollIntervalOf(90)).toEqual({ amount: "1.5", unit: POLL_UNIT.MINUTES });
  });
});

describe("secondsOf", () => {
  it("multiplies by the unit and refuses what isn't a positive number", () => {
    expect(secondsOf({ amount: "45", unit: POLL_UNIT.MINUTES })).toBe(2_700);
    expect(secondsOf({ amount: "1.5", unit: POLL_UNIT.HOURS })).toBe(5_400);
    expect(secondsOf({ amount: "", unit: POLL_UNIT.MINUTES })).toBeNull();
    expect(secondsOf({ amount: "0", unit: POLL_UNIT.MINUTES })).toBeNull();
    expect(secondsOf({ amount: "abc", unit: POLL_UNIT.HOURS })).toBeNull();
  });
});

describe("pollIntervalProblem", () => {
  it("keeps the interval between a minute and 30 days", () => {
    expect(pollIntervalProblem({ amount: "1", unit: POLL_UNIT.MINUTES })).toBe("");
    expect(pollIntervalProblem({ amount: "30", unit: POLL_UNIT.DAYS })).toBe("");
    expect(pollIntervalProblem({ amount: "0.5", unit: POLL_UNIT.MINUTES })).not.toBe("");
    expect(pollIntervalProblem({ amount: "31", unit: POLL_UNIT.DAYS })).not.toBe("");
  });
});
