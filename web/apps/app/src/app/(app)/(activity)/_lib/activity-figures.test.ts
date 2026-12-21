import { describe, expect, it } from "vitest";

import type { ActivityWatchFigures } from "@magpie/schema";

import { filteredShare, figureChange, sharesCount, sortShares } from "./activity-figures";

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

describe("sortShares", () => {
  const watch = (name: string, judged: number, delivered: number): ActivityWatchFigures => ({
    id: name,
    name,
    is_active: true,
    figures: { judged, filtered_out: 0, delivered, failed: 0, waiting: 0 },
  });
  const watches = [watch("Launches", 84, 2), watch("Hiring", 498, 12), watch("Self-hosted", 702, 12)];

  it("puts most of the picked figure first, then most judged", () => {
    expect(sortShares(watches, "delivered").map((w) => w.name)).toEqual(["Self-hosted", "Hiring", "Launches"]);
    expect(sortShares(watches, "judged").map((w) => w.name)).toEqual(["Self-hosted", "Hiring", "Launches"]);
    expect(sortShares([watch("B", 5, 1), watch("A", 5, 1)], "delivered").map((w) => w.name)).toEqual(["A", "B"]);
  });
});

describe("sharesCount", () => {
  it("counts every watch, or what a search or the cap leaves of them", () => {
    expect(sharesCount(12, 12)).toBe("12 watches");
    expect(sharesCount(3, 12)).toBe("3 of 12 watches");
    expect(sharesCount(50, 312)).toBe("50 of 312 watches");
    expect(sharesCount(1, 1)).toBe("1 watch");
  });
});
