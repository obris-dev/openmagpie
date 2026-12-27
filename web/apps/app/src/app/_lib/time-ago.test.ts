import { describe, expect, it } from "vitest";

import { INTERVAL_UNIT } from "./interval";
import { agoMinutes, agoProblem } from "./time-ago";

const hours = (amount: string) => ({ amount, unit: INTERVAL_UNIT.HOURS });
const minutes = (amount: string) => ({ amount, unit: INTERVAL_UNIT.MINUTES });

describe("a short time ago", () => {
  it("goes back from a minute up to the limit", () => {
    expect(agoProblem(hours("24"), 24)).toBe("");
    expect(agoProblem(minutes("1"), 24)).toBe("");
    expect(agoProblem(hours("25"), 24)).toBe("Choose up to 24 hours.");
    expect(agoProblem(minutes("1441"), 24)).toBe("Choose up to 24 hours.");
    expect(agoProblem(hours("24"), 23, "Up to 23 hours back.")).toBe("Up to 23 hours back.");
  });

  it("needs at least a minute", () => {
    for (const amount of ["", "0", "-1", "abc", "0.5"]) {
      expect(agoProblem(minutes(amount), 24)).toBe("Enter at least 1 minute.");
    }
  });

  it("is a whole number of minutes", () => {
    expect(agoMinutes(hours("2"))).toBe(120);
    expect(agoMinutes(hours("1.5"))).toBe(90);
    expect(agoMinutes(minutes("1.4"))).toBe(1);
  });
});
