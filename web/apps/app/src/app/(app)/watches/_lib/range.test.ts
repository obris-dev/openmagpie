import { describe, expect, it } from "vitest";

import { startOfDay } from "@/app/_lib/local-time";
import {
  AGO_UNIT,
  DRAFT,
  MAX_RANGE_DAYS,
  RANGE_PRESET,
  RANGE_PRESETS,
  agoOf,
  datesOf,
  describeRange,
  draftOf,
  pickedRange,
  presetOf,
  presetQuery,
  rangeKey,
  rangeOf,
  withRange,
} from "./range";

// A Wednesday afternoon, in the test's own time zone (the math is local).
const NOW = new Date(2026, 11, 9, 15, 30);
const at = (month: number, day: number, hours = 0, minutes = 0, year = 2026) =>
  new Date(year, month, day, hours, minutes);

describe("presets", () => {
  it("each reads as itself, and the last 7 days is the default", () => {
    for (const preset of RANGE_PRESETS) {
      expect(presetOf(presetQuery(preset, NOW), NOW), preset).toBe(preset);
    }
    expect(presetQuery(RANGE_PRESET.LAST_7_DAYS, NOW)).toEqual({});
    expect(describeRange({}, NOW)).toEqual({ label: "Last 7 days", phrase: "in the last 7 days", exact: null });
  });

  it("works out calendar days in the reader's zone", () => {
    expect(presetQuery(RANGE_PRESET.TODAY, NOW)).toEqual({ since: startOfDay(0, NOW).toISOString() });
    expect(presetQuery(RANGE_PRESET.YESTERDAY, NOW)).toEqual({
      since: at(11, 8).toISOString(),
      until: at(11, 9).toISOString(),
    });
    expect(describeRange(presetQuery(RANGE_PRESET.TODAY, NOW), NOW).phrase).toBe("today");
    // Tomorrow, today's start is just a date.
    const tomorrow = new Date(NOW.getTime() + 86_400_000);
    expect(describeRange(presetQuery(RANGE_PRESET.TODAY, NOW), tomorrow).label).toBe("Since Dec 9");
  });
});

describe("describeRange", () => {
  it("reads a Last N range in words", () => {
    expect(describeRange({ since: "36h" }, NOW)).toEqual({ label: "Last 36 hours", phrase: "in the last 36 hours", exact: null });
    expect(describeRange({ since: "1d" }, NOW).label).toBe("Last 1 day");
    expect(agoOf({ since: "90m" })).toEqual({ amount: 90, unit: AGO_UNIT.MINUTES });
  });

  it("reads whole days as dates, with no exact line", () => {
    const week = { since: at(11, 1).toISOString(), until: at(11, 8).toISOString() };
    expect(describeRange(week, NOW)).toEqual({ label: "Dec 1 to 7", phrase: "from Dec 1 to 7", exact: null });
    const one = { since: at(11, 3).toISOString(), until: at(11, 4).toISOString() };
    expect(describeRange(one, NOW)).toEqual({ label: "Dec 3", phrase: "on Dec 3", exact: null });
    const across = { since: at(10, 28).toISOString(), until: at(11, 8).toISOString() };
    expect(describeRange(across, NOW).label).toBe("Nov 28 to Dec 7");
    expect(describeRange({ since: at(11, 1).toISOString() }, NOW).label).toBe("Since Dec 1");
  });

  it("adds the exact times when the label leaves them out", () => {
    const timed = { since: at(11, 1, 10).toISOString(), until: at(11, 7, 18).toISOString() };
    expect(describeRange(timed, NOW)).toEqual({
      label: "Dec 1 to 7",
      phrase: "from Dec 1 to 7",
      exact: "Dec 1, 10:00 AM to Dec 7, 6:00 PM",
    });
    expect(describeRange({ since: at(11, 1, 9, 15).toISOString() }, NOW).exact).toBe("Since Dec 1, 9:15 AM");
    // A start time and no end time: the day runs to its midnight, still "Dec 7".
    const toMidnight = { since: at(11, 7, 9).toISOString(), until: at(11, 8).toISOString() };
    expect(describeRange(toMidnight, NOW)).toEqual({
      label: "Dec 7",
      phrase: "on Dec 7",
      exact: "Dec 7, 9:00 AM to Dec 8, 12:00 AM",
    });
    const hours = { since: at(11, 7, 9).toISOString(), until: at(11, 7, 17, 30).toISOString() };
    expect(describeRange(hours, NOW)).toEqual({ label: "Dec 7", phrase: "on Dec 7", exact: "Dec 7, 9:00 AM to 5:30 PM" });
  });

  it("names the year only when it isn't this one", () => {
    const last = { since: at(11, 28, 0, 0, 2025).toISOString(), until: at(0, 4).toISOString() };
    expect(describeRange(last, NOW).label).toBe("Dec 28, 2025 to Jan 3, 2026");
  });
});

describe("rangeOf / datesOf", () => {
  it("reads the URL's range, empty values as none", () => {
    expect(rangeOf(new URLSearchParams("since=7d&until=&outcome=gated"), NOW)).toEqual({ since: "7d" });
    const week = `since=${at(11, 1).toISOString()}&until=${at(11, 8).toISOString()}`;
    expect(rangeOf(new URLSearchParams(week), NOW)).toEqual({ since: at(11, 1).toISOString(), until: at(11, 8).toISOString() });
  });

  it("reads anything the picker couldn't have made as the default", () => {
    const read = (query: string) => rangeOf(new URLSearchParams(query), NOW);
    expect(read("since=forever")).toEqual({});
    expect(read("since=2w")).toEqual({}); // the server's grammar, not the picker's
    expect(read("since=today")).toEqual({}); // a UTC midnight, not the reader's
    expect(read("since=365d")).toEqual({ since: "365d" }); // the reach itself
    expect(read("since=366d")).toEqual({}); // past the reach
    expect(read("since=36h&until=12h")).toEqual({});
    expect(read(`until=${at(11, 1).toISOString()}`)).toEqual({}); // a lone end
    expect(read(`since=${at(11, 20).toISOString()}`)).toEqual({}); // the future
    expect(read(`since=${at(11, 8).toISOString()}&until=${at(11, 1).toISOString()}`)).toEqual({}); // backwards
    expect(read(`since=${at(0, 1, 0, 0, 2025).toISOString()}`)).toEqual({}); // too long ago
    expect(datesOf({ since: "36h" })).toBeNull();
    expect(datesOf({ since: "not a time" })).toBeNull();
  });
});

describe("pickedRange", () => {
  const fields = { amount: "36", unit: AGO_UNIT.HOURS, days: undefined, startTime: "", endTime: "" };

  it("applies a Last N range, a whole number above zero", () => {
    expect(pickedRange(DRAFT.AGO, fields, NOW)).toEqual({ query: { since: "36h" }, problem: null });
    expect(pickedRange(DRAFT.AGO, { ...fields, amount: "0" }, NOW).query).toBeNull();
    expect(pickedRange(DRAFT.AGO, { ...fields, amount: "1.5" }, NOW).problem).toMatch(/whole number/);
    expect(pickedRange(DRAFT.AGO, { ...fields, amount: "366", unit: AGO_UNIT.DAYS }, NOW).problem).toBe("Up to 365 days back.");
  });

  it("runs picked days from the first's start to the last's end", () => {
    const days = { from: at(11, 1), to: at(11, 7) };
    expect(pickedRange(DRAFT.DATES, { ...fields, days }, NOW).query).toEqual({
      since: at(11, 1).toISOString(),
      until: at(11, 8).toISOString(),
    });
    // One day, with times.
    const one = { from: at(11, 3), to: undefined };
    expect(pickedRange(DRAFT.DATES, { ...fields, days: one, startTime: "09:00", endTime: "17:30" }, NOW).query).toEqual({
      since: at(11, 3, 9).toISOString(),
      until: at(11, 3, 17, 30).toISOString(),
    });
  });

  it("runs a range reaching today up to now, and refuses an end before its start", () => {
    const today = { from: at(11, 9), to: at(11, 9) };
    expect(pickedRange(DRAFT.DATES, { ...fields, days: today }, NOW).query).toEqual({ since: at(11, 9).toISOString() });
    // An end time typed later than now is kept, not opened up to now.
    const todayHours = { ...fields, days: today, startTime: "09:00", endTime: "17:00" };
    expect(pickedRange(DRAFT.DATES, todayHours, NOW).query).toEqual({
      since: at(11, 9, 9).toISOString(),
      until: at(11, 9, 17).toISOString(),
    });
    const backwards = { ...fields, days: { from: at(11, 3), to: at(11, 3) }, startTime: "18:00", endTime: "09:00" };
    expect(pickedRange(DRAFT.DATES, backwards, NOW)).toEqual({ query: null, problem: "The end must come after the start." });
    expect(pickedRange(DRAFT.DATES, fields, NOW).query).toBeNull(); // no day picked
    const laterToday = { ...fields, days: today, startTime: "16:00" }; // NOW is 3:30 PM
    expect(pickedRange(DRAFT.DATES, laterToday, NOW)).toEqual({ query: null, problem: "The start can't be later than now." });
    expect(pickedRange(null, fields, NOW)).toEqual({ query: null, problem: null });
  });
});

describe("everything the picker applies reads back from the URL as itself", () => {
  // Late on the day the clocks went back, a year after they last did: the
  // calendar's earliest day starts a little more than 365 times 24 hours ago.
  const EDGE = new Date(2026, 10, 1, 23, 30);
  const times = [
    ["", ""],
    ["09:00", ""],
    ["", "17:00"],
    ["09:00", "17:00"],
    ["16:00", ""], // later than NOW on its own day
  ];
  const dayFields = (from: Date, to: Date | undefined, startTime = "", endTime = "") => ({
    amount: "",
    unit: AGO_UNIT.HOURS,
    days: { from, to },
    startTime,
    endTime,
  });
  for (const now of [NOW, EDGE]) {
    it(`at ${now.toString()}`, () => {
      const picked = [];
      for (const back of [0, 1, 7, 100, 363, 364]) {
        for (const [startTime, endTime] of times) {
          for (const to of [undefined, startOfDay(Math.max(back - 2, 0), now)]) {
            picked.push(pickedRange(DRAFT.DATES, dayFields(startOfDay(back, now), to, startTime, endTime), now).query);
          }
        }
      }
      for (const [amount, unit] of [["365", AGO_UNIT.DAYS], ["8760", AGO_UNIT.HOURS], ["90", AGO_UNIT.MINUTES]] as const) {
        picked.push(pickedRange(DRAFT.AGO, { ...dayFields(now, undefined), amount, unit, days: undefined }, now).query);
      }
      expect(picked.filter(Boolean).length).toBeGreaterThan(40);
      // The calendar's earliest day can be applied, whatever the hour.
      expect(pickedRange(DRAFT.DATES, dayFields(startOfDay(MAX_RANGE_DAYS - 1, now), undefined), now).problem).toBeNull();
      for (const query of picked) {
        if (!query) continue;
        expect(rangeOf(new URLSearchParams(withRange("", query)), now), JSON.stringify(query)).toEqual(query);
      }
    });
  }
});

describe("across a daylight-saving change (the tests run in America/New_York)", () => {
  const HOUR = 3_600_000;
  const spanOf = (query: { since?: string; until?: string }) =>
    (new Date(query.until ?? "").getTime() - new Date(query.since ?? "").getTime()) / HOUR;

  it("makes Yesterday the whole local day, 25 hours when the clocks go back", () => {
    const afterFallBack = new Date(2026, 10, 2, 12); // Nov 1 was 25 hours long
    expect(spanOf(presetQuery(RANGE_PRESET.YESTERDAY, afterFallBack))).toBe(25);
    expect(describeRange(presetQuery(RANGE_PRESET.YESTERDAY, afterFallBack), afterFallBack).label).toBe("Yesterday");
  });

  it("ends a picked day range at its last day's local midnight when the clocks go forward", () => {
    const later = new Date(2026, 2, 20); // well after the change
    const days = { from: new Date(2026, 2, 7), to: new Date(2026, 2, 8) }; // Mar 8 is 23 hours long
    const picked = pickedRange(DRAFT.DATES, { amount: "", unit: AGO_UNIT.HOURS, days, startTime: "", endTime: "" }, later);
    expect(picked.query).toEqual({ since: new Date(2026, 2, 7).toISOString(), until: new Date(2026, 2, 9).toISOString() });
    expect(spanOf(picked.query ?? {})).toBe(47);
    expect(describeRange(picked.query ?? {}, later).label).toBe("Mar 7 to 8");
  });
});

describe("withRange (what Apply navigates to)", () => {
  it("replaces the range, keeps the rest of the query, and drops what the page clears", () => {
    expect(withRange("outcome=gated&run=r1&since=7d", { since: "36h" }, ["run"])).toBe("?outcome=gated&since=36h");
    expect(withRange("since=36h&until=x", {}, [])).toBe(""); // the default is no params
    expect(withRange("outcome=done", { since: "a", until: "b" })).toBe("?outcome=done&since=a&until=b");
    expect(withRange("run=r1", { since: "24h" })).toBe("?run=r1&since=24h"); // a watch page clears nothing
  });

  it("keys a range by its bounds", () => {
    expect(rangeKey({})).toBe(rangeKey({ until: null }));
    expect(rangeKey({ since: "36h" })).not.toBe(rangeKey({ since: "24h" }));
  });
});

describe("draftOf (the picker's fields for the range it shows)", () => {
  it("round-trips every range the picker makes", () => {
    const made = [
      { since: "36h" },
      { since: at(11, 1).toISOString(), until: at(11, 8).toISOString() }, // whole days
      { since: at(11, 7, 9).toISOString(), until: at(11, 8).toISOString() }, // a start time, no end time
      { since: at(11, 7, 9).toISOString(), until: at(11, 7, 17, 30).toISOString() }, // one day's hours
      { since: at(11, 1).toISOString() }, // reaching today: up to now
    ];
    for (const query of made) {
      const { draft, fields } = draftOf(query, NOW);
      expect(pickedRange(draft, fields, NOW).query, JSON.stringify(query)).toEqual(query);
    }
  });

  it("leaves a preset's fields unpicked, and a midnight start time blank", () => {
    expect(draftOf({}, NOW).draft).toBeNull();
    expect(draftOf({ since: "30d" }, NOW).draft).toBeNull(); // a preset, though also a Last N
    const whole = draftOf({ since: at(11, 1).toISOString(), until: at(11, 8).toISOString() }, NOW).fields;
    expect([whole.startTime, whole.endTime]).toEqual(["", ""]);
  });
});

