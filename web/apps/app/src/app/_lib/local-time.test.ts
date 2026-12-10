import { describe, expect, it } from "vitest";

import { atClock, isMidnight, localInput, startOfDay, startOfWeek } from "./local-time";

// A Wednesday afternoon, local.
const NOW = new Date(2026, 11, 9, 15, 30);

describe("local time math", () => {
  it("finds a day's and a week's start", () => {
    expect(startOfDay(0, NOW)).toEqual(new Date(2026, 11, 9));
    expect(startOfDay(1, NOW)).toEqual(new Date(2026, 11, 8));
    expect(startOfDay(-1, NOW)).toEqual(new Date(2026, 11, 10)); // tomorrow's start: the end of today
    expect(startOfWeek(NOW, 1)).toEqual(new Date(2026, 11, 7)); // Monday
    expect(startOfWeek(NOW, 0)).toEqual(new Date(2026, 11, 6)); // Sunday
  });

  it("sets a day's time of day, midnight when none", () => {
    expect(atClock(NOW, "09:05")).toEqual(new Date(2026, 11, 9, 9, 5));
    expect(atClock(NOW, "")).toEqual(new Date(2026, 11, 9));
    expect(isMidnight(atClock(NOW, ""))).toBe(true);
    expect(localInput(new Date(2026, 0, 2, 3, 4))).toBe("2026-01-02T03:04");
  });
});
