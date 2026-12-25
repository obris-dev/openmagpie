import { describe, expect, it } from "vitest";

import { INTERVAL_UNIT } from "@/app/_lib/interval";
import {
  FIRST_POLL,
  FIRST_POLL_NOW,
  firstPollMaxHours,
  firstPollOf,
  firstPollProblem,
  firstPollStart,
  firstPollSummary,
  type FirstPollUnit,
} from "./first-poll";

const NOW = Date.parse("2026-12-24T12:00:00Z");
const earlier = (amount: string, unit: FirstPollUnit = INTERVAL_UNIT.HOURS) => ({
  from: FIRST_POLL.EARLIER,
  ago: { amount, unit },
});

describe("where a new source's first poll starts", () => {
  it("sends nothing for now, and the time that long before the save otherwise", () => {
    expect(firstPollStart(FIRST_POLL_NOW, NOW)).toBeNull();
    expect(firstPollStart(earlier("2"), NOW)).toBe("2026-12-24T10:00:00.000Z");
    expect(firstPollStart(earlier("90", INTERVAL_UNIT.MINUTES), NOW)).toBe("2026-12-24T10:30:00.000Z");
  });

  it("goes back up to a day, an hour less on a 1-day feed that has polled", () => {
    expect(firstPollMaxHours({ polled: false, retentionDays: 1 })).toBe(24);
    expect(firstPollMaxHours({ polled: true, retentionDays: 7 })).toBe(24);
    expect(firstPollMaxHours({ polled: true, retentionDays: 1 })).toBe(23);
    expect(firstPollProblem(earlier("24"), 24)).toBe("");
    expect(firstPollProblem(earlier("25"), 24)).toBe("Choose up to 24 hours.");
    expect(firstPollProblem(earlier("24"), 23)).toBe("Up to 23 hours back: this feed keeps items for 1 day.");
  });

  it("needs at least a minute", () => {
    for (const amount of ["", "0", "-1", "abc", "0.5"]) {
      expect(firstPollProblem(earlier(amount, INTERVAL_UNIT.MINUTES), 24)).toBe("Enter at least 1 minute.");
    }
    expect(firstPollProblem(FIRST_POLL_NOW, 24)).toBe("");
  });

  it("checks and sends nothing on a paused feed", () => {
    const paused = firstPollOf(earlier(""), { paused: true, maxHours: 24 });
    expect([paused.problem, paused.summary, paused.start()]).toEqual(["", null, null]);
    const running = firstPollOf(earlier(""), { paused: false, maxHours: 24 });
    expect(running.problem).toBe("Enter at least 1 minute.");
  });

  it("names a choice off now for the Advanced heading", () => {
    expect(firstPollSummary(FIRST_POLL_NOW, 24)).toBeNull();
    expect(firstPollSummary(earlier("2"), 24)).toBe("First poll from 2 hours ago");
    expect(firstPollSummary(earlier("1", INTERVAL_UNIT.MINUTES), 24)).toBe("First poll from 1 minute ago");
    expect(firstPollSummary(earlier("30"), 24)).toBeNull();
  });
});
