import { describe, expect, it } from "vitest";

import type { ActivityWatchFigures } from "@magpie/schema";

import { filteredShare, sharesCount, sortShares } from "./activity-figures";

describe("filteredShare", () => {
  it("is the share of the posts that entered that were filtered out", () => {
    expect(filteredShare({ entered: 25, filtered_out: 8, delivered: 6, failed: 0, waiting: 0 })).toBe(32);
    expect(filteredShare({ entered: 0, filtered_out: 0, delivered: 2, failed: 0, waiting: 0 })).toBeNull();
  });
});

describe("sortShares", () => {
  const watch = (name: string, entered: number, delivered: number): ActivityWatchFigures => ({
    id: name,
    name,
    is_active: true,
    figures: { entered, filtered_out: 0, delivered, failed: 0, waiting: 0 },
  });
  const watches = [watch("Launches", 84, 2), watch("Hiring", 498, 12), watch("Self-hosted", 702, 12)];

  it("puts most of the picked figure first, then most entered", () => {
    expect(sortShares(watches, "delivered").map((w) => w.name)).toEqual(["Self-hosted", "Hiring", "Launches"]);
    expect(sortShares(watches, "entered").map((w) => w.name)).toEqual(["Self-hosted", "Hiring", "Launches"]);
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
