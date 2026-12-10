// formatRelative: the compact "how long ago" every list row shows.
import { describe, expect, it } from "vitest";

import { TIME_FORMAT, formatMoment, formatRelative } from "./local-time-format";

const NOW = Date.parse("2026-12-05T12:00:00Z");
const ago = (ms: number) => new Date(NOW - ms).toISOString();
const MIN = 60_000;

describe("formatRelative", () => {
  it.each([
    [10_000, "just now"],
    [-10_000, "just now"],
    [3 * MIN, "3m ago"],
    [59 * MIN, "59m ago"],
    [60 * MIN, "1h ago"],
    [5 * 60 * MIN, "5h ago"],
    [24 * 60 * MIN, "1d ago"],
    [29 * 24 * 60 * MIN, "29d ago"],
    [-4 * MIN, "in 4m"],
    [-3 * 60 * MIN, "in 3h"],
  ])("%i ms before now reads %j", (ms, expected) => {
    expect(formatRelative(ago(ms), NOW)).toBe(expected);
  });

  it("falls back to the day past a month", () => {
    expect(formatRelative("2026-10-01T12:00:00Z", NOW)).toMatch(/^Oct \d+$/);
  });

  it("reads a non-time as empty", () => {
    expect(formatRelative("not a time", NOW)).toBe("");
  });
});

describe("formatMoment", () => {
  it("gives a MOMENT its year only when it isn't this one, in the zone it's shown in", () => {
    const newYearsEve = "2025-12-31T23:30:00Z"; // already 2026 in Berlin
    const now = new Date("2026-06-01T12:00:00Z");
    expect(formatMoment(newYearsEve, TIME_FORMAT.MOMENT, "UTC", now)).toBe("Dec 31, 2025, 11:30 PM UTC");
    expect(formatMoment(newYearsEve, TIME_FORMAT.MOMENT, "Europe/Berlin", now)).toBe("Jan 1, 12:30 AM GMT+1");
  });

  it("reads a date with its year, and a time of day alone", () => {
    expect(formatMoment("2025-12-28T15:00:00Z", TIME_FORMAT.DATE, "UTC")).toBe("Dec 28, 2025");
    expect(formatMoment("2025-12-28T15:05:00Z", TIME_FORMAT.CLOCK, "UTC")).toBe("3:05 PM UTC");
  });
});

