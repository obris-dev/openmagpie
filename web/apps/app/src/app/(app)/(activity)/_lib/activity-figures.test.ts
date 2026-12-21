import { describe, expect, it } from "vitest";

import { filteredShare, figureChange } from "./activity-figures";

describe("figureChange", () => {
  it("says the change as a percent, up or down", () => {
    expect(figureChange(118, 100)).toBe("▲ 18%");
    expect(figureChange(49, 50)).toBe("▼ 2%");
    expect(figureChange(100, 100)).toBe("0%");
  });

  it("says nothing with nothing before to compare against", () => {
    expect(figureChange(6, 0)).toBeNull();
    expect(figureChange(6, undefined)).toBeNull();
  });
});

describe("filteredShare", () => {
  it("is the share of the judged its filters held back", () => {
    expect(filteredShare({ judged: 25, filtered_out: 8, delivered: 6, failed: 0, waiting: 0 })).toBe(32);
    expect(filteredShare({ judged: 0, filtered_out: 0, delivered: 2, failed: 0, waiting: 0 })).toBeNull();
  });
});
