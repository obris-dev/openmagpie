import { describe, expect, it } from "vitest";

import {
  COLLECT_FROM,
  fromChoice,
  fromOptions,
  fromProblems,
  seekValue,
  type FromChoice,
} from "./collect-from";
import { INTERVAL_UNIT } from "@/app/_lib/interval";

const NOW = new Date("2026-12-24T15:30:00");
const RETENTION = 30;

function choice(to: FromChoice["to"], extra: Partial<FromChoice> = {}): FromChoice {
  return { ...fromChoice(to, NOW.getTime(), RETENTION), ...extra };
}

describe("seekValue (a resync's target)", () => {
  it("sends the server's own keywords and minutes", () => {
    expect(seekValue(choice(COLLECT_FROM.NOW))).toBe("now");
    expect(seekValue(choice(COLLECT_FROM.OLDEST))).toBe("oldest");
    expect(seekValue(choice(COLLECT_FROM.AGO, { ago: { amount: "2", unit: INTERVAL_UNIT.HOURS } }))).toBe("120m");
  });

  it("is empty when the typed time can't be read", () => {
    expect(seekValue(choice(COLLECT_FROM.AGO, { ago: { amount: "", unit: INTERVAL_UNIT.HOURS } }))).toBe("");
    expect(seekValue(choice(COLLECT_FROM.AT, { at: "" }))).toBe("");
  });
});

describe("fromProblems and fromOptions", () => {
  it("refuses a time ago past what the feed keeps", () => {
    const problems = fromProblems(
      choice(COLLECT_FROM.AGO, { ago: { amount: "31", unit: INTERVAL_UNIT.DAYS } }),
      RETENTION,
      NOW.getTime(),
    );
    expect(problems.ago).toBe("Up to 30 days back: this feed keeps items for 30 days.");
  });

  it("refuses a date-time in the future", () => {
    const problems = fromProblems(choice(COLLECT_FROM.AT, { at: "2026-12-25T09:00" }), RETENTION, NOW.getTime());
    expect(problems.at).toBe("Choose a time that has passed.");
  });

  it("says nothing about the option not picked", () => {
    const unreadable = { ago: { amount: "", unit: INTERVAL_UNIT.HOURS }, at: "" };
    const problems = fromProblems(choice(COLLECT_FROM.NOW, unreadable), RETENTION, NOW.getTime());
    expect(problems).toEqual({ ago: "", at: "" });
  });

  it("offers only the presets the feed's retention reaches", () => {
    const values = fromOptions(1).map((option) => option.value);
    expect(values).toContain(COLLECT_FROM.TODAY);
    expect(values).not.toContain(COLLECT_FROM.YESTERDAY);
    expect(values).not.toContain(COLLECT_FROM.THIS_WEEK);
  });
});
