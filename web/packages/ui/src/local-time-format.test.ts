// formatRelative: the compact "how long ago" every list row shows.
import { describe, expect, it } from "vitest";

import { formatRelative } from "./local-time-format";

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
