import { describe, expect, it } from "vitest";

import { INTERVAL_UNIT } from "@/app/_lib/interval";

import { occurredSinceProblem, occurredSinceValue } from "./occurred-since";

const hours = (amount: string) => ({ amount, unit: INTERVAL_UNIT.HOURS });
const minutes = (amount: string) => ({ amount, unit: INTERVAL_UNIT.MINUTES });

describe("starting a watch with earlier posts", () => {
  it("sends minutes", () => {
    expect(occurredSinceValue(hours("2"))).toBe("120m");
    expect(occurredSinceValue(minutes("45"))).toBe("45m");
  });

  it("goes back up to a day", () => {
    expect(occurredSinceProblem(hours("24"))).toBe("");
    expect(occurredSinceProblem(hours("25"))).toBe("Choose up to 24 hours.");
  });
});
