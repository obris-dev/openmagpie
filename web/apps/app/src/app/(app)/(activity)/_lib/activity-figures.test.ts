import { describe, expect, it } from "vitest";

import type { ActivitySeries, ActivityWatchFigures } from "@magpie/schema";

import { SHARES_CAP, chartLabel, chartPoints, shareRows, sharesCount, sortShares } from "./activity-figures";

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

describe("shareRows", () => {
  const watch = (n: number, delivered: number): ActivityWatchFigures => ({
    id: `w${n}`,
    name: n % 2 ? `Hiring ${n}` : `Launches ${n}`,
    is_active: true,
    figures: { entered: 0, filtered_out: 0, delivered, failed: 0, waiting: 0 },
  });
  const many = Array.from({ length: 60 }, (_, n) => watch(n, 60 - n));

  it("lists at most the cap, most of the picked figure first, and how many more matched", () => {
    const { shown, unshown } = shareRows(many, "delivered", undefined, "");
    expect(shown).toHaveLength(SHARES_CAP);
    expect(shown[0]?.id).toBe("w0");
    expect(unshown).toBe(60 - SHARES_CAP);
  });

  it("keeps the watch the page is narrowed to on top, even ranked past the cap", () => {
    const { shown } = shareRows(many, "delivered", "w59", "");
    expect(shown[0]?.id).toBe("w59");
    expect(shown).toHaveLength(SHARES_CAP);
  });

  it("narrows to the search, the picked watch only when it matches", () => {
    const { shown, unshown } = shareRows(many, "delivered", "w0", "hiring");
    expect(shown.every((w) => w.name.startsWith("Hiring"))).toBe(true);
    expect(shown.some((w) => w.id === "w0")).toBe(false);
    expect(unshown).toBe(0);
  });
});

describe("the chart", () => {
  const series = (bucket: "hour" | "day"): ActivitySeries => ({
    tz: "America/New_York",
    bucket,
    points: [{ start: "2026-12-07T05:00:00Z", entered: 17, filtered_out: 3, delivered: 2, failed: 0 }],
  });

  it("says its figure per the series' bucket", () => {
    expect(chartLabel("entered", series("day"))).toBe("Entered per day");
    expect(chartLabel("delivered", series("hour"))).toBe("Delivered per hour");
  });

  it("draws each point's count of the figure, in the reader's day or hour, with its words", () => {
    expect(chartPoints(series("day"), "entered", "America/New_York")).toEqual([
      { key: "2026-12-07T05:00:00Z", value: 17, tick: "Dec 7", words: "Dec 7: 17 entered" },
    ]);
    const [hour] = chartPoints(series("hour"), "filtered_out", "America/New_York");
    expect(hour).toMatchObject({ value: 3, tick: "12:00 AM", words: "Dec 7, 12:00 AM: 3 filtered out" });
  });

  it("labels a series in another zone than the reader's (the UTC fallback) in its own zone", () => {
    const utc: ActivitySeries = {
      tz: "UTC",
      bucket: "day",
      points: [{ start: "2026-12-07T00:00:00Z", entered: 4, filtered_out: 0, delivered: 0, failed: 0 }],
    };
    // Read in Los Angeles this midnight is Dec 6; the bar is UTC's Dec 7.
    expect(chartPoints(utc, "entered", "America/Los_Angeles")).toMatchObject([{ tick: "Dec 7", words: "Dec 7: 4 entered" }]);
    const [hour] = chartPoints({ ...utc, bucket: "hour" }, "entered", "America/Los_Angeles");
    expect(hour).toMatchObject({ tick: "12:00 AM UTC" });
  });
});

